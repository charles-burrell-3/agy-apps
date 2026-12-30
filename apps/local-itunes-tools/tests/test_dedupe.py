"""Unit tests for library track deduplication logic and helpers."""

from __future__ import annotations

import math

import pytest

from local_itunes_tools.dedupe import (
    choose_track_to_keep,
    count_groups_with_all_selected,
    find_duplicate_groups,
    format_bit_rate,
    format_file_size,
    format_track_duration,
    normalize_text,
)
from local_itunes_tools.models import DuplicateMatchMode, KeepStrategy, Track


def _track(
    persistent_id: str,
    name: str,
    artist: str = "Artist",
    album: str = "Album",
    *,
    grouping: str = "",
    duration: float = 200.0,
    bit_rate: int = 256,
    size: int = 5_000_000,
    plays: int = 0,
) -> Track:
    return Track(
        persistent_id=persistent_id,
        name=name,
        artist=artist,
        album=album,
        grouping=grouping,
        duration_seconds=duration,
        bit_rate_kbps=bit_rate,
        size_bytes=size,
        played_count=plays,
    )


def test_normalize_text_collapses_whitespace_and_case() -> None:
    assert normalize_text("  Midnight   City  ") == "midnight city"
    assert normalize_text("") == ""


def test_choose_track_to_keep_strategies() -> None:
    t1 = _track("ID1", "Song", bit_rate=128, size=3_000_000, plays=15)
    t2 = _track("ID2", "Song", bit_rate=320, size=8_000_000, plays=2)
    t3 = _track("ID3", "Song", bit_rate=320, size=9_000_000, plays=1)

    assert choose_track_to_keep([t1, t2, t3], KeepStrategy.HIGHEST_QUALITY) == t3
    assert choose_track_to_keep([t1, t2, t3], KeepStrategy.MOST_PLAYED) == t1
    assert choose_track_to_keep([t1, t2, t3], KeepStrategy.FIRST_IN_LIBRARY) == t1
    assert choose_track_to_keep([t1, t2, t3], KeepStrategy.LAST_IN_LIBRARY) == t3


def test_choose_track_to_keep_empty_raises() -> None:
    with pytest.raises(ValueError, match="empty"):
        choose_track_to_keep([], KeepStrategy.HIGHEST_QUALITY)


def test_find_duplicate_groups_exact_name_artist_album() -> None:
    tracks = [
        _track("ID1", "One More Time", "Daft Punk", "Discovery", bit_rate=128),
        _track("ID2", "  one   more time ", "daft punk", "DISCOVERY", bit_rate=320),
        _track("ID3", "One More Time", "Daft Punk", "Alive 2007", bit_rate=320),
        _track("ID4", "Aerodynamic", "Daft Punk", "Discovery"),
        # Duplicate persistent ID or blank name/id should be ignored safely
        _track("ID2", "One More Time", "Daft Punk", "Discovery", bit_rate=320),
        _track("", "One More Time", "Daft Punk", "Discovery"),
        _track("ID5", "   ", "Daft Punk", "Discovery"),
    ]

    groups = find_duplicate_groups(tracks, match_mode=DuplicateMatchMode.NAME_ARTIST_ALBUM)
    assert len(groups) == 1
    group = groups[0]
    assert [t.persistent_id for t in group.tracks] == ["ID1", "ID2"]
    assert group.recommended_keep_id == "ID2"
    assert group.removable_track_ids == ("ID1",)
    assert "One More Time" in group.label
    assert "Discovery" in group.label


def test_find_duplicate_groups_name_and_artist_across_albums() -> None:
    tracks = [
        _track("ID1", "One More Time", "Daft Punk", "Discovery", plays=5),
        _track("ID2", "One More Time", "Daft Punk", "Greatest Hits", plays=20),
        _track("ID3", "One More Time", "Other Artist", "Discovery", plays=1),
    ]

    groups = find_duplicate_groups(
        tracks,
        match_mode=DuplicateMatchMode.NAME_ARTIST,
        keep_strategy=KeepStrategy.MOST_PLAYED,
    )
    assert len(groups) == 1
    assert [t.persistent_id for t in groups[0].tracks] == ["ID1", "ID2"]
    assert groups[0].recommended_keep_id == "ID2"
    assert groups[0].removable_track_ids == ("ID1",)
    assert groups[0].label == "One More Time — Daft Punk"


def test_find_duplicate_groups_duration_mode_separates_versions() -> None:
    tracks = [
        _track("ID1", "Track A", "Band", "LP", duration=200.0, bit_rate=128),
        _track("ID2", "Track A", "Band", "LP", duration=201.5, bit_rate=320),
        _track("ID3", "Track A", "Band", "LP", duration=340.0, bit_rate=320),
        _track("ID4", "Track A", "Band", "LP", duration=341.0, bit_rate=256),
        _track("ID5", "Track A", "Band", "LP", duration=500.0, bit_rate=320),
    ]

    groups = find_duplicate_groups(
        tracks,
        match_mode=DuplicateMatchMode.NAME_ARTIST_ALBUM_DURATION,
        duration_tolerance_seconds=2.0,
    )
    assert len(groups) == 2
    cluster_ids = sorted([t.persistent_id for t in g.tracks] for g in groups)
    assert cluster_ids == [["ID1", "ID2"], ["ID3", "ID4"]]


def test_find_duplicate_groups_negative_tolerance_raises() -> None:
    with pytest.raises(ValueError, match="duration_tolerance_seconds"):
        find_duplicate_groups([], duration_tolerance_seconds=-1.0)


def test_count_groups_with_all_selected() -> None:
    groups = find_duplicate_groups(
        [
            _track("A1", "Alpha", "Art", "Alb"),
            _track("A2", "Alpha", "Art", "Alb"),
            _track("B1", "Beta", "Art", "Alb"),
            _track("B2", "Beta", "Art", "Alb"),
        ]
    )
    assert count_groups_with_all_selected(groups, ["A1", "B1"]) == 0
    assert count_groups_with_all_selected(groups, ["A1", "A2", "B1"]) == 1
    assert count_groups_with_all_selected(groups, {"A1", "A2", "B1", "B2"}) == 2


def test_enum_labels_and_formatting_helpers() -> None:
    for mode in DuplicateMatchMode:
        assert mode.label
    for strategy in KeepStrategy:
        assert strategy.label

    assert format_track_duration(0) == "—"
    assert format_track_duration(-5) == "—"
    assert format_track_duration(math.nan) == "—"
    assert format_track_duration(65.2) == "1:05"
    assert format_track_duration(199.6) == "3:20"

    assert format_file_size(0) == "—"
    assert format_file_size(-1) == "—"
    assert format_file_size(512) == "512 B"
    assert format_file_size(1536) == "1.5 KB"
    assert format_file_size(5 * 1024 * 1024) == "5.0 MB"
    assert format_file_size(2 * 1024**4) == "2.0 TB"

    assert format_bit_rate(0) == "—"
    assert format_bit_rate(320) == "320 kbps"
