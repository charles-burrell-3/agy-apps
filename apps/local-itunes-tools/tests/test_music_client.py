"""Unit tests for the macOS Apple Music / iTunes AppleScript client."""

from __future__ import annotations

import random
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

from local_itunes_tools.history import GenerationHistory
from local_itunes_tools.models import (
    ExistingFolderBehavior,
    GenerationProgress,
    GenerationRequest,
    GroupingSummary,
    Track,
)
from local_itunes_tools.music_client import (
    RECORD_SEPARATOR,
    UNIT_SEPARATOR,
    MusicClient,
    MusicClientError,
    PermissionDeniedError,
    _add_tracks_script,
    _create_playlist_script,
    _delete_tracks_script,
    _ensure_folder_script,
    _get_groupings_script,
    _get_track_count_script,
    _get_tracks_chunk_script,
    _get_tracks_for_grouping_script,
    detect_music_app,
)


class FakeRunner:
    """Deterministic fake for `subprocess.run` recording all osascript calls."""

    def __init__(self, responses: list[subprocess.CompletedProcess[str]]) -> None:
        self._responses = list(responses)
        self.calls: list[tuple[list[str], str | None]] = []

    def __call__(
        self,
        args: Sequence[str],
        *,
        input: str | None = None,
        capture_output: bool = True,
        text: bool = True,
        check: bool = False,
    ) -> subprocess.CompletedProcess[str]:
        self.calls.append((list(args), input))
        if not self._responses:
            raise AssertionError(f"Unexpected command call: {args}")
        return self._responses.pop(0)


