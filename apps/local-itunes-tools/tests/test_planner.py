"""Unit tests for playlist planning and distribution logic."""

from __future__ import annotations

import random

import pytest

from local_itunes_tools.models import (
    ExistingFolderBehavior,
    GenerationRequest,
    GroupingSummary,
    Track,
)
from local_itunes_tools.planner import (
    distribute_tracks,
    filter_new_tracks,
    format_playlist_name,
    next_playlist_index,
    preview_distribution,
    summarize_grouping_entries,
    summarize_groupings,
    validate_request,
)


def _make_tracks(count: int) -> list[Track]:
    return [
        Track(
            persistent_id=f"ID{i:04d}",
            name=f"Track {i}",
            artist=f"Artist {i}",
            album="Album",
            grouping="Workout",
        )
        for i in range(1, count + 1)
    ]


def test_summarize_groupings_counts_filters_and_sorts_case_insensitively() -> None:
    raw = ["rock", "", "   ", "Ambient", "rock", "Jazz", "Ambient", "Ambient"]
    result = summarize_groupings(raw)
    assert result == [
        GroupingSummary(name="Ambient", track_count=3),
        GroupingSummary(name="Jazz", track_count=1),
        GroupingSummary(name="rock", track_count=2),
    ]


def test_format_playlist_name_default_and_zero_padded() -> None:
    assert format_playlist_name("Mix", 1, 5) == "Mix-1"
    assert format_playlist_name("  Mix  ", 3, 12, zero_pad=False) == "Mix-3"
    assert format_playlist_name("Mix", 3, 5, zero_pad=True) == "Mix-03"
    assert format_playlist_name("Mix", 3, 120, zero_pad=True) == "Mix-003"


@pytest.mark.parametrize(
    ("prefix", "index", "total"),
    [
        ("", 1, 3),
        ("   ", 1, 3),
        ("Mix", 0, 3),
        ("Mix", 1, 0),
    ],
)
def test_format_playlist_name_rejects_invalid_inputs(prefix: str, index: int, total: int) -> None:
    with pytest.raises(ValueError):
        format_playlist_name(prefix, index, total)


def test_validate_request_reports_all_missing_fields() -> None:
    req = GenerationRequest(
        grouping="  ",
        playlist_count=0,
        folder_name="",
        prefix=" ",
    )
    errors = validate_request(req, available_tracks=0)
    assert len(errors) == 5


def test_validate_request_passes_for_valid_input() -> None:
    req = GenerationRequest(
        grouping="Workout",
        playlist_count=3,
        folder_name="Temp",
        prefix="Run",
        existing_folder_behavior=ExistingFolderBehavior.REPLACE_FOLDER,
    )
    assert validate_request(req, available_tracks=10) == []


def test_preview_distribution_splits_evenly() -> None:
    preview = preview_distribution(10, 3, "Temp")
    assert preview == [("Temp-1", 4), ("Temp-2", 3), ("Temp-3", 3)]


def test_preview_distribution_validates_arguments() -> None:
    with pytest.raises(ValueError):
        preview_distribution(10, 0, "Temp")
    with pytest.raises(ValueError):
        preview_distribution(-1, 3, "Temp")


def test_distribute_tracks_shuffled_is_balanced_and_complete() -> None:
    tracks = _make_tracks(10)
    plans = distribute_tracks(tracks, 3, "Run", shuffle=True, rng=random.Random(42))

    assert [p.name for p in plans] == ["Run-1", "Run-2", "Run-3"]
    assert [len(p.tracks) for p in plans] == [4, 3, 3]

    assigned_ids = [t.persistent_id for p in plans for t in p.tracks]
    original_ids = [t.persistent_id for t in tracks]
    assert sorted(assigned_ids) == sorted(original_ids)
    assert assigned_ids != original_ids


def test_distribute_tracks_sequential_preserves_order() -> None:
    tracks = _make_tracks(7)
    plans = distribute_tracks(tracks, 3, "Seq", shuffle=False, zero_pad=True)

    assert [p.name for p in plans] == ["Seq-01", "Seq-02", "Seq-03"]
    assert [[t.persistent_id for t in p.tracks] for p in plans] == [
        ["ID0001", "ID0002", "ID0003"],
        ["ID0004", "ID0005"],
        ["ID0006", "ID0007"],
    ]


def test_distribute_tracks_handles_more_playlists_than_tracks() -> None:
    tracks = _make_tracks(2)
    plans = distribute_tracks(tracks, 4, "Few", shuffle=False)
    assert [len(p.tracks) for p in plans] == [1, 1, 0, 0]


def test_distribute_tracks_rejects_non_positive_playlist_count() -> None:
    with pytest.raises(ValueError):
        distribute_tracks(_make_tracks(3), 0, "Bad")


def test_summarize_grouping_entries_and_new_track_counts() -> None:
    summaries = summarize_grouping_entries(
        [
            ("Workout", "ID1"),
            ("", "ID99"),
            ("Workout", "ID2"),
            ("Chill", "ID3"),
        ]
    )
    assert summaries == [
        GroupingSummary(name="Chill", track_count=1, track_ids=("ID3",)),
        GroupingSummary(name="Workout", track_count=2, track_ids=("ID1", "ID2")),
    ]
    workout = summaries[1]
    assert workout.count_new_tracks({"ID1"}) == 1
    assert workout.count_used_tracks({"ID1"}) == 1
    assert workout.count_new_tracks(set()) == 2

    # Fallback when track_ids is omitted
    plain = GroupingSummary(name="Legacy", track_count=5)
    assert plain.count_new_tracks({"A", "B"}) == 3


def test_filter_new_tracks_and_only_new_validation() -> None:
    tracks = _make_tracks(4)
    new_tracks, skipped = filter_new_tracks(tracks, {"ID0001", "ID0003"})
    assert [t.persistent_id for t in new_tracks] == ["ID0002", "ID0004"]
    assert skipped == 2

    all_tracks, skipped_zero = filter_new_tracks(tracks, set())
    assert len(all_tracks) == 4
    assert skipped_zero == 0

    req = GenerationRequest(
        grouping="Workout",
        playlist_count=2,
        folder_name="Temp",
        prefix="Run",
        only_new_tracks=True,
    )
    errors = validate_request(req, available_tracks=0)
    assert len(errors) == 1
    assert "No newly added tracks" in errors[0]


def test_next_playlist_index_and_offset_distribution() -> None:
    assert next_playlist_index(["Run-1", "Run-2", "Run-03", "Other-9"], "Run") == 4
    assert next_playlist_index(["Run-1", "Run-2"], "NewPrefix") == 1
    assert next_playlist_index(["Run-1"], "   ") == 1

    preview = preview_distribution(5, 2, "Run", start_index=4)
    assert preview == [("Run-4", 3), ("Run-5", 2)]

    plans = distribute_tracks(_make_tracks(3), 2, "Run", shuffle=False, start_index=4)
    assert [p.name for p in plans] == ["Run-4", "Run-5"]
    assert [len(p.tracks) for p in plans] == [2, 1]

    with pytest.raises(ValueError):
        preview_distribution(5, 2, "Run", start_index=0)
    with pytest.raises(ValueError):
        distribute_tracks(_make_tracks(3), 2, "Run", start_index=0)
