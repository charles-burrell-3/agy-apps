"""Pure track deduplication matching, selection, and display helpers."""

from __future__ import annotations

import math
import re
from collections import defaultdict
from collections.abc import Collection, Sequence

from local_itunes_tools.models import (
    DuplicateGroup,
    DuplicateMatchMode,
    KeepStrategy,
    Track,
)

_WHITESPACE_RE = re.compile(r"\s+")
DEFAULT_DURATION_TOLERANCE_SECONDS = 2.0


def normalize_text(value: str) -> str:
    """Normalize metadata text for case- and whitespace-insensitive comparison."""
    return _WHITESPACE_RE.sub(" ", value.strip()).casefold()


def choose_track_to_keep(tracks: Sequence[Track], strategy: KeepStrategy) -> Track:
    """Select which track copy to keep from a non-empty duplicate group."""
    if not tracks:
        raise ValueError("Cannot choose a track to keep from an empty sequence.")

    if strategy is KeepStrategy.FIRST_IN_LIBRARY:
        return tracks[0]
    if strategy is KeepStrategy.LAST_IN_LIBRARY:
        return tracks[-1]

    if strategy is KeepStrategy.MOST_PLAYED:
        best_idx = max(
            range(len(tracks)),
            key=lambda idx: (
                tracks[idx].played_count,
                tracks[idx].bit_rate_kbps,
                tracks[idx].size_bytes,
                -idx,
            ),
        )
        return tracks[best_idx]

    # HIGHEST_QUALITY (default): prefer higher bit rate, then file size, then plays, then earlier.
    best_idx = max(
        range(len(tracks)),
        key=lambda idx: (
            tracks[idx].bit_rate_kbps,
            tracks[idx].size_bytes,
            tracks[idx].played_count,
            -idx,
        ),
    )
    return tracks[best_idx]


def _cluster_by_duration(
    tracks: Sequence[Track],
    tolerance_seconds: float,
) -> list[list[Track]]:
    """Split tracks with identical metadata into clusters within `tolerance_seconds`."""
    indexed = sorted(enumerate(tracks), key=lambda pair: (pair[1].duration_seconds, pair[0]))
    clusters: list[list[tuple[int, Track]]] = []

    for pair in indexed:
        _, track = pair
        if not clusters:
            clusters.append([pair])
            continue

        anchor_duration = clusters[-1][0][1].duration_seconds
        if abs(track.duration_seconds - anchor_duration) <= tolerance_seconds:
            clusters[-1].append(pair)
        else:
            clusters.append([pair])

    # Restore original library ordering within each cluster.
    result: list[list[Track]] = []
    for cluster in clusters:
        cluster.sort(key=lambda pair: pair[0])
        result.append([track for _, track in cluster])
    return result


def _group_label(tracks: Sequence[Track], match_mode: DuplicateMatchMode) -> str:
    first = tracks[0]
    name = first.name.strip() or "(Untitled)"
    artist = first.artist.strip() or "Unknown Artist"
    if match_mode is DuplicateMatchMode.NAME_ARTIST:
        return f"{name} — {artist}"
    album = first.album.strip() or "Unknown Album"
    return f"{name} — {artist} ({album})"


def find_duplicate_groups(
    tracks: Sequence[Track],
    *,
    match_mode: DuplicateMatchMode = DuplicateMatchMode.NAME_ARTIST_ALBUM,
    keep_strategy: KeepStrategy = KeepStrategy.HIGHEST_QUALITY,
    duration_tolerance_seconds: float = DEFAULT_DURATION_TOLERANCE_SECONDS,
) -> list[DuplicateGroup]:
    """Group duplicate tracks according to `match_mode` and pick a kept copy for each group."""
    if duration_tolerance_seconds < 0:
        raise ValueError("duration_tolerance_seconds must be >= 0.")

    buckets: dict[tuple[str, ...], list[Track]] = defaultdict(list)
    seen_ids: set[str] = set()

    for track in tracks:
        if not track.persistent_id or track.persistent_id in seen_ids:
            continue
        seen_ids.add(track.persistent_id)

        norm_name = normalize_text(track.name)
        if not norm_name:
            continue
        norm_artist = normalize_text(track.artist)
        norm_album = normalize_text(track.album)

        if match_mode is DuplicateMatchMode.NAME_ARTIST:
            key: tuple[str, ...] = (norm_name, norm_artist)
        else:
            key = (norm_name, norm_artist, norm_album)

        buckets[key].append(track)

    groups: list[DuplicateGroup] = []
    for bucket_key, bucket_tracks in buckets.items():
        if len(bucket_tracks) < 2:
            continue

        if match_mode is DuplicateMatchMode.NAME_ARTIST_ALBUM_DURATION:
            subgroups = [
                cluster
                for cluster in _cluster_by_duration(bucket_tracks, duration_tolerance_seconds)
                if len(cluster) >= 2
            ]
        else:
            subgroups = [bucket_tracks]

        for sub_idx, subgroup in enumerate(subgroups):
            kept = choose_track_to_keep(subgroup, keep_strategy)
            label = _group_label(subgroup, match_mode)
            group_key = "|".join((*bucket_key, str(sub_idx)))
            groups.append(
                DuplicateGroup(
                    key=group_key,
                    label=label,
                    tracks=tuple(subgroup),
                    recommended_keep_id=kept.persistent_id,
                )
            )

    groups.sort(key=lambda grp: grp.label.casefold())
    return groups


def count_groups_with_all_selected(
    groups: Sequence[DuplicateGroup],
    selected_ids: Collection[str],
) -> int:
    """Count duplicate groups where every single copy is selected for deletion."""
    selected = (
        selected_ids if isinstance(selected_ids, (set, frozenset)) else frozenset(selected_ids)
    )
    return sum(
        1 for group in groups if all(track.persistent_id in selected for track in group.tracks)
    )


def format_track_duration(duration_seconds: float) -> str:
    """Format a track duration in seconds as `M:SS`, or `—` if unavailable."""
    if not math.isfinite(duration_seconds) or duration_seconds <= 0:
        return "—"
    minutes, seconds = divmod(round(duration_seconds), 60)
    return f"{minutes}:{seconds:02d}"


def format_file_size(size_bytes: int) -> str:
    """Format a track file size in bytes into a compact string, or `—` if unavailable."""
    if size_bytes <= 0:
        return "—"
    units = ("B", "KB", "MB", "GB", "TB")
    value = float(size_bytes)
    for unit in units[:-1]:
        if value < 1024.0:
            if unit == "B":
                return f"{int(value)} B"
            return f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{value:.1f} {units[-1]}"


def format_bit_rate(bit_rate_kbps: int) -> str:
    """Format a track bit rate in kbps, or `—` if unavailable."""
    if bit_rate_kbps <= 0:
        return "—"
    return f"{bit_rate_kbps} kbps"
