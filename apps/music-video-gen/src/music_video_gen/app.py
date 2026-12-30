"""Application bootstrap for the Music Video Generator desktop app."""

from __future__ import annotations

import sys
from collections.abc import Sequence

from PySide6.QtWidgets import QApplication

from cb3_common import COMPANY_NAME, AppMetadata, apply_company_icon
from music_video_gen import __version__, __version_name__
from music_video_gen.ui.main_window import MainWindow

APP_METADATA = AppMetadata(
    name="Music Video Generator",
    version=__version__,
    version_name=__version_name__,
    description=(
        "macOS desktop application for creating music videos from generated audio tracks. "
        "Select a local audio track to inspect its length in minutes and seconds and prepare "
        "video generation workflows."
    ),
    developer="Charles Burrell",
    email="deltafront@gmail.com",
    license_type="MIT License",
    company=COMPANY_NAME,
)


def create_application(argv: Sequence[str] | None = None) -> QApplication:
    """Create or reuse the QApplication instance."""
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    app = QApplication(list(argv) if argv is not None else sys.argv)
    app.setApplicationName(APP_METADATA.name)
    app.setApplicationVersion(APP_METADATA.version)
    app.setOrganizationName(APP_METADATA.company)
    apply_company_icon(app)
    return app


def main(argv: Sequence[str] | None = None) -> int:
    """Launch the desktop application."""
    app = create_application(argv)
    window = MainWindow(metadata=APP_METADATA)
    window.show()
    return app.exec()
