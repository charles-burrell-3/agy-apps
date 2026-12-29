"""Headless PySide6 UI and worker tests."""

from __future__ import annotations

import os
import tomllib
from pathlib import Path
from unittest.mock import MagicMock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QMessageBox

from local_itunes_tools import __version__
from local_itunes_tools.app import APP_METADATA, create_application, main
from local_itunes_tools.history import GenerationHistory
from local_itunes_tools.models import (
    ExistingFolderBehavior,
    GenerationProgress,
    GenerationRequest,
    GenerationResult,
    GroupingSummary,
)
from local_itunes_tools.music_client import MusicClientError
from local_itunes_tools.ui.main_window import MainWindow
from local_itunes_tools.ui.workers import CreatePlaylistsWorker, FetchGroupingsWorker


@pytest.fixture(scope="session")
def qapp():
    return create_application([])


def _fake_client(
    tmp_path: Path,
    groupings: list[GroupingSummary] | None = None,
) -> MagicMock:
    client = MagicMock()
    client.app_name = "Music"
    client.history = GenerationHistory(tmp_path / "history.json")
    client.get_groupings.return_value = (
        groupings
        if groupings is not None
        else [
            GroupingSummary("Chill", 12, tuple(f"C{i}" for i in range(1, 13))),
            GroupingSummary("Workout", 5, tuple(f"W{i}" for i in range(1, 6))),
        ]
    )
    client.generate_playlists.return_value = GenerationResult(
        folder_name="Temp Playlists",
        created_playlists=["Chill-1", "Chill-2", "Chill-3"],
        total_tracks_added=12,
    )
    return client


def test_main_window_populates_filters_and_updates_preview(qapp, tmp_path: Path) -> None:
    client = _fake_client(tmp_path)
    window = MainWindow(client=client, auto_load=False)
    window.set_groupings(client.get_groupings.return_value)

    assert window.groupings_list.count() == 2
    assert window.selected_grouping_label.text() == "Chill (12 tracks)"
    assert window.prefix_input.text() == "Chill"
    assert window.create_button.isEnabled()
    assert "Chill-1 (4 tracks)" in window.preview_text.toPlainText()
    assert "Chill-3 (4 tracks)" in window.preview_text.toPlainText()

    # Filter to Workout and confirm auto-prefix follows when not manually edited
    window.filter_input.setText("work")
    assert window.groupings_list.count() == 1
    assert window.prefix_input.text() == "Workout"

    # Manual prefix edit should stick when changing selection
    window.prefix_input.setText("CustomMix")
    window._on_prefix_edited("CustomMix")
    window.filter_input.setText("")
    window.groupings_list.setCurrentRow(0)
    assert window.prefix_input.text() == "CustomMix"
    assert "CustomMix-1 (4 tracks)" in window.preview_text.toPlainText()

    # Zero-padding & playlist truncation (> 15 playlists) & empty-playlist note
    window.zero_pad_checkbox.setChecked(True)
    window.playlist_count_spin.setValue(20)
    preview_body = window.preview_text.toPlainText()
    assert "CustomMix-01 (1 track)" in preview_body
    assert "... and 5 more playlists" in preview_body
    assert "playlist(s) will be empty" in window.validation_label.text()

    # Clearing folder name disables Create button
    window.folder_name_input.setText("")
    assert not window.create_button.isEnabled()
    assert "folder name" in window.validation_label.text()

    window.close()


def test_main_window_empty_groupings_state(qapp, tmp_path: Path) -> None:
    client = _fake_client(tmp_path, groupings=[])
    window = MainWindow(client=client, auto_load=False)
    window.set_groupings([])

    assert window.groupings_list.count() == 0
    assert not window.create_button.isEnabled()
    assert "No non-empty groupings" in window.groupings_summary_label.text()
    window.close()


def test_main_window_builds_request_with_selected_options(qapp, tmp_path: Path) -> None:
    client = _fake_client(tmp_path)
    window = MainWindow(client=client, auto_load=False)
    window.set_groupings(client.get_groupings.return_value)
    window.playlist_count_spin.setValue(4)
    window.folder_name_input.setText("My Temp Folder")
    window.prefix_input.setText("Set")
    window.shuffle_checkbox.setChecked(False)
    window.zero_pad_checkbox.setChecked(True)
    window.only_new_tracks_checkbox.setChecked(True)
    window.folder_behavior_combo.setCurrentIndex(2)

    req = window.build_request()
    assert req == GenerationRequest(
        grouping="Chill",
        playlist_count=4,
        folder_name="My Temp Folder",
        prefix="Set",
        shuffle=False,
        zero_pad=True,
        only_new_tracks=True,
        existing_folder_behavior=ExistingFolderBehavior.REPLACE_FOLDER,
    )
    window.close()


