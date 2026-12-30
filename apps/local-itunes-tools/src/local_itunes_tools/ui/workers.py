"""Background QThread workers for non-blocking Music.app operations."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import QThread, Signal

from local_itunes_tools.models import GenerationProgress, GenerationRequest
from local_itunes_tools.music_client import MusicClient


class FetchGroupingsWorker(QThread):
    """Loads track groupings from Apple Music / iTunes in a background thread."""

    groupings_loaded = Signal(object)
    error_occurred = Signal(str)

    def __init__(self, client: MusicClient, parent=None) -> None:
        super().__init__(parent)
        self._client = client

    def run(self) -> None:
        try:
            groupings = self._client.get_groupings()
        except Exception as exc:  # noqa: BLE001
            self.error_occurred.emit(str(exc))
            return
        self.groupings_loaded.emit(groupings)


class CreatePlaylistsWorker(QThread):
    """Creates the destination folder and temporary playlists in a background thread."""

    progress_updated = Signal(object)
    generation_succeeded = Signal(object)
    error_occurred = Signal(str)

    def __init__(self, client: MusicClient, request: GenerationRequest, parent=None) -> None:
        super().__init__(parent)
        self._client = client
        self._request = request

    def _on_progress(self, progress: GenerationProgress) -> None:
        self.progress_updated.emit(progress)

    def run(self) -> None:
        try:
            result = self._client.generate_playlists(
                self._request,
                progress_callback=self._on_progress,
            )
        except Exception as exc:  # noqa: BLE001
            self.error_occurred.emit(str(exc))
            return
        self.generation_succeeded.emit(result)


class ScanLibraryWorker(QThread):
    """Loads all library tracks in a background thread for duplicate detection."""

    progress_updated = Signal(object)
    tracks_loaded = Signal(object)
    error_occurred = Signal(str)

    def __init__(self, client: MusicClient, parent=None) -> None:
        super().__init__(parent)
        self._client = client

    def _on_progress(self, progress: GenerationProgress) -> None:
        self.progress_updated.emit(progress)

    def run(self) -> None:
        try:
            tracks = self._client.get_all_tracks(progress_callback=self._on_progress)
        except Exception as exc:  # noqa: BLE001
            self.error_occurred.emit(str(exc))
            return
        self.tracks_loaded.emit(tracks)


class RemoveDuplicatesWorker(QThread):
    """Removes selected duplicate tracks from Apple Music / iTunes in a background thread."""

    progress_updated = Signal(object)
    removal_succeeded = Signal(object)
    error_occurred = Signal(str)

    def __init__(
        self,
        client: MusicClient,
        track_ids: Sequence[str],
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._client = client
        self._track_ids = tuple(track_ids)

    def _on_progress(self, progress: GenerationProgress) -> None:
        self.progress_updated.emit(progress)

    def run(self) -> None:
        try:
            result = self._client.remove_duplicate_tracks(
                self._track_ids,
                progress_callback=self._on_progress,
            )
        except Exception as exc:  # noqa: BLE001
            self.error_occurred.emit(str(exc))
            return
        self.removal_succeeded.emit(result)
