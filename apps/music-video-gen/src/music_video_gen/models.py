"""Domain models for Music Video Generator."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path


def split_minutes_seconds(duration_seconds: float) -> tuple[int, int]:
    """Convert a non-negative duration in seconds to whole `(minutes, seconds)`."""
    if not math.isfinite(duration_seconds) or duration_seconds < 0:
        raise ValueError("Duration must be a finite, non-negative number of seconds.")
    total_seconds = round(duration_seconds)
    return divmod(total_seconds, 60)


def format_duration_clock(duration_seconds: float) -> str:
    """Format a duration in `M:SS` clock notation (minutes and seconds)."""
    minutes, seconds = split_minutes_seconds(duration_seconds)
    return f"{minutes}:{seconds:02d}"


def format_duration_words(duration_seconds: float) -> str:
    """Format a duration in human-readable minutes and seconds."""
    minutes, seconds = split_minutes_seconds(duration_seconds)
    minute_unit = "minute" if minutes == 1 else "minutes"
    second_unit = "second" if seconds == 1 else "seconds"
    return f"{minutes} {minute_unit}, {seconds} {second_unit}"


def format_file_size(size_bytes: int) -> str:
    """Format a byte count into a compact human-readable string."""
    if size_bytes < 0:
        raise ValueError("File size must be non-negative.")
    units = ("B", "KB", "MB", "GB", "TB")
    value = float(size_bytes)
    for unit in units[:-1]:
        if value < 1024.0:
            if unit == "B":
                return f"{int(value)} B"
            return f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{value:.1f} {units[-1]}"


@dataclass(frozen=True)
class TrackInfo:
    """Metadata for a selected local audio track."""

    path: Path
    duration_seconds: float
    file_size_bytes: int
    file_type: str = ""
    data_format: str = ""
    bit_rate_bps: int | None = None

    @property
    def filename(self) -> str:
        """Display filename of the track."""
        return self.path.name

    @property
    def duration_clock(self) -> str:
        """Track length formatted as `M:SS`."""
        return format_duration_clock(self.duration_seconds)

    @property
    def duration_words(self) -> str:
        """Track length formatted as `X minutes, Y seconds`."""
        return format_duration_words(self.duration_seconds)

    @property
    def file_size_display(self) -> str:
        """Human-readable file size."""
        return format_file_size(self.file_size_bytes)


@dataclass(frozen=True)
class Project:
    """A saved Music Video Generator project associated with a single audio track."""

    id: int
    name: str
    track: TrackInfo
    created_at: str
    updated_at: str

    @property
    def track_name(self) -> str:
        """Display name of the project's audio track."""
        return self.track.filename

    @property
    def duration_clock(self) -> str:
        """Track length formatted as `M:SS`."""
        return self.track.duration_clock

    @property
    def duration_words(self) -> str:
        """Track length formatted as `X minutes, Y seconds`."""
        return self.track.duration_words