def test_main_window_only_new_tracks_preview_and_reset_history(
    qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = _fake_client(tmp_path)
    client.history.record_tracks("Chill", [f"C{i}" for i in range(1, 10)])
    window = MainWindow(client=client, auto_load=False)
    window.set_groupings(client.get_groupings.return_value)

    assert "3 new" in window.groupings_list.item(0).text()
    assert "3 new, 9 previously used" in window.selected_grouping_label.text()
    assert window.reset_history_button.isEnabled()

    window.only_new_tracks_checkbox.setChecked(True)
    preview = window.preview_text.toPlainText()
    assert "3 newly added of 12 total" in preview
    assert "Chill-1 (1 track)" in preview
    assert window.create_button.isEnabled()

    # Record remaining tracks -> 0 new tracks should disable Create button
    client.history.record_tracks("Chill", ["C10", "C11", "C12"])
    window._populate_groupings_list(select_name="Chill")
    assert not window.create_button.isEnabled()
    assert "No newly added tracks" in window.validation_label.text()

    # Cancel reset keeps history
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.No)
    window.reset_selected_grouping_history()
    assert not window.create_button.isEnabled()

    # Confirm reset restores all 12 tracks as new
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    window.reset_selected_grouping_history()
    assert window.create_button.isEnabled()
    assert not window.reset_history_button.isEnabled()
    assert "Cleared generation history" in window.status_label.text()

    window.close()


