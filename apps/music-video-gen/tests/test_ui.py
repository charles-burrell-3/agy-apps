"""Headless PySide6 UI tests for Music Video Generator."""

from __future__ import annotations

import os
import tomllib
from pathlib import Path
from unittest.mock import MagicMock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QFileDialog, QMessageBox

from music_video_gen import __version__
from music_video_gen.app import APP_METADATA, create_application, main
from music_video_gen.audio import AudioInspectionError
from music_video_gen.models import TrackInfo
from music_video_gen.ui.main_window import MainWindow


@pytest.fixture(scope="session")
def qapp():
    return create_application([])


def _sample_track(tmp_path: Path, *, duration_seconds: float = 207.4) -> TrackInfo:
    audio_file = tmp_path / "dreamy-synth.wav"
    audio_file.write_bytes(b"0" * 2048)
    return TrackInfo(
        path=audio_file,
        duration_seconds=duration_seconds,
        file_size_bytes=2048,
        file_type="WAVE",
        data_format="2 ch, 44100 Hz, Int16",
        bit_rate_bps=1_411_200,
    )


def test_initial_empty_state(qapp) -> None:
    window = MainWindow()
    assert window.current_track is None
    assert window.duration_clock_label.text() == "--:--"
    assert window.duration_words_label.text() == "No track selected"
    assert window.track_path_input.text() == ""
    assert not window.clear_track_button.isEnabled()
    window.close()


def test_choose_track_displays_minutes_and_seconds(
    qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    track = _sample_track(tmp_path, duration_seconds=207.4)
    inspector = MagicMock(return_value=track)
    window = MainWindow(inspector=inspector)

    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        lambda *_args, **_kwargs: (str(track.path), "Audio Files"),
    )

    assert window.choose_track() is True
    inspector.assert_called_once_with(str(track.path))
    assert window.current_track == track
    assert window.duration_clock_label.text() == "3:27"
    assert window.duration_words_label.text() == "3 minutes, 27 seconds"
    assert window.track_name_value.text() == "dreamy-synth.wav"
    assert window.track_path_input.text() == str(track.path)
    assert "WAVE" in window.track_format_value.text()
    assert window.track_size_value.text() == "2.0 KB"
    assert window.clear_track_button.isEnabled()
    assert "3:27" in window.status_label.text()

    window.clear_track_button.click()
    assert window.current_track is None
    assert window.duration_clock_label.text() == "--:--"
    assert window.duration_words_label.text() == "No track selected"
    assert not window.clear_track_button.isEnabled()
    window.close()


def test_choose_track_cancelled_does_nothing(qapp, monkeypatch: pytest.MonkeyPatch) -> None:
    inspector = MagicMock()
    window = MainWindow(inspector=inspector)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_args, **_kwargs: ("", ""))

    assert window.choose_track() is False
    inspector.assert_not_called()
    assert window.current_track is None
    window.close()


def test_load_track_error_shows_warning_dialog(
    qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _failing_inspector(_path: str | Path) -> TrackInfo:
        raise AudioInspectionError("Corrupt audio file")

    warn_mock = MagicMock()
    monkeypatch.setattr(QMessageBox, "warning", warn_mock)

    window = MainWindow(inspector=_failing_inspector)
    assert window.load_track(tmp_path / "broken.mp3") is False
    warn_mock.assert_called_once()
    assert window.current_track is None
    assert "Corrupt audio file" in window.status_label.text()
    window.close()


def test_drag_and_drop_loads_local_file(qapp, tmp_path: Path) -> None:
    track = _sample_track(tmp_path, duration_seconds=61.0)
    window = MainWindow(inspector=lambda _p: track)

    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(track.path))])

    enter_event = QDragEnterEvent(
        QPointF(10, 10).toPoint(),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    window.dragEnterEvent(enter_event)
    assert enter_event.isAccepted()

    drop_event = QDropEvent(
        QPointF(10, 10),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    window.dropEvent(drop_event)
    assert drop_event.isAccepted()
    assert window.duration_clock_label.text() == "1:01"
    assert window.duration_words_label.text() == "1 minute, 1 second"
    window.close()


def test_drag_and_drop_ignores_non_local_urls(qapp) -> None:
    window = MainWindow()
    mime = QMimeData()
    mime.setText("plain text")

    enter_event = QDragEnterEvent(
        QPointF(10, 10).toPoint(),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    window.dragEnterEvent(enter_event)
    assert not enter_event.isAccepted()

    drop_event = QDropEvent(
        QPointF(10, 10),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    window.dropEvent(drop_event)
    assert not drop_event.isAccepted()
    window.close()


def test_main_window_company_logo_and_about_dialog(qapp, monkeypatch: pytest.MonkeyPatch) -> None:
    window = MainWindow()

    assert not window.logo_label.pixmap().isNull()
    assert "CompanyB" in window.subtitle_label.text()
    assert not window.windowIcon().isNull()

    dialog = window.create_about_dialog()
    assert dialog.app_name_label.text() == "Music Video Generator"
    assert dialog.company_label.text() == "CompanyB"
    assert dialog.version_value_label.text() == window.app_metadata.version_display
    assert "Αθήνα" in dialog.version_value_label.text()
    assert "Charles Burrell" in dialog.developer_value_label.text()
    assert dialog.license_value_label.text() == "MIT License"
    assert "MIT License" in dialog.license_text_edit.toPlainText()
    dialog.close()

    exec_mock = MagicMock(return_value=0)
    monkeypatch.setattr(dialog.__class__, "exec", exec_mock)
    window.about_button.click()
    exec_mock.assert_called_once()
    window.close()


def test_app_main_launches_window(qapp, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(qapp, "exec", lambda: 0)
    assert main([]) == 0


def test_package_version_and_changelog_exist() -> None:
    package_root = Path(__file__).resolve().parents[1]
    pyproject = tomllib.loads((package_root / "pyproject.toml").read_text(encoding="utf-8"))
    assert __version__ == pyproject["project"]["version"]
    assert APP_METADATA.version == __version__
    assert (package_root / "CHANGELOG.md").is_file()
    assert (package_root / "version-names.txt").is_file()
    assert (package_root.parents[1] / "CHANGELOG.md").is_file()
