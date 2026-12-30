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
from PySide6.QtWidgets import QDialog, QFileDialog, QMessageBox

from cb3_common import ChangelogDialog
from music_video_gen import __version__
from music_video_gen.app import APP_METADATA, create_application, main
from music_video_gen.audio import AudioInspectionError
from music_video_gen.database import ProjectRepository
from music_video_gen.models import TrackInfo
from music_video_gen.ui.help_dialog import HelpDialog, HelpSection
from music_video_gen.ui.main_window import MainWindow
from music_video_gen.ui.new_project_dialog import NewProjectDialog


@pytest.fixture(scope="session")
def qapp():
    return create_application([])


def _sample_track(
    tmp_path: Path,
    filename: str = "dreamy-synth.wav",
    *,
    duration_seconds: float = 207.4,
) -> TrackInfo:
    audio_file = tmp_path / filename
    audio_file.write_bytes(b"0" * 2048)
    return TrackInfo(
        path=audio_file,
        duration_seconds=duration_seconds,
        file_size_bytes=2048,
        file_type="WAVE",
        data_format="2 ch, 44100 Hz, Int16",
        bit_rate_bps=1_411_200,
    )


def _repo(tmp_path: Path) -> ProjectRepository:
    return ProjectRepository(tmp_path / "projects.db")


def test_initial_empty_state(qapp, tmp_path: Path) -> None:
    window = MainWindow(repository=_repo(tmp_path))
    assert window.current_project is None
    assert window.current_track is None
    assert window.projects_list.count() == 0
    assert window.project_name_heading.text() == "No project selected"
    assert window.duration_clock_label.text() == "--:--"
    assert window.project_name_value.text() == "—"
    assert window.track_name_value.text() == "—"
    assert window.track_length_value.text() == "—"
    assert not window.delete_project_button.isEnabled()
    assert not window.change_track_button.isEnabled()
    window.close()