def test_main_window_past_runs_table_and_append_workflow(
    qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    info_mock = MagicMock()
    monkeypatch.setattr(QMessageBox, "information", info_mock)

    client = _fake_client(tmp_path)
    past_run = client.history.record_run(
        grouping="Chill",
        folder_name="Chill Archive",
        prefix="ChillMix",
        playlist_names=["ChillMix-1", "ChillMix-2"],
        track_ids=["C1", "C2", "C3", "C4", "C5", "C6"],
        timestamp="2026-12-25T10:00:00+00:00",
    )

    window = MainWindow(client=client, auto_load=False)
    window.set_groupings(client.get_groupings.return_value)

    assert window.runs_table.rowCount() == 1
    assert window.runs_table.item(0, 0).text() == "Chill Archive"
    assert window.runs_table.item(0, 1).text() == "ChillMix"
    assert window.runs_table.item(0, 2).text() == "2"
    assert window.runs_table.item(0, 3).text() == "6"
    assert window.runs_table.item(0, 4).text() != ""
    assert window.runs_table.item(0, 5).text() != ""

    # Double-clicking the row enters append mode
    window.runs_table.selectRow(0)
    assert window.append_run_button.isEnabled()
    window._on_run_double_clicked(0, 0)

    assert not window.folder_name_input.isEnabled()
    assert not window.folder_behavior_combo.isEnabled()
    assert window.folder_name_input.text() == "Chill Archive"
    assert window.prefix_input.text() == "ChillMix"
    assert window.only_new_tracks_checkbox.isChecked()
    assert window.new_run_button.isEnabled()
    assert window.create_button.text() == "Append Playlists"
    assert "Appending to 'Chill Archive'" in window.run_mode_label.text()

    preview = window.preview_text.toPlainText()
    assert "Append to past run folder 'Chill Archive'" in preview
    assert "ChillMix-3 (2 tracks)" in preview
    assert "ChillMix-5 (2 tracks)" in preview

    req = window.build_request()
    assert req.append_to_run_id == past_run.run_id
    assert req.folder_name == "Chill Archive"
    assert req.existing_folder_behavior == ExistingFolderBehavior.REUSE_AND_APPEND

    # Simulate append completion updating the run's updated_at & playlist count
    updated_run = client.history.append_to_run(
        past_run.run_id,
        playlist_names=["ChillMix-3", "ChillMix-4", "ChillMix-5"],
        track_ids=["C7", "C8", "C9", "C10", "C11", "C12"],
        timestamp="2026-12-25T13:00:00+00:00",
    )
    window._on_generation_succeeded(
        GenerationResult(
            folder_name="Chill Archive",
            created_playlists=["ChillMix-3", "ChillMix-4", "ChillMix-5"],
            total_tracks_added=6,
            skipped_previous_tracks=6,
            run=updated_run,
            appended=True,
        )
    )
    assert window.runs_table.item(0, 2).text() == "5"
    assert window.runs_table.item(0, 3).text() == "12"
    assert "Appended 3 playlists" in window.status_label.text()

    # Switching grouping clears append mode cleanly
    window.groupings_list.setCurrentRow(1)
    assert window.runs_table.rowCount() == 0
    assert window.folder_name_input.isEnabled()
    assert window.create_button.text() == "Create Playlists"

    # Switch back, enter append mode, and explicitly click New Run
    window.groupings_list.setCurrentRow(0)
    window.runs_table.selectRow(0)
    window.activate_selected_run_for_append()
    assert window.new_run_button.isEnabled()
    window.clear_append_target()
    assert not window.new_run_button.isEnabled()
    assert window.folder_name_input.isEnabled()

    window.close()


def test_fetch_and_create_workers_emit_signals_for_success_and_error(qapp, tmp_path: Path) -> None:
    client = _fake_client(tmp_path)

    # Fetch success
    fetch_worker = FetchGroupingsWorker(client)
    loaded: list[object] = []
    fetch_worker.groupings_loaded.connect(loaded.append)
    fetch_worker.run()
    assert len(loaded) == 1
    assert loaded[0] == client.get_groupings.return_value

    # Fetch error
    client.get_groupings.side_effect = MusicClientError("boom")
    errors: list[str] = []
    fetch_worker_err = FetchGroupingsWorker(client)
    fetch_worker_err.error_occurred.connect(errors.append)
    fetch_worker_err.run()
    assert errors == ["boom"]

    # Create success with progress callback
    def fake_generate(request, *, progress_callback=None):
        if progress_callback:
            progress_callback(GenerationProgress(1, 3, "Working"))
        return GenerationResult("Temp", ["Set-1"], 4)

    client.generate_playlists.side_effect = fake_generate
    req = GenerationRequest("Chill", 1, "Temp", "Set")
    create_worker = CreatePlaylistsWorker(client, req)
    progress_list: list[object] = []
    results: list[object] = []
    create_worker.progress_updated.connect(progress_list.append)
    create_worker.generation_succeeded.connect(results.append)
    create_worker.run()
    assert len(progress_list) == 1
    assert len(results) == 1

    # Create error
    client.generate_playlists.side_effect = MusicClientError("failed")
    create_errors: list[str] = []
    create_worker_err = CreatePlaylistsWorker(client, req)
    create_worker_err.error_occurred.connect(create_errors.append)
    create_worker_err.run()
    assert create_errors == ["failed"]


def test_main_window_async_refresh_and_create_flows(
    qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    info_mock = MagicMock()
    crit_mock = MagicMock()
    warn_mock = MagicMock()
    monkeypatch.setattr(QMessageBox, "information", info_mock)
    monkeypatch.setattr(QMessageBox, "critical", crit_mock)
    monkeypatch.setattr(QMessageBox, "warning", warn_mock)

    client = _fake_client(tmp_path)
    client.generate_playlists.return_value = GenerationResult(
        folder_name="Temp Playlists",
        created_playlists=["Chill-1", "Chill-2", "Chill-3"],
        total_tracks_added=6,
        skipped_previous_tracks=6,
    )
    window = MainWindow(client=client, auto_load=False)

    # Trigger refresh synchronously via worker wait
    window.refresh_groupings()
    assert window._fetch_worker is not None
    window._fetch_worker.wait(5000)
    qapp.processEvents()
    assert window.groupings_list.count() == 2

    # Trigger creation flow
    window.start_playlist_generation()
    assert window._create_worker is not None
    window._create_worker.wait(5000)
    qapp.processEvents()
    info_mock.assert_called_once()
    assert "Created 3 playlists" in window.status_label.text()

    # Error handlers & invalid start guard
    window._on_fetch_error("Fetch failed")
    window._on_generation_error("Create failed")
    assert crit_mock.call_count == 2

    window.folder_name_input.setText("")
    window.start_playlist_generation()
    warn_mock.assert_called_once()

    window.close()


def test_main_window_company_logo_and_about_dialog(
    qapp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = _fake_client(tmp_path)
    window = MainWindow(client=client, auto_load=False)

    assert not window.logo_label.pixmap().isNull()
    assert "CompanyB" in window.subtitle_label.text()
    assert not window.windowIcon().isNull()

    dialog = window.create_about_dialog()
    assert dialog.app_name_label.text() == "Local iTunes Tools"
    assert dialog.company_label.text() == "CompanyB"
    assert dialog.version_value_label.text() == window.app_metadata.version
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
    monkeypatch.setattr(MainWindow, "refresh_groupings", lambda self: None)
    assert main([]) == 0


def test_package_version_and_changelog_exist() -> None:
    package_root = Path(__file__).resolve().parents[1]
    pyproject = tomllib.loads((package_root / "pyproject.toml").read_text(encoding="utf-8"))
    assert __version__ == pyproject["project"]["version"]
    assert APP_METADATA.version == __version__
    assert (package_root / "CHANGELOG.md").is_file()
    assert (package_root / "version-names.txt").is_file()
    assert (package_root.parents[1] / "CHANGELOG.md").is_file()
