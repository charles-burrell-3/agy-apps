"""Console script entry point for `gemini-usage-dashboard`."""

from __future__ import annotations

import argparse
import contextlib
import os
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

from gemini_usage_dashboard import create_app
from gemini_usage_dashboard.config import DefaultConfig, default_instance_dir


def default_pid_file() -> Path:
    """Return the PID file path for the background dashboard server."""
    override = os.environ.get("GEMINI_DASHBOARD_PID_FILE", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return default_instance_dir() / "dashboard.pid"


def default_log_file() -> Path:
    """Return the log file path for the background dashboard server."""
    override = os.environ.get("GEMINI_DASHBOARD_LOG_FILE", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return default_instance_dir() / "dashboard.log"


def is_process_running(pid: int) -> bool:
    """Return True if a process with `pid` currently exists."""
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def read_pid(pid_file: Path) -> int | None:
    """Read an integer PID from `pid_file`, returning None if absent or invalid."""
    if not pid_file.is_file():
        return None
    try:
        raw = pid_file.read_text(encoding="utf-8").strip()
        pid = int(raw)
        return pid if pid > 0 else None
    except (OSError, ValueError):
        return None


def remove_pid_file(pid_file: Path, *, expected_pid: int | None = None) -> None:
    """Remove `pid_file` if present (optionally only if it still matches `expected_pid`)."""
    if not pid_file.is_file():
        return
    if expected_pid is not None and read_pid(pid_file) != expected_pid:
        return
    with contextlib.suppress(OSError):
        pid_file.unlink()


def is_port_open(host: str, port: int) -> bool:
    """Return True if a TCP socket is currently accepting connections on `(host, port)`."""
    try:
        with socket.create_connection((host, port), timeout=0.25):
            return True
    except OSError:
        return False


def wait_for_health(
    host: str,
    port: int,
    *,
    proc: subprocess.Popen[bytes] | None = None,
    timeout_s: float = 10.0,
) -> bool:
    """Wait until `/api/v1/health` responds 200 OK or `proc` exits early."""
    health_url = f"http://{host}:{port}/api/v1/health"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if proc is not None and proc.poll() is not None:
            return False
        try:
            with opener.open(health_url, timeout=0.5) as resp:
                if resp.status == 200:
                    return True
        except (OSError, urllib.error.URLError):
            pass
        time.sleep(0.1)
    return False


def _open_browser_when_ready(host: str, port: int, url: str, *, timeout_s: float = 10.0) -> None:
    """Wait until the local Flask dashboard responds healthy, then open `url` in a browser."""
    if wait_for_health(host, port, timeout_s=timeout_s):
        webbrowser.open(url)


def _print_running_info(
    url: str,
    pid: int,
    pid_file: Path,
    log_file: Path,
    *,
    already_running: bool = False,
) -> None:
    header = (
        "Gemini Usage & Limits Dashboard is already running in the background."
        if already_running
        else "Gemini Usage & Limits Dashboard started in the background."
    )
    print(header)
    print(f"  URL:  {url}")
    print(f"  PID:  {pid}")
    print(f"  Log:  {log_file}")
    print(f"  Stop: kill {pid}")
    print(f"    or: kill $(cat {pid_file})")
    print("    or: make stop-gemini-usage-dashboard")


def start_background(
    host: str,
    port: int,
    *,
    open_browser: bool,
    pid_file: Path,
    log_file: Path,
) -> int:
    """Start the dashboard as a detached background process and open it in the browser."""
    url = f"http://{host}:{port}"
    existing_pid = read_pid(pid_file)
    if existing_pid is not None and is_process_running(existing_pid):
        _print_running_info(url, existing_pid, pid_file, log_file, already_running=True)
        if open_browser:
            webbrowser.open(url)
        return 0

    remove_pid_file(pid_file)

    if is_port_open(host, port):
        print(
            f"Port {port} on {host} is already in use by another process.\n"
            f"Set GEMINI_DASHBOARD_PORT=<port> to use another port, or inspect the process with:\n"
            f"  lsof -i tcp:{port}",
            file=sys.stderr,
        )
        return 1

    pid_file.parent.mkdir(parents=True, exist_ok=True)
    log_file.parent.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env["GEMINI_DASHBOARD_PID_FILE"] = str(pid_file)
    env["GEMINI_DASHBOARD_NO_BROWSER"] = "1"

    cmd = [
        sys.executable,
        "-m",
        "gemini_usage_dashboard",
        "--foreground",
        "--no-reloader",
        "--no-browser",
        "--host",
        host,
        "--port",
        str(port),
    ]

    with log_file.open("ab") as log_handle:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            close_fds=True,
            env=env,
        )

    pid_file.write_text(f"{proc.pid}\n", encoding="utf-8")

    if not wait_for_health(host, port, proc=proc, timeout_s=10.0):
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                proc.kill()
        remove_pid_file(pid_file, expected_pid=proc.pid)
        print(
            f"Failed to start Gemini Usage & Limits Dashboard on {url}. See log: {log_file}",
            file=sys.stderr,
        )
        if log_file.is_file():
            tail = log_file.read_text(encoding="utf-8", errors="replace").splitlines()[-15:]
            if tail:
                print("\n".join(tail), file=sys.stderr)
        return 1

    if open_browser:
        webbrowser.open(url)

    _print_running_info(url, proc.pid, pid_file, log_file, already_running=False)
    return 0


def stop_server(pid_file: Path, *, timeout_s: float = 5.0) -> int:
    """Stop the background dashboard process recorded in `pid_file`."""
    pid = read_pid(pid_file)
    if pid is None:
        print("Gemini Usage & Limits Dashboard is not running (no PID file found).")
        return 0

    if not is_process_running(pid):
        remove_pid_file(pid_file)
        print(f"Gemini Usage & Limits Dashboard is not running (removed stale PID file for {pid}).")
        return 0

    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        remove_pid_file(pid_file)
        print("Gemini Usage & Limits Dashboard is not running.")
        return 0

    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if not is_process_running(pid):
            break
        time.sleep(0.1)

    if is_process_running(pid):
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, signal.SIGKILL)

    remove_pid_file(pid_file)
    print(f"Stopped Gemini Usage & Limits Dashboard (PID {pid}).")
    return 0