def test_new_project_dialog_creation_uniqueness_and_drag_drop(
    qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _repo(tmp_path)
    track1 = _sample_track(tmp_path, "sunset-groove.wav", duration_seconds=207.4)
    track2 = _sample_track(tmp_path, "night-drive.wav", duration_seconds=61.0)
    repo.create_project("Existing Project", track1)

    dialog = NewProjectDialog(repo, inspector=lambda _p: track2)
    assert not dialog.create_button.isEnabled()
    assert "unique project name" in dialog.validation_label.text()

    # Duplicate name is blocked case-insensitively
    dialog.project_name_input.setText("existing project")
    assert "already exists" in dialog.validation_label.text()
    assert not dialog.create_button.isEnabled()

    # Cancelled file dialog leaves track unset
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_a, **_k: ("", ""))
    assert dialog.choose_track() is False
    assert dialog.selected_track is None

    # Selecting track via file dialog populates track length summary
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        lambda *_a, **_k: (str(track2.path), "Audio Files"),
    )
    assert dialog.choose_track() is True
    assert dialog.selected_track == track2
    assert "1:01" in dialog.track_summary_label.text()
    assert "1 minute, 1 second" in dialog.track_summary_label.text()
    assert not dialog.create_button.isEnabled()  # still duplicate name

    # Submit while invalid shows warning
    warn_mock = MagicMock()
    monkeypatch.setattr(QMessageBox, "warning", warn_mock)
    assert dialog.submit_project() is False
    warn_mock.assert_called_once()

    # Enter unique name -> valid -> saves to DB
    dialog.project_name_input.setText("Night Drive Video")
    assert dialog.create_button.isEnabled()
    assert dialog.submit_project() is True
    assert dialog.created_project is not None
    assert dialog.created_project.name == "Night Drive Video"
    assert dialog.created_project.track_name == "night-drive.wav"
    assert repo.get_project_by_name("Night Drive Video") is not None
    dialog.close()

    # Drag-and-drop & inspection error on NewProjectDialog
    drop_dialog = NewProjectDialog(repo, inspector=lambda _p: track1)
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(track1.path))])
    enter = QDragEnterEvent(
        QPointF(5, 5).toPoint(),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    drop_dialog.dragEnterEvent(enter)
    assert enter.isAccepted()
    drop = QDropEvent(
        QPointF(5, 5),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    drop_dialog.dropEvent(drop)
    assert drop.isAccepted()
    assert drop_dialog.selected_track == track1
    assert drop_dialog.project_name_input.text() == "sunset-groove"

    bad_mime = QMimeData()
    bad_mime.setText("text")
    bad_enter = QDragEnterEvent(
        QPointF(5, 5).toPoint(),
        Qt.DropAction.CopyAction,
        bad_mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    drop_dialog.dragEnterEvent(bad_enter)
    assert not bad_enter.isAccepted()
    bad_drop = QDropEvent(
        QPointF(5, 5),
        Qt.DropAction.CopyAction,
        bad_mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    drop_dialog.dropEvent(bad_drop)
    assert not bad_drop.isAccepted()
    drop_dialog.close()

    # Inspection error inside NewProjectDialog
    def _fail(_p: str | Path) -> TrackInfo:
        raise AudioInspectionError("Bad file")

    err_dialog = NewProjectDialog(repo, inspector=_fail)
    warn_mock2 = MagicMock()
    monkeypatch.setattr(QMessageBox, "warning", warn_mock2)
    assert err_dialog.load_track(tmp_path / "corrupt.mp3") is False
    warn_mock2.assert_called_once()
    err_dialog.close()


def test_main_window_select_filter_update_and_delete_projects(
    qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _repo(tmp_path)
    track1 = _sample_track(tmp_path, "dreamy-synth.wav", duration_seconds=207.4)
    track2 = _sample_track(tmp_path, "ocean-breeze.wav", duration_seconds=61.0)
    track3 = _sample_track(tmp_path, "updated-mix.wav", duration_seconds=125.0)

    proj1 = repo.create_project("Dreamy Project", track1)
    proj2 = repo.create_project("Ocean Project", track2)

    window = MainWindow(repository=repo, inspector=lambda _p: track3)
    assert window.projects_list.count() == 2
    assert window.projects_summary_label.text() == "2 saved projects"

    # Select proj1 explicitly and verify Project Overview displays name, track, and length
    window.refresh_projects(select_project_id=proj1.id)
    assert window.current_project == proj1
    assert window.current_track == track1
    assert window.project_name_heading.text() == "Dreamy Project"
    assert window.project_name_value.text() == "Dreamy Project"
    assert window.track_name_value.text() == "dreamy-synth.wav"
    assert window.duration_clock_label.text() == "3:27"
    assert window.duration_words_label.text() == "3 minutes, 27 seconds"
    assert window.track_length_value.text() == "3:27 (3 minutes, 27 seconds)"
    assert window.track_path_input.text() == str(track1.path)
    assert "WAVE" in window.track_format_value.text()
    assert window.track_size_value.text() == "2.0 KB"
    assert window.delete_project_button.isEnabled()
    assert window.change_track_button.isEnabled()

    # Switch to proj2 via filter
    window.project_filter_input.setText("Ocean")
    assert window.projects_list.count() == 1
    assert window.current_project == proj2
    assert window.project_name_value.text() == "Ocean Project"
    assert window.track_name_value.text() == "ocean-breeze.wav"
    assert window.duration_clock_label.text() == "1:01"

    window.project_filter_input.setText("no-such-project")
    assert window.projects_list.count() == 0
    assert window.current_project is None
    window.project_filter_input.clear()
    assert window.projects_list.count() == 2

    # Change track on selected project (cancelled -> False, then selected -> True)
    window.refresh_projects(select_project_id=proj1.id)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_a, **_k: ("", ""))
    assert window.change_selected_project_track() is False

    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        lambda *_a, **_k: (str(track3.path), "Audio Files"),
    )
    assert window.change_selected_project_track() is True
    assert window.track_name_value.text() == "updated-mix.wav"
    assert window.duration_clock_label.text() == "2:05"

    # Delete project: cancel leaves it intact, confirm removes it from DB
    monkeypatch.setattr(QMessageBox, "question", lambda *_a, **_k: QMessageBox.StandardButton.No)
    assert window.delete_selected_project() is False
    assert window.projects_list.count() == 2

    monkeypatch.setattr(QMessageBox, "question", lambda *_a, **_k: QMessageBox.StandardButton.Yes)
    assert window.delete_selected_project() is True
    assert window.projects_list.count() == 1
    assert repo.get_project(proj1.id) is None
    window.close()


def test_main_window_open_new_project_dialog_and_drag_drop(
    qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _repo(tmp_path)
    track1 = _sample_track(tmp_path, "first.wav", duration_seconds=90.0)
    track2 = _sample_track(tmp_path, "second.wav", duration_seconds=180.0)

    window = MainWindow(
        repository=repo, inspector=lambda p: track2 if "second" in str(p) else track1
    )

    # Cancelled NewProjectDialog returns None
    monkeypatch.setattr(NewProjectDialog, "exec", lambda _self: int(QDialog.DialogCode.Rejected))
    assert window.open_new_project_dialog() is None

    # Dropping audio file with no selected project opens NewProjectDialog pre-populated
    opened_initial: list[TrackInfo | None] = []

    def _accept_new_dialog(self: NewProjectDialog) -> int:
        opened_initial.append(self.selected_track)
        self.project_name_input.setText("Dropped Project")
        self.submit_project()
        return int(QDialog.DialogCode.Accepted)

    monkeypatch.setattr(NewProjectDialog, "exec", _accept_new_dialog)

    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(track1.path))])
    enter = QDragEnterEvent(
        QPointF(10, 10).toPoint(),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    window.dragEnterEvent(enter)
    assert enter.isAccepted()
    drop = QDropEvent(
        QPointF(10, 10),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    window.dropEvent(drop)
    assert drop.isAccepted()
    assert opened_initial == [track1]
    assert window.current_project is not None
    assert window.current_project.name == "Dropped Project"
    assert window.duration_clock_label.text() == "1:30"

    # Dropping another audio file with a project selected updates its track
    mime2 = QMimeData()
    mime2.setUrls([QUrl.fromLocalFile(str(track2.path))])
    drop2 = QDropEvent(
        QPointF(10, 10),
        Qt.DropAction.CopyAction,
        mime2,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    window.dropEvent(drop2)
    assert window.track_name_value.text() == "second.wav"
    assert window.duration_clock_label.text() == "3:00"

    # Non-local drops are ignored
    bad_mime = QMimeData()
    bad_mime.setText("plain text")
    bad_enter = QDragEnterEvent(
        QPointF(10, 10).toPoint(),
        Qt.DropAction.CopyAction,
        bad_mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    window.dragEnterEvent(bad_enter)
    assert not bad_enter.isAccepted()
    bad_drop = QDropEvent(
        QPointF(10, 10),
        Qt.DropAction.CopyAction,
        bad_mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    window.dropEvent(bad_drop)
    assert not bad_drop.isAccepted()
    window.close()


def test_main_window_audio_inspection_error_handling(
    qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _repo(tmp_path)
    track = _sample_track(tmp_path)
    repo.create_project("Test", track)

    def _failing_inspector(_path: str | Path) -> TrackInfo:
        raise AudioInspectionError("Corrupt audio file")

    warn_mock = MagicMock()
    monkeypatch.setattr(QMessageBox, "warning", warn_mock)

    window = MainWindow(repository=repo, inspector=_failing_inspector)
    assert window.update_selected_project_track(tmp_path / "broken.mp3") is False
    warn_mock.assert_called_once()
    assert "Corrupt audio file" in window.status_label.text()
    window.close()


def test_main_window_company_logo_about_changelog_and_help_dialogs(
    qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = MainWindow(repository=_repo(tmp_path))

    assert not window.logo_label.pixmap().isNull()
    assert "CompanyB" in window.subtitle_label.text()
    assert not window.windowIcon().isNull()

    # Verify About dialog has CompanyB branding, version name, and Changelog link
    about_dialog = window.create_about_dialog()
    assert about_dialog.app_name_label.text() == "Music Video Generator"
    assert about_dialog.company_label.text() == "CompanyB"
    assert about_dialog.version_value_label.text() == window.app_metadata.version_display
    assert "Baile Átha Cliath" in about_dialog.version_value_label.text()
    assert "Charles Burrell" in about_dialog.developer_value_label.text()
    assert about_dialog.license_value_label.text() == "MIT License"
    assert "MIT License" in about_dialog.license_text_edit.toPlainText()
    assert about_dialog.changelog_link_label is not None
    assert "View Changelog" in about_dialog.changelog_link_label.text()

    changelog_dialog = about_dialog.create_changelog_dialog()
    assert "Music Video Generator" in changelog_dialog.changelog_browser.toPlainText()
    changelog_dialog.close()

    changelog_exec = MagicMock(return_value=0)
    monkeypatch.setattr(ChangelogDialog, "exec", changelog_exec)
    assert about_dialog.open_changelog() is True
    changelog_exec.assert_called_once()
    about_dialog.close()

    about_exec = MagicMock(return_value=0)
    monkeypatch.setattr(about_dialog.__class__, "exec", about_exec)
    window.about_button.click()
    about_exec.assert_called_once()

    # Verify Help menu actions and HelpDialog tabs
    menu_texts = [action.text() for action in window.help_menu.actions() if action.text()]
    assert "Music Video Generator Help" in menu_texts
    assert "Overview & Quick Start" in menu_texts
    assert "Projects Guide" in menu_texts
    assert "Supported Audio Guide" in menu_texts
    assert "About Music Video Generator" in menu_texts

    help_dialog = window.create_help_dialog(HelpSection.PROJECTS)
    assert help_dialog.tabs.count() == 3
    assert help_dialog.tabs.currentIndex() == int(HelpSection.PROJECTS)
    assert "unique project name" in help_dialog.projects_browser.toPlainText()
    assert "afinfo" in help_dialog.audio_browser.toPlainText()
    help_dialog.close()

    help_exec = MagicMock(return_value=0)
    monkeypatch.setattr(HelpDialog, "exec", help_exec)
    window.help_button.click()
    window._help_action.trigger()
    window._overview_help_action.trigger()
    window._projects_help_action.trigger()
    window._audio_help_action.trigger()
    assert help_exec.call_count == 5
    window.close()


def test_app_main_launches_window(qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MUSIC_VIDEO_GEN_DB_PATH", str(tmp_path / "launch.db"))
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