def _ok(stdout: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(args=["osascript"], returncode=0, stdout=stdout, stderr="")


def _err(stderr: str, code: int = 1) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(
        args=["osascript"],
        returncode=code,
        stdout="",
        stderr=stderr,
    )


def test_detect_music_app_respects_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGY_MUSIC_APP", "iTunes")
    assert detect_music_app() == "iTunes"


def test_detect_music_app_falls_back_to_installed_paths(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AGY_MUSIC_APP", raising=False)
    monkeypatch.setattr(Path, "exists", lambda self: str(self) == "/Applications/iTunes.app")
    assert detect_music_app() == "iTunes"

    monkeypatch.setattr(Path, "exists", lambda self: False)
    assert detect_music_app() == "Music"


def test_client_rejects_invalid_app_and_batch_size() -> None:
    with pytest.raises(ValueError, match="Unsupported application"):
        MusicClient("Spotify")
    with pytest.raises(ValueError, match="batch_size"):
        MusicClient("Music", batch_size=0)


def test_get_groupings_parses_record_separated_output(tmp_path: Path) -> None:
    stdout = (
        RECORD_SEPARATOR.join(
            [
                UNIT_SEPARATOR.join(["Focus", "PID1"]),
                UNIT_SEPARATOR.join(["Cardio", "PID2"]),
                UNIT_SEPARATOR.join(["Focus", "PID3"]),
                "LegacyPlain",
                "",
            ]
        )
        + "\n"
    )
    runner = FakeRunner([_ok(stdout)])
    client = MusicClient("Music", runner=runner, history=GenerationHistory(tmp_path / "h.json"))

    groupings = client.get_groupings()
    assert groupings == [
        GroupingSummary(name="Cardio", track_count=1, track_ids=("PID2",)),
        GroupingSummary(name="Focus", track_count=2, track_ids=("PID1", "PID3")),
        GroupingSummary(name="LegacyPlain", track_count=1, track_ids=()),
    ]
    assert runner.calls[0][0] == ["osascript", "-"]
    assert 'tell application "Music"' in (runner.calls[0][1] or "")


def test_get_groupings_empty_library() -> None:
    client = MusicClient("Music", runner=FakeRunner([_ok("")]))
    assert client.get_groupings() == []


def test_get_tracks_for_grouping_parses_tracks_and_skips_malformed() -> None:
    row1 = UNIT_SEPARATOR.join(["PID1", "Song One", "Artist A", "Album X"])
    row2 = UNIT_SEPARATOR.join(["PID2", "Song Two", "", ""])
    malformed = "BAD_ROW"
    empty_id = UNIT_SEPARATOR.join(["", "Missing ID", "A", "B"])
    stdout = RECORD_SEPARATOR.join([row1, malformed, empty_id, row2, ""])

    runner = FakeRunner([_ok(stdout)])
    client = MusicClient("iTunes", runner=runner)

    tracks = client.get_tracks_for_grouping("Workout")
    assert tracks == [
        Track("PID1", "Song One", "Artist A", "Album X", "Workout"),
        Track("PID2", "Song Two", "", "", "Workout"),
    ]
    assert runner.calls[0][0] == ["osascript", "-", "Workout"]
    assert 'tell application "iTunes"' in (runner.calls[0][1] or "")


def test_get_tracks_for_grouping_empty_and_validation() -> None:
    client = MusicClient("Music", runner=FakeRunner([_ok("")]))
    assert client.get_tracks_for_grouping("Empty") == []
    with pytest.raises(ValueError):
        client.get_tracks_for_grouping("  ")


def test_ensure_folder_and_create_playlist_validate_and_return_ids() -> None:
    runner = FakeRunner([_ok("FOLDER_ID\n"), _ok("PLAYLIST_ID\n")])
    client = MusicClient("Music", runner=runner)

    folder_id = client.ensure_folder("  Temp Folder  ", ExistingFolderBehavior.REPLACE_FOLDER)
    assert folder_id == "FOLDER_ID"
    assert runner.calls[0][0] == ["osascript", "-", "Temp Folder", "replace"]

    playlist_id = client.create_playlist(folder_id, " Mix-1 ")
    assert playlist_id == "PLAYLIST_ID"
    assert runner.calls[1][0] == ["osascript", "-", "FOLDER_ID", "Mix-1"]


def test_ensure_folder_and_create_playlist_error_cases() -> None:
    client = MusicClient("Music", runner=FakeRunner([_ok(""), _ok("")]))
    with pytest.raises(ValueError):
        client.ensure_folder("   ")
    with pytest.raises(MusicClientError, match="persistent ID for folder"):
        client.ensure_folder("Temp")
    with pytest.raises(ValueError):
        client.create_playlist("FID", "")
    with pytest.raises(MusicClientError, match="persistent ID for playlist"):
        client.create_playlist("FID", "Mix-1")


def test_add_tracks_to_playlist_batches_and_parses_counts() -> None:
    runner = FakeRunner([_ok("2\n"), _ok("1\n")])
    client = MusicClient("Music", runner=runner, batch_size=2)

    assert client.add_tracks_to_playlist("PL1", []) == 0
    added = client.add_tracks_to_playlist("PL1", ["T1", "T2", "T3"])
    assert added == 3
    assert runner.calls[0][0] == ["osascript", "-", "PL1", "T1", "T2"]
    assert runner.calls[1][0] == ["osascript", "-", "PL1", "T3"]


def test_add_tracks_to_playlist_raises_on_non_integer_response() -> None:
    client = MusicClient("Music", runner=FakeRunner([_ok("not-a-number")]))
    with pytest.raises(MusicClientError, match="Unexpected track count"):
        client.add_tracks_to_playlist("PL1", ["T1"])


def test_permission_denied_and_missing_osascript_errors() -> None:
    perm_client = MusicClient(
        "Music",
        runner=FakeRunner(
            [_err("execution error: Not authorized to send Apple events to Music. (-1743)")]
        ),
    )
    with pytest.raises(PermissionDeniedError, match="Privacy & Security > Automation"):
        perm_client.get_groupings()

    generic_client = MusicClient("Music", runner=FakeRunner([_err("Some error")]))
    with pytest.raises(MusicClientError, match="Some error"):
        generic_client.get_groupings()

    def missing_runner(*_args, **_kwargs):
        raise FileNotFoundError("osascript")

    missing_client = MusicClient("Music", runner=missing_runner)
    with pytest.raises(MusicClientError, match="osascript"):
        missing_client.get_groupings()


def test_generate_playlists_end_to_end_orchestration(tmp_path: Path) -> None:
    rows = RECORD_SEPARATOR.join(
        [
            UNIT_SEPARATOR.join(["T1", "One", "A", "Alb"]),
            UNIT_SEPARATOR.join(["T2", "Two", "A", "Alb"]),
            UNIT_SEPARATOR.join(["T3", "Three", "A", "Alb"]),
        ]
    )
    runner = FakeRunner(
        [
            _ok(rows),  # get_tracks_for_grouping
            _ok("FOLDER123"),  # ensure_folder
            _ok("PL1"),  # create_playlist #1
            _ok("2"),  # add_tracks #1
            _ok("PL2"),  # create_playlist #2
            _ok("1"),  # add_tracks #2
        ]
    )
    history = GenerationHistory(tmp_path / "history.json")
    client = MusicClient("Music", runner=runner, history=history)
    progress_events: list[GenerationProgress] = []

    req = GenerationRequest(
        grouping="Workout",
        playlist_count=2,
        folder_name="Temp Lists",
        prefix="Work",
        shuffle=True,
        existing_folder_behavior=ExistingFolderBehavior.REUSE_AND_CLEAR,
    )
    result = client.generate_playlists(
        req,
        progress_callback=progress_events.append,
        rng=random.Random(7),
    )

    assert result.folder_name == "Temp Lists"
    assert result.created_playlists == ["Work-1", "Work-2"]
    assert result.total_tracks_added == 3
    assert result.skipped_previous_tracks == 0
    assert result.appended is False
    assert result.run is not None
    assert result.run.folder_name == "Temp Lists"
    assert result.run.created_at == result.run.updated_at
    assert result.run.playlist_names == ("Work-1", "Work-2")
    assert history.get_used_track_ids("Workout") == frozenset({"T1", "T2", "T3"})
    assert len(progress_events) == 5
    assert progress_events[-1].current_step == progress_events[-1].total_steps


def test_generate_playlists_append_to_past_run_continues_numbering_and_updates_timestamp(
    tmp_path: Path,
) -> None:
    history = GenerationHistory(tmp_path / "history.json")
    initial_run = history.record_run(
        grouping="Workout",
        folder_name="Temp Workouts",
        prefix="Work",
        playlist_names=["Work-1", "Work-2"],
        track_ids=["T1", "T2"],
        timestamp="2026-12-25T09:00:00+00:00",
    )
    rows = RECORD_SEPARATOR.join(
        [
            UNIT_SEPARATOR.join(["T1", "Old One", "A", "Alb"]),
            UNIT_SEPARATOR.join(["T2", "Old Two", "A", "Alb"]),
            UNIT_SEPARATOR.join(["T3", "New Three", "A", "Alb"]),
            UNIT_SEPARATOR.join(["T4", "New Four", "A", "Alb"]),
        ]
    )
    runner = FakeRunner(
        [
            _ok(rows),  # get_tracks
            _ok("FOLDER_ID"),  # ensure_folder (reuse_append)
            _ok("PL3"),  # create_playlist Work-3
            _ok("1"),  # add T3
            _ok("PL4"),  # create_playlist Work-4
            _ok("1"),  # add T4
        ]
    )
    client = MusicClient("Music", runner=runner, history=history)
    req = GenerationRequest(
        grouping="Workout",
        playlist_count=2,
        folder_name="Ignored Because Run Folder Used",
        prefix="Work",
        shuffle=False,
        only_new_tracks=True,
        existing_folder_behavior=ExistingFolderBehavior.REPLACE_FOLDER,
        append_to_run_id=initial_run.run_id,
    )
    result = client.generate_playlists(req)
    assert result.appended is True
    assert result.folder_name == "Temp Workouts"
    assert result.created_playlists == ["Work-3", "Work-4"]
    assert result.total_tracks_added == 2
    assert result.skipped_previous_tracks == 2
    # Folder mode must be forced to reuse_append when appending to a past run
    assert runner.calls[1][0] == ["osascript", "-", "Temp Workouts", "reuse_append"]
    assert runner.calls[2][0] == ["osascript", "-", "FOLDER_ID", "Work-3"]
    assert runner.calls[4][0] == ["osascript", "-", "FOLDER_ID", "Work-4"]

    assert result.run is not None
    assert result.run.created_at == "2026-12-25T09:00:00+00:00"
    assert result.run.updated_at != result.run.created_at
    assert result.run.playlist_names == ("Work-1", "Work-2", "Work-3", "Work-4")
    assert result.run.track_ids == ("T1", "T2", "T3", "T4")

    # Missing run ID or mismatched grouping errors
    missing_req = GenerationRequest(
        grouping="Workout",
        playlist_count=1,
        folder_name="F",
        prefix="P",
        append_to_run_id="does-not-exist",
    )
    with pytest.raises(MusicClientError, match="was not found"):
        client.generate_playlists(missing_req)

    mismatch_req = GenerationRequest(
        grouping="Chill",
        playlist_count=1,
        folder_name="F",
        prefix="P",
        append_to_run_id=initial_run.run_id,
    )
    with pytest.raises(ValueError, match="belongs to grouping"):
        client.generate_playlists(mismatch_req)


def test_generate_playlists_only_new_tracks_skips_previous_and_errors_when_none_new(
    tmp_path: Path,
) -> None:
    history = GenerationHistory(tmp_path / "history.json")
    history.record_tracks("Workout", ["T1", "T2"])

    updated_rows = RECORD_SEPARATOR.join(
        [
            UNIT_SEPARATOR.join(["T1", "Old One", "A", "Alb"]),
            UNIT_SEPARATOR.join(["T2", "Old Two", "A", "Alb"]),
            UNIT_SEPARATOR.join(["T3", "New Three", "A", "Alb"]),
            UNIT_SEPARATOR.join(["T4", "New Four", "A", "Alb"]),
        ]
    )
    runner = FakeRunner(
        [
            _ok(updated_rows),  # run 1: get_tracks
            _ok("FOLDER_ID"),  # ensure_folder
            _ok("PL1"),  # create_playlist #1
            _ok("1"),  # add_tracks #1
            _ok("PL2"),  # create_playlist #2
            _ok("1"),  # add_tracks #2
            _ok(updated_rows),  # run 2: get_tracks -> 0 new remaining
        ]
    )
    client = MusicClient("Music", runner=runner, history=history)

    req = GenerationRequest(
        grouping="Workout",
        playlist_count=2,
        folder_name="Temp",
        prefix="New",
        shuffle=False,
        only_new_tracks=True,
    )
    result = client.generate_playlists(req)
    assert result.total_tracks_added == 2
    assert result.skipped_previous_tracks == 2
    # Verify only T3 and T4 were sent to add_tracks_to_playlist
    assert runner.calls[3][0] == ["osascript", "-", "PL1", "T3"]
    assert runner.calls[5][0] == ["osascript", "-", "PL2", "T4"]
    assert history.get_used_track_ids("Workout") == frozenset({"T1", "T2", "T3", "T4"})

    with pytest.raises(MusicClientError, match="No newly added tracks"):
        client.generate_playlists(req)


def test_generate_playlists_validates_request_and_handles_no_tracks() -> None:
    client = MusicClient("Music", runner=FakeRunner([_ok("")]))

    invalid_req = GenerationRequest(grouping="", playlist_count=2, folder_name="F", prefix="P")
    with pytest.raises(ValueError, match="select a grouping"):
        client.generate_playlists(invalid_req)

    valid_req = GenerationRequest(grouping="Empty", playlist_count=2, folder_name="F", prefix="P")
    with pytest.raises(MusicClientError, match="No tracks were found"):
        client.generate_playlists(valid_req)


def test_get_all_tracks_parses_metadata_in_chunks_and_handles_edge_cases() -> None:
    rec1 = UNIT_SEPARATOR.join(
        ["ID1", "Track One", "Artist A", "Album A", "Workout", "215.5", "320", "8500000", "12"]
    )
    rec2 = UNIT_SEPARATOR.join(
        ["ID2", "Track Two", "Artist B", "Album B", "", "bad-float", "bad-int", "", "3"]
    )
    bad_short = UNIT_SEPARATOR.join(["ID3", "Only Two"])
    blank_id = UNIT_SEPARATOR.join(["", "No ID", "A", "B", "", "100", "128", "1000", "0"])
    chunk1 = RECORD_SEPARATOR.join([rec1, ""])
    chunk2 = RECORD_SEPARATOR.join([rec2, bad_short, blank_id])

    runner = FakeRunner([_ok("3"), _ok(chunk1), _ok(chunk2), _ok("0"), _ok("not-a-num")])
    client = MusicClient("Music", runner=runner, scan_chunk_size=2)
    progress_events: list[GenerationProgress] = []

    tracks = client.get_all_tracks(progress_callback=progress_events.append)
    assert len(tracks) == 2
    assert runner.calls[1][0] == ["osascript", "-", "1", "2"]
    assert runner.calls[2][0] == ["osascript", "-", "3", "3"]
    assert progress_events[0].current_step == 0
    assert progress_events[0].total_steps == 2
    assert progress_events[-1].current_step == 2
    assert tracks[0] == Track(
        persistent_id="ID1",
        name="Track One",
        artist="Artist A",
        album="Album A",
        grouping="Workout",
        duration_seconds=215.5,
        bit_rate_kbps=320,
        size_bytes=8_500_000,
        played_count=12,
    )
    assert tracks[1].persistent_id == "ID2"
    assert tracks[1].duration_seconds == 0.0
    assert tracks[1].bit_rate_kbps == 0
    assert tracks[1].size_bytes == 0
    assert tracks[1].played_count == 3

    assert client.get_all_tracks() == []
    assert client._parse_track_rows("") == []

    with pytest.raises(MusicClientError, match="Unexpected track count"):
        client.get_all_tracks()

    with pytest.raises(ValueError, match="scan_chunk_size"):
        MusicClient("Music", runner=runner, scan_chunk_size=0)


def test_remove_duplicate_tracks_batches_dedupes_and_reports_progress() -> None:
    runner = FakeRunner(
        [
            _ok(UNIT_SEPARATOR.join(["ID1", "ID2"])),
            _ok("ID3"),
        ]
    )
    client = MusicClient("Music", runner=runner, batch_size=2)
    progress_events: list[GenerationProgress] = []

    result = client.remove_duplicate_tracks(
        ["ID1", "ID2", "ID1", "  ", "ID3", "ID4"],
        progress_callback=progress_events.append,
    )
    assert result.requested_count == 4
    assert result.removed_count == 3
    assert result.failed_count == 1
    assert result.removed_track_ids == ("ID1", "ID2", "ID3")
    assert runner.calls[0][0] == ["osascript", "-", "ID1", "ID2"]
    assert runner.calls[1][0] == ["osascript", "-", "ID3", "ID4"]
    assert progress_events[0].current_step == 0
    assert progress_events[-1].current_step == 2
    assert "Removed 3 of 4" in progress_events[-1].message

    empty_result = client.remove_duplicate_tracks(["", "  "])
    assert empty_result.requested_count == 0
    assert empty_result.removed_count == 0
    assert empty_result.removed_track_ids == ()


@pytest.mark.skipif(
    sys.platform != "darwin" or shutil.which("osacompile") is None,
    reason="Requires macOS osacompile",
)
@pytest.mark.parametrize(
    "script_builder",
    [
        _get_groupings_script,
        _get_tracks_for_grouping_script,
        _get_track_count_script,
        _get_tracks_chunk_script,
        _delete_tracks_script,
        _ensure_folder_script,
        _create_playlist_script,
        _add_tracks_script,
    ],
)
def test_applescripts_compile_against_music_dictionary(tmp_path: Path, script_builder) -> None:
    app_name = detect_music_app()
    output_scpt = tmp_path / f"{script_builder.__name__}.scpt"
    completed = subprocess.run(
        ["osacompile", "-o", str(output_scpt)],
        input=script_builder(app_name),
        text=True,
        capture_output=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert output_scpt.exists()
