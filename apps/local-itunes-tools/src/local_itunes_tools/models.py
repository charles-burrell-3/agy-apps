"""Core domain models for playlist generation."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass, field
from enum import Enum


class ExistingFolderBehavior(Enum):
    """How to handle a destination playlist folder that already exists."""

    REUSE_AND_CLEAR = "reuse_clear"
    REUSE_AND_APPEND = "reuse_append"
    REPLACE_FOLDER = "replace"

    @property
    def label(self) -> str:
        """Human-readable label for UI display."""
        labels = {
            ExistingFolderBehavior.REUSE_AND_CLEAR: (
                "Reuse folder and clear existing playlists inside"
            ),
            ExistingFolderBehavior.REUSE_AND_APPEND: ("Reuse folder and keep existing playlists"),
            ExistingFolderBehavior.REPLACE_FOLDER: ("Replace (delete and recreate) folder"),
        }
        return labels[self]


@dataclass(frozen=True)
class Track:
    """Represents a single track in the iTunes / Apple Music library."""

    persistent_id: str
    name: str
    artist: str = ""
    album: str = ""
    grouping: str = ""
    duration_seconds: float = 0.0
    bit_rate_kbps: int = 0
    size_bytes: int = 0
    played_count: int = 0


@dataclass(frozen=True)
class GroupingSummary:
    """Summary of a distinct track grouping and how many tracks belong to it."""

    name: str
    track_count: int
    track_ids: tuple[str, ...] = ()

    def count_new_tracks(self, used_track_ids: Collection[str]) -> int:
        """Return how many tracks in this grouping are not in `used_track_ids`."""
        if not used_track_ids:
            return self.track_count
        if self.track_ids:
            used_set = (
                used_track_ids
                if isinstance(used_track_ids, (set, frozenset))
                else set(used_track_ids)
            )
            return sum(1 for tid in self.track_ids if tid not in used_set)
        return max(0, self.track_count - len(used_track_ids))

    def count_used_tracks(self, used_track_ids: Collection[str]) -> int:
        """Return how many current tracks in this grouping were previously used."""
        return self.track_count - self.count_new_tracks(used_track_ids)


@dataclass(frozen=True)
class PlaylistPlan:
    """Planned playlist name and the tracks assigned to it."""

    name: str
    tracks: list[Track] = field(default_factory=list)


@dataclass(frozen=True)
class PlaylistRun:
    """Record of a playlist generation run associated with a grouping."""

    run_id: str
    grouping: str
    folder_name: str
    prefix: str
    playlist_names: tuple[str, ...]
    track_ids: tuple[str, ...]
    created_at: str
    updated_at: str
    zero_pad: bool = False

    @property
    def playlist_count(self) -> int:
        """Total number of playlists created in this run."""
        return len(self.playlist_names)

    @property
    def track_count(self) -> int:
        """Total number of unique tracks included in this run."""
        return len(self.track_ids)


@dataclass(frozen=True)
class GenerationRequest:
    """User configuration for generating temporary playlists from a grouping."""

    grouping: str
    playlist_count: int
    folder_name: str
    prefix: str
    shuffle: bool = True
    zero_pad: bool = False
    only_new_tracks: bool = False
    existing_folder_behavior: ExistingFolderBehavior = ExistingFolderBehavior.REUSE_AND_CLEAR
    append_to_run_id: str | None = None


@dataclass(frozen=True)
class GenerationProgress:
    """Progress update emitted while creating playlists in Apple Music / iTunes."""

    current_step: int
    total_steps: int
    message: str


@dataclass(frozen=True)
class GenerationResult:
    """Outcome of a playlist generation run."""

    folder_name: str
    created_playlists: list[str]
    total_tracks_added: int
    skipped_previous_tracks: int = 0
    run: PlaylistRun | None = None
    appended: bool = False


class DuplicateMatchMode(Enum):
    """Criteria used to identify duplicate tracks in the library."""

    NAME_ARTIST_ALBUM = "name_artist_album"
    NAME_ARTIST_ALBUM_DURATION = "name_artist_album_duration"
    NAME_ARTIST = "name_artist"

    @property
    def label(self) -> str:
        """Human-readable label for UI display."""
        labels = {
            DuplicateMatchMode.NAME_ARTIST_ALBUM: "Name, Artist & Album (Exact)",
            DuplicateMatchMode.NAME_ARTIST_ALBUM_DURATION: ("Name, Artist, Album & Duration (±2s)"),
            DuplicateMatchMode.NAME_ARTIST: "Name & Artist (Any Album)",
        }
        return labels[self]


class KeepStrategy(Enum):
    """Rule for choosing which copy to keep within each duplicate group."""

    HIGHEST_QUALITY = "highest_quality"
    MOST_PLAYED = "most_played"
    FIRST_IN_LIBRARY = "first_in_library"
    LAST_IN_LIBRARY = "last_in_library"

    @property
    def label(self) -> str:
        """Human-readable label for UI display."""
        labels = {
            KeepStrategy.HIGHEST_QUALITY: "Keep highest quality (bit rate / file size)",
            KeepStrategy.MOST_PLAYED: "Keep most played",
            KeepStrategy.FIRST_IN_LIBRARY: "Keep first in library",
            KeepStrategy.LAST_IN_LIBRARY: "Keep last in library",
        }
        return labels[self]


@dataclass(frozen=True)
class DuplicateGroup:
    """A set of duplicate tracks and the recommended track to keep."""

    key: str
    label: str
    tracks: tuple[Track, ...]
    recommended_keep_id: str

    @property
    def removable_track_ids(self) -> tuple[str, ...]:
        """Track persistent IDs recommended for removal (all except the kept copy)."""
        return tuple(
            track.persistent_id
            for track in self.tracks
            if track.persistent_id != self.recommended_keep_id
        )


@dataclass(frozen=True)
class DeduplicationResult:
    """Outcome of removing selected duplicate tracks from Apple Music / iTunes."""

    requested_count: int
    removed_count: int
    failed_count: int
    removed_track_ids: tuple[str, ...] = ()