def print_status(host: str, port: int, pid_file: Path, log_file: Path) -> int:
    """Print whether the background dashboard server is currently running."""
    pid = read_pid(pid_file)
    if pid is not None and is_process_running(pid):
        _print_running_info(f"http://{host}:{port}", pid, pid_file, log_file, already_running=True)
        return 0
    if pid is not None:
        remove_pid_file(pid_file)
    print("Gemini Usage & Limits Dashboard is not running.")
    return 1


def run_foreground(
    host: str,
    port: int,
    *,
    debug: bool,
    use_reloader: bool,
    open_browser: bool,
    pid_file: Path,
) -> int:
    """Run the Flask dashboard in the current process."""
    app = create_app()

    def _handle_sigterm(_signum: int, _frame: object) -> None:
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, _handle_sigterm)

    # Avoid opening a second tab when Werkzeug's debug reloader spawns its child process.
    is_reloader_child = os.environ.get("WERKZEUG_RUN_MAIN") == "true"
    if open_browser and not is_reloader_child:
        url = f"http://{host}:{port}"
        opener = threading.Thread(
            target=_open_browser_when_ready,
            args=(host, port, url),
            daemon=True,
        )
        opener.start()

    try:
        app.run(host=host, port=port, debug=debug, use_reloader=use_reloader, threaded=True)
    finally:
        remove_pid_file(pid_file, expected_pid=os.getpid())
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser for `gemini-usage-dashboard`."""
    parser = argparse.ArgumentParser(
        prog="gemini-usage-dashboard",
        description="Launch and manage the local Gemini Usage & Limits Dashboard.",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "-f",
        "--foreground",
        action="store_true",
        help="Run the Flask server in the foreground instead of as a background task.",
    )
    mode.add_argument(
        "--stop",
        action="store_true",
        help="Stop the running background dashboard process.",
    )
    mode.add_argument(
        "--status",
        action="store_true",
        help="Show whether the background dashboard process is running.",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not open the dashboard URL automatically in a browser.",
    )
    parser.add_argument(
        "--no-reloader",
        action="store_true",
        help="Disable Flask's auto-reloader (always disabled in background mode).",
    )
    parser.add_argument(
        "--host",
        default=os.environ.get("GEMINI_DASHBOARD_HOST", DefaultConfig.HOST),
        help="Host interface to bind to (default: 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("GEMINI_DASHBOARD_PORT", str(DefaultConfig.PORT))),
        help="Port to listen on (default: 5000).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for launching, inspecting, or stopping the dashboard."""
    args = build_parser().parse_args(argv)
    pid_file = default_pid_file()
    log_file = default_log_file()

    if args.stop:
        return stop_server(pid_file)

    if args.status:
        return print_status(args.host, args.port, pid_file, log_file)

    env_no_browser = os.environ.get("GEMINI_DASHBOARD_NO_BROWSER", "").lower() in {
        "1",
        "true",
        "yes",
    }
    open_browser = not args.no_browser and not env_no_browser

    if args.foreground:
        debug = os.environ.get("FLASK_DEBUG", "1").lower() in {"1", "true", "yes"}
        use_reloader = debug and not args.no_reloader
        return run_foreground(
            args.host,
            args.port,
            debug=debug,
            use_reloader=use_reloader,
            open_browser=open_browser,
            pid_file=pid_file,
        )

    return start_background(
        args.host,
        args.port,
        open_browser=open_browser,
        pid_file=pid_file,
        log_file=log_file,
    )
