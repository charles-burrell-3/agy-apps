"""Application bootstrap for the Music Video Generator desktop app."""

from __future__ import annotations

import sys
from collections.abc import Sequence

from PySide6.QtWidgets import QApplication

from cb3_common import apply_company_icon
from music_video_gen.database import ProjectRepository
from music_video_gen.ui.main_window import DEFAULT_APP_METADATA, MainWindow

APP_METADATA = DEFAULT_APP_METADATA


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
    window = MainWindow(repository=ProjectRepository(), metadata=APP_METADATA)
    window.show()
    return app.exec()
