"""Unit tests for the `gemini-usage-dashboard` background-task CLI."""

from __future__ import annotations

import os
import signal
from pathlib import Path
from types import SimpleNamespace

import pytest

from gemini_usage_dashboard import cli


def test_read_and_remove_pid_file(tmp_path: Path) -> None:
    pid_file = tmp_path / "dashboard.pid"
    assert cli.read_pid(pid_file) is None

    pid_file.write_text("not-a-number\n", encoding="utf-8")
    assert cli.read_pid(pid_file) is None

    pid_file.write_text("4242\n", encoding="utf-8")
    assert cli.read_pid(pid_file) == 4242

    # Does not remove when expected_pid does not match
    cli.remove_pid_file(pid_file, expected_pid=9999)
    assert pid_file.exists()

    # Removes when expected_pid matches
    cli.remove_pid_file(pid_file, expected_pid=4242)
    assert not pid_file.exists()


def test_start_background_launches_detached_and_opens_browser(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pid_file = tmp_path / "dashboard.pid"
    log_file = tmp_path / "dashboard.log"

    opened_urls: list[str] = []
    spawned: dict[str, object] = {}

    class DummyProc:
        pid = 54321

        def poll(self) -> int | None:
            return None

    def fake_popen(cmd: list[str], **kwargs: object) -> DummyProc:
        spawned["cmd"] = cmd
        spawned["kwargs"] = kwargs
        return DummyProc()

    monkeypatch.setattr(cli, "is_port_open", lambda host, port: False)
    monkeypatch.setattr(cli, "wait_for_health", lambda host, port, proc=None, timeout_s=10.0: True)
    monkeypatch.setattr(cli.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(cli.webbrowser, "open", lambda url: opened_urls.append(url) or True)

    code = cli.start_background(
        "127.0.0.1",
        5055,
        open_browser=True,
        pid_file=pid_file,
        log_file=log_file,
    )

    assert code == 0
    assert pid_file.read_text(encoding="utf-8").strip() == "54321"
    assert opened_urls == ["http://127.0.0.1:5055"]
    assert spawned["kwargs"]["start_new_session"] is True  # type: ignore[index]
    assert "--foreground" in spawned["cmd"]  # type: ignore[operator]
    assert "--no-reloader" in spawned["cmd"]  # type: ignore[operator]

    out = capsys.readouterr().out
    assert "started in the background" in out
    assert "kill 54321" in out
    assert str(pid_file) in out


def test_start_background_reports_already_running(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pid_file = tmp_path / "dashboard.pid"
    log_file = tmp_path / "dashboard.log"
    pid_file.write_text(f"{os.getpid()}\n", encoding="utf-8")

    opened_urls: list[str] = []
    monkeypatch.setattr(cli.webbrowser, "open", lambda url: opened_urls.append(url) or True)

    code = cli.start_background(
        "127.0.0.1",
        5000,
        open_browser=True,
        pid_file=pid_file,
        log_file=log_file,
    )
    assert code == 0
    assert opened_urls == ["http://127.0.0.1:5000"]
    assert "already running" in capsys.readouterr().out


def test_start_background_fails_when_port_busy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pid_file = tmp_path / "dashboard.pid"
    log_file = tmp_path / "dashboard.log"
    monkeypatch.setattr(cli, "is_port_open", lambda host, port: True)

    code = cli.start_background(
        "127.0.0.1",
        5000,
        open_browser=False,
        pid_file=pid_file,
        log_file=log_file,
    )
    assert code == 1
    assert "already in use" in capsys.readouterr().err


def test_stop_server_sends_sigterm_and_cleans_pid_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pid_file = tmp_path / "dashboard.pid"
    pid_file.write_text("77777\n", encoding="utf-8")

    state = SimpleNamespace(alive=True, signals=[])

    def fake_is_running(pid: int) -> bool:
        return state.alive

    def fake_kill(pid: int, sig: int) -> None:
        state.signals.append((pid, sig))
        if sig == signal.SIGTERM:
            state.alive = False

    monkeypatch.setattr(cli, "is_process_running", fake_is_running)
    monkeypatch.setattr(cli.os, "kill", fake_kill)

    code = cli.stop_server(pid_file)
    assert code == 0
    assert state.signals == [(77777, signal.SIGTERM)]
    assert not pid_file.exists()
    assert "Stopped Gemini Usage & Limits Dashboard (PID 77777)" in capsys.readouterr().out


def test_stop_server_when_not_running(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pid_file = tmp_path / "missing.pid"
    assert cli.stop_server(pid_file) == 0
    assert "not running" in capsys.readouterr().out


def test_status_not_running_returns_nonzero(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pid_file = tmp_path / "missing.pid"
    log_file = tmp_path / "dashboard.log"
    assert cli.print_status("127.0.0.1", 5000, pid_file, log_file) == 1
    assert "not running" in capsys.readouterr().out
