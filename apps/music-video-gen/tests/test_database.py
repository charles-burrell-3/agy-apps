"""Unit tests for SQLite project persistence."""

from __future__ import annotations

from pathlib import Path

import pytest

from music_video_gen.database import (
    DuplicateProjectNameError,
    ProjectNotFoundError,
    ProjectRepository,
    default_database_path,
    format_local_timestamp,
)
from music_video_gen.models import TrackInfo


def _track(tmp_path: Path, filename: str = "song.wav", duration: float = 185.0) -> TrackInfo:
    audio_path = tmp_path / filename
    audio_path.write_bytes(b"0" * 1024)
    return TrackInfo(
        path=audio_path,
        duration_seconds=duration,
        file_size_bytes=1024,
        file_type="WAVE",
        data_format="2 ch, 44100 Hz, Int16",
        bit_rate_bps=1_411_200,
    )


def test_default_database_path_respects_env_override(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    custom = tmp_path / "custom.db"
    monkeypatch.setenv("MUSIC_VIDEO_GEN_DB_PATH", str(custom))
    assert default_database_path() == custom

    monkeypatch.delenv("MUSIC_VIDEO_GEN_DB_PATH", raising=False)
    app_root = Path(__file__).resolve().parents[1]
    assert default_database_path() == app_root / "projects.db"


def test_format_local_timestamp_variants() -> None:
    assert format_local_timestamp("") == ""
    assert format_local_timestamp("not-a-timestamp") == "not-a-timestamp"
    assert len(format_local_timestamp("2026-12-29T12:00:00+00:00")) == 19
    assert len(format_local_timestamp("2026-12-29T12:00:00")) == 19


def test_repository_create_list_get_and_unique_names(tmp_path: Path) -> None:
    db_path = tmp_path / "nested" / "projects.db"
    repo = ProjectRepository(db_path)

    track_a = _track(tmp_path, "aurora.wav", duration=215.4)
    track_b = _track(tmp_path, "nebula.mp3", duration=61.0)

    proj_a = repo.create_project("  Aurora Video  ", track_a)
    assert proj_a.name == "Aurora Video"
    assert proj_a.track_name == "aurora.wav"
    assert proj_a.duration_clock == "3:35"
    assert proj_a.duration_words == "3 minutes, 35 seconds"

    # Case-insensitive uniqueness enforcement
    assert repo.project_name_exists("aurora video") is True
    assert repo.project_name_exists("aurora video", exclude_id=proj_a.id) is False
    assert repo.project_name_exists("   ") is False

    with pytest.raises(DuplicateProjectNameError, match="already exists"):
        repo.create_project("AURORA VIDEO", track_b)

    with pytest.raises(ValueError, match="empty"):
        repo.create_project("   ", track_b)

    proj_b = repo.create_project("Nebula Visual", track_b)

    # Re-open from disk to confirm persistence
    reloaded = ProjectRepository(db_path)
    projects = reloaded.list_projects()
    assert len(projects) == 2
    assert {p.name for p in projects} == {"Aurora Video", "Nebula Visual"}
    assert reloaded.get_project(proj_a.id) == proj_a
    assert reloaded.get_project(99999) is None
    assert reloaded.get_project_by_name("nebula visual") == proj_b
    assert reloaded.get_project_by_name("   ") is None
    assert reloaded.get_project_by_name("missing") is None


def test_repository_update_rename_and_delete(tmp_path: Path) -> None:
    repo = ProjectRepository(tmp_path / "projects.db")
    track1 = _track(tmp_path, "first.wav", duration=120.0)
    track2 = _track(tmp_path, "second.wav", duration=245.0)

    proj1 = repo.create_project("First Project", track1)
    proj2 = repo.create_project("Second Project", track1)

    updated = repo.update_project_track(proj1.id, track2)
    assert updated.track_name == "second.wav"
    assert updated.duration_clock == "4:05"

    with pytest.raises(ProjectNotFoundError):
        repo.update_project_track(99999, track2)

    renamed = repo.rename_project(proj1.id, "Renamed Project")
    assert renamed.name == "Renamed Project"

    with pytest.raises(DuplicateProjectNameError):
        repo.rename_project(proj1.id, "second project")

    with pytest.raises(ProjectNotFoundError):
        repo.rename_project(99999, "Ghost Project")

    assert repo.delete_project(proj2.id) is True
    assert repo.delete_project(proj2.id) is False
    assert len(repo.list_projects()) == 1
