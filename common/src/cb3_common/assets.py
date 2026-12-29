"""Locate shared CompanyB logo and license assets in dev and installed builds."""

from __future__ import annotations

from pathlib import Path

_PACKAGE_DIR = Path(__file__).resolve().parent


def _candidate_logo_paths() -> tuple[Path, ...]:
    return (
        _PACKAGE_DIR.parents[1] / "logo.png",
        _PACKAGE_DIR / "assets" / "logo.png",
    )


def _candidate_license_paths() -> tuple[Path, ...]:
    return (
        _PACKAGE_DIR.parents[1] / "LICENSE",
        _PACKAGE_DIR.parents[2] / "LICENSE",
        _PACKAGE_DIR / "assets" / "LICENSE",
    )


def get_logo_path() -> Path | None:
    """Return the path to the shared CompanyB logo PNG, or None if unavailable."""
    for candidate in _candidate_logo_paths():
        if candidate.is_file():
            return candidate
    return None


def get_license_path() -> Path | None:
    """Return the path to the shared LICENSE file, or None if unavailable."""
    for candidate in _candidate_license_paths():
        if candidate.is_file():
            return candidate
    return None


def load_license_text() -> str:
    """Read and return the shared license text, or a fallback notice if missing."""
    path = get_license_path()
    if path is None:
        return "License text unavailable."
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return "License text unavailable."
