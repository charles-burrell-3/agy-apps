"""Application bootstrap for the Local iTunes Tools desktop app."""

from __future__ import annotations

import sys
from collections.abc import Sequence

from PySide6.QtWidgets import QApplication

from cb3_common import COMPANY_NAME, AppMetadata, apply_company_icon
from local_itunes_tools import __version__, __version_name__
from local_itunes_tools.music_client import MusicClient
from local_itunes_tools.ui.main_window import MainWindow

APP_METADATA = AppMetadata(
    name="Local iTunes Tools",
    version=__version__,
    version_name=__version_name__,
    description=(
        "macOS desktop utilities for iTunes / Apple Music: split track groupings into "
        "n temporary playlists inside a playlist folder (with newly-added-only and "
        "append-to-run history) and deduplicate library tracks."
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
    window = MainWindow(client=MusicClient(), metadata=APP_METADATA, auto_load=True)
    window.show()
    return app.exec()
