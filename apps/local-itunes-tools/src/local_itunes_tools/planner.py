"""Pure planning and distribution logic for temporary grouping playlists."""

from __future__ import annotations

import random
import re
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Sequence

from local_itunes_tools.models import GenerationRequest, GroupingSummary, PlaylistPlan, Track


def summarize_groupings(raw_groupings: Iterable[str]) -> list[GroupingSummary]:
    """Aggregate raw grouping strings into sorted unique GroupingSummary entries.

    Blank or whitespace-only values are ignored. Exact non-empty grouping strings
    are preserved so subsequent queries against Music.app match reliably.
    """
    counts: Counter[str] = Counter()
    for raw in raw_groupings:
        if raw and raw.strip():
            counts[raw] += 1

    return [
        GroupingSummary(name=name, track_count=count)
        for name, count in sorted(counts.items(), key=lambda item: item[0].casefold())
    ]


def summarize_grouping_entries(
    entries: Iterable[tuple[str, str]],
) -> list[GroupingSummary]:
    """Aggregate `(grouping, persistent_id)` pairs into sorted GroupingSummary entries."""
    counts: Counter[str] = Counter()
    ids_by_grouping: dict[str, list[str]] = defaultdict(list)
    for grouping, persistent_id in entries:
        if grouping and grouping.strip():
            counts[grouping] += 1
            if persistent_id:
                ids_by_grouping[grouping].append(persistent_id)

    return [
        GroupingSummary(
            name=name,
            track_count=count,
            track_ids=tuple(ids_by_grouping.get(name, ())),
        )
        for name, count in sorted(counts.items(), key=lambda item: item[0].casefold())
    ]


def filter_new_tracks(
    tracks: Sequence[Track],
    used_track_ids: Collection[str],
) -> tuple[list[Track], int]:
    """Return `(new_tracks, skipped_count)` excluding tracks already in `used_track_ids`."""
    if not used_track_ids:
        return list(tracks), 0
    used_set = (
        used_track_ids if isinstance(used_track_ids, (set, frozenset)) else set(used_track_ids)
    )
    new_tracks = [track for track in tracks if track.persistent_id not in used_set]
    skipped = len(tracks) - len(new_tracks)
    return new_tracks, skipped


def format_playlist_name(
    prefix: str,
    index: int,
    total_count: int,
    *,
    zero_pad: bool = False,
) -> str:
    """Format a 1-based playlist name as `{prefix}-{number}`."""
    if index < 1:
        raise ValueError("Playlist index must be >= 1.")
    if total_count < 1:
        raise ValueError("Total playlist count must be >= 1.")

    clean_prefix = prefix.strip()
    if not clean_prefix:
        raise ValueError("Playlist prefix must not be empty.")

    if zero_pad:
        width = max(2, len(str(total_count)))
        number_str = f"{index:0{width}d}"
    else:
        number_str = str(index)

    return f"{clean_prefix}-{number_str}"


def validate_request(request: GenerationRequest, available_tracks: int | None = None) -> list[str]:
    """Validate a GenerationRequest and return a list of human-readable errors."""
    errors: list[str] = []

    if not request.grouping or not request.grouping.strip():
        errors.append("Please select a grouping.")
    if request.playlist_count < 1:
        errors.append("Number of playlists must be at least 1.")
    if not request.folder_name or not request.folder_name.strip():
        errors.append("Please specify a temporary playlist folder name.")
    if not request.prefix or not request.prefix.strip():
        errors.append("Please specify a playlist name prefix.")
    if available_tracks is not None and available_tracks <= 0:
        if request.only_new_tracks:
            errors.append(
                "No newly added tracks found for this grouping. Refresh after updating your "
                "library, uncheck 'Only use newly added songs', or reset history."
            )
        else:
            errors.append("The selected grouping has no tracks.")

    return errors


def next_playlist_index(existing_playlist_names: Iterable[str], prefix: str) -> int:
    """Return the next 1-based sequence number for `{prefix}-{number}` playlists.

    Scans existing playlist names matching `{prefix}-<digits>` and returns
    `max_number + 1`, or `1` if none match.
    """
    clean_prefix = prefix.strip()
    if not clean_prefix:
        return 1

    pattern = re.compile(rf"^{re.escape(clean_prefix)}-(\d+)$")
    highest = 0
    for name in existing_playlist_names:
        match = pattern.match(name.strip())
        if match is not None:
            highest = max(highest, int(match.group(1)))
    return highest + 1


def preview_distribution(
    track_count: int,
    playlist_count: int,
    prefix: str,
    *,
    zero_pad: bool = False,
    start_index: int = 1,
) -> list[tuple[str, int]]:
    """Compute `(playlist_name, expected_track_count)` pairs without needing track objects."""
    if playlist_count < 1:
        raise ValueError("Number of playlists must be at least 1.")
    if track_count < 0:
        raise ValueError("Track count must be >= 0.")
    if start_index < 1:
        raise ValueError("start_index must be >= 1.")

    end_index = start_index + playlist_count - 1
    base_size, remainder = divmod(track_count, playlist_count)
    preview: list[tuple[str, int]] = []
    for offset in range(playlist_count):
        number = start_index + offset
        name = format_playlist_name(prefix, number, end_index, zero_pad=zero_pad)
        size = base_size + (1 if offset < remainder else 0)
        preview.append((name, size))
    return preview


def distribute_tracks(
    tracks: Sequence[Track],
    playlist_count: int,
    prefix: str,
    *,
    shuffle: bool = True,
    zero_pad: bool = False,
    start_index: int = 1,
    rng: random.Random | None = None,
) -> list[PlaylistPlan]:
    """Distribute tracks evenly into `playlist_count` planned playlists.

    When `shuffle` is True, tracks are shuffled before round-robin assignment so each
    playlist receives an equal share (differing by at most 1 track). When `shuffle` is
    False, tracks are split into contiguous balanced chunks preserving library order.
    """
    if playlist_count < 1:
        raise ValueError("Number of playlists must be at least 1.")
    if start_index < 1:
        raise ValueError("start_index must be >= 1.")

    ordered_tracks = list(tracks)
    if shuffle:
        generator = rng if rng is not None else random.Random()
        generator.shuffle(ordered_tracks)

    buckets: list[list[Track]] = [[] for _ in range(playlist_count)]
    if shuffle:
        for idx, track in enumerate(ordered_tracks):
            buckets[idx % playlist_count].append(track)
    else:
        base_size, remainder = divmod(len(ordered_tracks), playlist_count)
        cursor = 0
        for bucket_idx in range(playlist_count):
            size = base_size + (1 if bucket_idx < remainder else 0)
            buckets[bucket_idx] = ordered_tracks[cursor : cursor + size]
            cursor += size

    end_index = start_index + playlist_count - 1
    plans: list[PlaylistPlan] = []
    for offset, bucket in enumerate(buckets):
        number = start_index + offset
        name = format_playlist_name(prefix, number, end_index, zero_pad=zero_pad)
        plans.append(PlaylistPlan(name=name, tracks=bucket))
    return plans
