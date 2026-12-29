"""Audio file inspection helpers for reading track duration and metadata."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import wave
from pathlib import Path

from music_video_gen.models import TrackInfo

SUPPORTED_AUDIO_EXTENSIONS: tuple[str, ...] = (
    ".mp3",
    ".wav",
    ".m4a",
    ".aac",
    ".flac",
    ".aiff",
    ".aif",
    ".aifc",
    ".ogg",
    ".opus",
    ".caf",
    ".mp4",
    ".wma",
)

AUDIO_FILE_DIALOG_FILTER = (
    "Audio Files (" + " ".join(f"*{ext}" for ext in SUPPORTED_AUDIO_EXTENSIONS) + ");;All Files (*)"
)

_DURATION_RE = re.compile(r"estimated duration:\s*([0-9]+(?:\.[0-9]+)?)\s*sec", re.IGNORECASE)
_FILE_TYPE_RE = re.compile(r"File type ID:\s*(.+)", re.IGNORECASE)
_DATA_FORMAT_RE = re.compile(r"Data format:\s*(.+)", re.IGNORECASE)
_BIT_RATE_RE = re.compile(r"bit rate:\s*([0-9]+)\s*bits per second", re.IGNORECASE)


class AudioInspectionError(RuntimeError):
    """Raised when an audio file cannot be read or its duration cannot be determined."""


def parse_afinfo_output(output: str) -> tuple[float, str, str, int | None]:
    """Parse duration and format fields from macOS `afinfo` stdout."""
    duration_match = _DURATION_RE.search(output)
    if duration_match is None:
        raise AudioInspectionError("Could not find track duration in afinfo output.")

    duration_seconds = float(duration_match.group(1))
    file_type_match = _FILE_TYPE_RE.search(output)
    data_format_match = _DATA_FORMAT_RE.search(output)
    bit_rate_match = _BIT_RATE_RE.search(output)

    file_type = file_type_match.group(1).strip() if file_type_match else ""
    data_format = data_format_match.group(1).strip() if data_format_match else ""
    bit_rate_bps = int(bit_rate_match.group(1)) if bit_rate_match else None
    return duration_seconds, file_type, data_format, bit_rate_bps


def _inspect_with_afinfo(path: Path) -> TrackInfo | None:
    """Inspect an audio track using macOS's built-in `afinfo` command."""
    afinfo_bin = shutil.which("afinfo")
    if afinfo_bin is None:
        return None

    completed = subprocess.run(
        [afinfo_bin, "-r", str(path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        return None

    try:
        duration_seconds, file_type, data_format, bit_rate_bps = parse_afinfo_output(
            completed.stdout
        )
    except AudioInspectionError:
        return None

    return TrackInfo(
        path=path,
        duration_seconds=duration_seconds,
        file_size_bytes=path.stat().st_size,
        file_type=file_type or path.suffix.lstrip(".").upper(),
        data_format=data_format,
        bit_rate_bps=bit_rate_bps,
    )


def _inspect_with_ffprobe(path: Path) -> TrackInfo | None:
    """Inspect an audio track using `ffprobe` if installed."""
    ffprobe_bin = shutil.which("ffprobe")
    if ffprobe_bin is None:
        return None

    completed = subprocess.run(
        [
            ffprobe_bin,
            "-v",
            "error",
            "-show_entries",
            "format=duration,format_name,bit_rate",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        return None

    try:
        payload = json.loads(completed.stdout)
        fmt = payload.get("format", {})
        duration_raw = fmt.get("duration")
        if duration_raw is None:
            return None
        duration_seconds = float(duration_raw)
        bit_rate_raw = fmt.get("bit_rate")
        bit_rate_bps = int(bit_rate_raw) if bit_rate_raw is not None else None
        file_type = str(fmt.get("format_name") or path.suffix.lstrip(".").upper())
    except (ValueError, TypeError, json.JSONDecodeError):
        return None

    return TrackInfo(
        path=path,
        duration_seconds=duration_seconds,
        file_size_bytes=path.stat().st_size,
        file_type=file_type,
        bit_rate_bps=bit_rate_bps,
    )


def _inspect_with_wave(path: Path) -> TrackInfo | None:
    """Inspect uncompressed PCM `.wav` files using Python's standard `wave` module."""
    try:
        with wave.open(str(path), "rb") as wav_file:
            frame_rate = wav_file.getframerate()
            if frame_rate <= 0:
                return None
            frame_count = wav_file.getnframes()
            channels = wav_file.getnchannels()
            sample_width = wav_file.getsampwidth()
            duration_seconds = frame_count / float(frame_rate)
            bit_rate_bps = frame_rate * channels * sample_width * 8
            data_format = f"{channels} ch, {frame_rate} Hz, {sample_width * 8}-bit PCM"
    except (wave.Error, OSError, EOFError):
        return None

    return TrackInfo(
        path=path,
        duration_seconds=duration_seconds,
        file_size_bytes=path.stat().st_size,
        file_type="WAVE",
        data_format=data_format,
        bit_rate_bps=bit_rate_bps,
    )


def inspect_audio_file(file_path: str | Path) -> TrackInfo:
    """Inspect a local audio file and return its `TrackInfo` including duration."""
    resolved = Path(file_path).expanduser().resolve()
    if not resolved.exists():
        raise AudioInspectionError(f"Audio file does not exist: {resolved}")
    if not resolved.is_file():
        raise AudioInspectionError(f"Selected path is not a file: {resolved}")

    for backend in (_inspect_with_afinfo, _inspect_with_ffprobe, _inspect_with_wave):
        result = backend(resolved)
        if result is not None:
            return result

    raise AudioInspectionError(
        f"Unsupported or unreadable audio file: {resolved.name}. "
        "Please select a valid audio track (such as MP3, WAV, M4A, FLAC, or AIFF)."
    )
