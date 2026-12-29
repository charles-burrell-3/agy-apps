"""Unit tests for audio duration formatting and inspection."""

from __future__ import annotations

import math
import subprocess
import wave
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from music_video_gen.audio import (
    AUDIO_FILE_DIALOG_FILTER,
    AudioInspectionError,
    inspect_audio_file,
    parse_afinfo_output,
)
from music_video_gen.models import (
    TrackInfo,
    format_duration_clock,
    format_duration_words,
    format_file_size,
    split_minutes_seconds,
)


def _create_wav(path: Path, *, duration_seconds: float = 3.0, sample_rate: int = 8000) -> Path:
    """Create a valid mono 16-bit PCM WAV file of the requested duration."""
    frame_count = int(round(duration_seconds * sample_rate))
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(b"\x00\x00" * frame_count)
    return path


@pytest.mark.parametrize(
    ("seconds", "expected_tuple", "expected_clock", "expected_words"),
    [
        (0.0, (0, 0), "0:00", "0 minutes, 0 seconds"),
        (1.0, (0, 1), "0:01", "0 minutes, 1 second"),
        (61.0, (1, 1), "1:01", "1 minute, 1 second"),
        (59.6, (1, 0), "1:00", "1 minute, 0 seconds"),
        (225.4, (3, 45), "3:45", "3 minutes, 45 seconds"),
        (3665.0, (61, 5), "61:05", "61 minutes, 5 seconds"),
    ],
)
def test_duration_formatting(
    seconds: float,
    expected_tuple: tuple[int, int],
    expected_clock: str,
    expected_words: str,
) -> None:
    assert split_minutes_seconds(seconds) == expected_tuple
    assert format_duration_clock(seconds) == expected_clock
    assert format_duration_words(seconds) == expected_words


@pytest.mark.parametrize("bad_value", [-0.1, -10.0, math.nan, math.inf, -math.inf])
def test_duration_formatting_rejects_invalid_values(bad_value: float) -> None:
    with pytest.raises(ValueError, match="non-negative"):
        split_minutes_seconds(bad_value)


@pytest.mark.parametrize(
    ("size_bytes", "expected"),
    [
        (0, "0 B"),
        (512, "512 B"),
        (1536, "1.5 KB"),
        (2 * 1024 * 1024, "2.0 MB"),
        (3 * 1024**3, "3.0 GB"),
        (2 * 1024**4, "2.0 TB"),
    ],
)
def test_format_file_size(size_bytes: int, expected: str) -> None:
    assert format_file_size(size_bytes) == expected


def test_format_file_size_rejects_negative() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        format_file_size(-1)


def test_track_info_properties(tmp_path: Path) -> None:
    track = TrackInfo(
        path=tmp_path / "generated-song.mp3",
        duration_seconds=194.2,
        file_size_bytes=4_500_000,
        file_type="MPG3",
        data_format="2 ch, 44100 Hz, .mp3",
        bit_rate_bps=320_000,
    )
    assert track.filename == "generated-song.mp3"
    assert track.duration_clock == "3:14"
    assert track.duration_words == "3 minutes, 14 seconds"
    assert track.file_size_display == "4.3 MB"


def test_audio_file_dialog_filter_includes_common_formats() -> None:
    for ext in ("*.mp3", "*.wav", "*.m4a", "*.flac", "*.aiff"):
        assert ext in AUDIO_FILE_DIALOG_FILTER


def test_parse_afinfo_output_full() -> None:
    sample = (
        "File:           /tmp/song.mp3\n"
        "File type ID:   MPG3\n"
        "Num Tracks:     1\n"
        "----\n"
        "Data format:     2 ch,  44100 Hz, .mp3\n"
        "estimated duration: 215.420 sec\n"
        "bit rate: 320000 bits per second\n"
    )
    duration, file_type, data_format, bit_rate = parse_afinfo_output(sample)
    assert duration == pytest.approx(215.42)
    assert file_type == "MPG3"
    assert data_format == "2 ch,  44100 Hz, .mp3"
    assert bit_rate == 320_000


def test_parse_afinfo_output_missing_duration_raises() -> None:
    with pytest.raises(AudioInspectionError, match="duration"):
        parse_afinfo_output("File type ID: WAVE\n")


def test_inspect_audio_file_real_wav(tmp_path: Path) -> None:
    wav_path = _create_wav(tmp_path / "clip.wav", duration_seconds=75.0)
    info = inspect_audio_file(wav_path)
    assert info.path == wav_path.resolve()
    assert info.duration_seconds == pytest.approx(75.0, abs=0.05)
    assert info.duration_clock == "1:15"
    assert info.duration_words == "1 minute, 15 seconds"
    assert info.file_size_bytes == wav_path.stat().st_size


def test_inspect_audio_file_wave_fallback_when_cli_tools_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    wav_path = _create_wav(tmp_path / "fallback.wav", duration_seconds=125.0)
    monkeypatch.setattr("music_video_gen.audio.shutil.which", lambda _name: None)

    info = inspect_audio_file(wav_path)
    assert info.file_type == "WAVE"
    assert info.duration_clock == "2:05"
    assert info.duration_words == "2 minutes, 5 seconds"
    assert "8000 Hz" in info.data_format


def test_inspect_audio_file_ffprobe_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_mp3 = tmp_path / "synthwave.mp3"
    fake_mp3.write_bytes(b"fake-audio-data")

    monkeypatch.setattr(
        "music_video_gen.audio.shutil.which",
        lambda name: "/usr/local/bin/ffprobe" if name == "ffprobe" else None,
    )
    completed = subprocess.CompletedProcess(
        args=["ffprobe"],
        returncode=0,
        stdout='{"format": {"duration": "242.8", "format_name": "mp3", "bit_rate": "192000"}}',
        stderr="",
    )
    monkeypatch.setattr("music_video_gen.audio.subprocess.run", MagicMock(return_value=completed))

    info = inspect_audio_file(fake_mp3)
    assert info.duration_clock == "4:03"
    assert info.duration_words == "4 minutes, 3 seconds"
    assert info.file_type == "mp3"
    assert info.bit_rate_bps == 192_000


def test_inspect_audio_file_missing_and_directory_and_corrupt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(AudioInspectionError, match="does not exist"):
        inspect_audio_file(tmp_path / "missing.mp3")

    with pytest.raises(AudioInspectionError, match="not a file"):
        inspect_audio_file(tmp_path)

    bad_file = tmp_path / "not-audio.txt"
    bad_file.write_text("hello world", encoding="utf-8")
    monkeypatch.setattr("music_video_gen.audio.shutil.which", lambda _name: None)
    with pytest.raises(AudioInspectionError, match="Unsupported or unreadable"):
        inspect_audio_file(bad_file)


def test_inspect_audio_file_handles_failed_afinfo_and_bad_ffprobe_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bad_file = tmp_path / "broken.ogg"
    bad_file.write_bytes(b"not-valid-audio")

    monkeypatch.setattr("music_video_gen.audio.shutil.which", lambda name: f"/usr/bin/{name}")

    def _fake_run(cmd: list[str], **_kwargs):
        if "afinfo" in cmd[0]:
            return subprocess.CompletedProcess(
                args=cmd, returncode=0, stdout="no duration", stderr=""
            )
        return subprocess.CompletedProcess(
            args=cmd, returncode=0, stdout="{invalid json", stderr=""
        )

    monkeypatch.setattr("music_video_gen.audio.subprocess.run", _fake_run)
    with pytest.raises(AudioInspectionError, match="Unsupported or unreadable"):
        inspect_audio_file(bad_file)
