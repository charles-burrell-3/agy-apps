"""macOS Apple Music / iTunes AppleScript integration."""

from __future__ import annotations

import os
import random
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Protocol

from local_itunes_tools.history import GenerationHistory
from local_itunes_tools.models import (
    ExistingFolderBehavior,
    GenerationProgress,
    GenerationRequest,
    GenerationResult,
    GroupingSummary,
    Track,
)
from local_itunes_tools.planner import (
    distribute_tracks,
    filter_new_tracks,
    next_playlist_index,
    summarize_grouping_entries,
    validate_request,
)

RECORD_SEPARATOR = "\x1e"
UNIT_SEPARATOR = "\x1f"
SUPPORTED_APPS = ("Music", "iTunes")
DEFAULT_TRACK_BATCH_SIZE = 100


class MusicClientError(RuntimeError):
    """Raised when communicating with Apple Music / iTunes fails."""


class PermissionDeniedError(MusicClientError):
    """Raised when macOS blocks Automation Apple Events to Music / iTunes."""


class CommandRunner(Protocol):
    """Callable protocol matching `subprocess.run` for dependency injection in tests."""

    def __call__(
        self,
        args: Sequence[str],
        *,
        input: str | None = None,
        capture_output: bool = True,
        text: bool = True,
        check: bool = False,
    ) -> subprocess.CompletedProcess[str]: ...


ProgressCallback = Callable[[GenerationProgress], None]


def detect_music_app() -> str:
    """Detect whether macOS Apple Music or legacy iTunes is installed."""
    override = os.environ.get("AGY_MUSIC_APP", "").strip()
    if override in SUPPORTED_APPS:
        return override

    music_paths = (
        Path("/System/Applications/Music.app"),
        Path("/Applications/Music.app"),
    )
    if any(path.exists() for path in music_paths):
        return "Music"

    if Path("/Applications/iTunes.app").exists():
        return "iTunes"

    return "Music"


def _validate_app_name(app_name: str) -> str:
    if app_name not in SUPPORTED_APPS:
        allowed = ", ".join(SUPPORTED_APPS)
        raise ValueError(f"Unsupported application '{app_name}'. Expected one of: {allowed}.")
    return app_name


def _get_groupings_script(app_name: str) -> str:
    return f"""\
tell application "{app_name}"
    set lib to library playlist 1
    if (count of tracks of lib) is 0 then
        return ""
    end if
    script FastLists
        property grpList : {{}}
        property idList : {{}}
        property rowList : {{}}
    end script
    set grpList of FastLists to grouping of every track of lib
    set idList of FastLists to persistent ID of every track of lib
    if class of (grpList of FastLists) is not list then
        set grpList of FastLists to {{grpList of FastLists}}
        set idList of FastLists to {{idList of FastLists}}
    end if
    set us to character id 31
    repeat with i from 1 to count of (grpList of FastLists)
        set g to item i of (grpList of FastLists)
        if g is not missing value then
            set gText to g as text
            if gText is not "" then
                set tid to (item i of (idList of FastLists)) as text
                set end of (rowList of FastLists) to gText & us & tid
            end if
        end if
    end repeat
    set AppleScript's text item delimiters to (character id 30)
    return (rowList of FastLists) as text
end tell
"""


def _get_tracks_for_grouping_script(app_name: str) -> str:
    return f"""\
on run argv
    set grp to item 1 of argv
    tell application "{app_name}"
        set lib to library playlist 1
        set matchingCount to count of (every track of lib whose grouping is grp)
        if matchingCount is 0 then
            return ""
        end if
        script TrackLists
            property idList : {{}}
            property nameList : {{}}
            property artistList : {{}}
            property albumList : {{}}
            property rowList : {{}}
        end script
        set idList of TrackLists to persistent ID of (every track of lib whose grouping is grp)
        set nameList of TrackLists to name of (every track of lib whose grouping is grp)
        set artistList of TrackLists to artist of (every track of lib whose grouping is grp)
        set albumList of TrackLists to album of (every track of lib whose grouping is grp)
        if class of (idList of TrackLists) is not list then
            set idList of TrackLists to {{idList of TrackLists}}
            set nameList of TrackLists to {{nameList of TrackLists}}
            set artistList of TrackLists to {{artistList of TrackLists}}
            set albumList of TrackLists to {{albumList of TrackLists}}
        end if
        set us to character id 31
        repeat with i from 1 to count of (idList of TrackLists)
            set tid to item i of (idList of TrackLists)
            set tname to item i of (nameList of TrackLists)
            set tartist to item i of (artistList of TrackLists)
            set talbum to item i of (albumList of TrackLists)
            if tname is missing value then set tname to ""
            if tartist is missing value then set tartist to ""
            if talbum is missing value then set talbum to ""
            set rowText to (tid as text) & us & (tname as text)
            set rowText to rowText & us & (tartist as text) & us & (talbum as text)
            set end of (rowList of TrackLists) to rowText
        end repeat
        set AppleScript's text item delimiters to (character id 30)
        return (rowList of TrackLists) as text
    end tell
end run
"""


def _ensure_folder_script(app_name: str) -> str:
    return f"""\
on run argv
    set folderName to item 1 of argv
    set folderMode to item 2 of argv
    tell application "{app_name}"
        set matchingFolders to (every folder playlist whose name is folderName)
        if (count of matchingFolders) > 0 then
            set targetFolder to item 1 of matchingFolders
            if folderMode is "replace" then
                repeat with f in matchingFolders
                    delete f
                end repeat
                set targetFolder to make new folder playlist with properties {{name:folderName}}
            else if folderMode is "reuse_clear" then
                set folderId to persistent ID of targetFolder
                set childrenToDelete to {{}}
                repeat with p in (every user playlist)
                    try
                        if persistent ID of (parent of p) is folderId then
                            set end of childrenToDelete to p
                        end if
                    end try
                end repeat
                repeat with childPlaylist in childrenToDelete
                    try
                        delete childPlaylist
                    end try
                end repeat
            end if
        else
            set targetFolder to make new folder playlist with properties {{name:folderName}}
        end if
        return persistent ID of targetFolder
    end tell
end run
"""


def _create_playlist_script(app_name: str) -> str:
    return f"""\
on run argv
    set folderId to item 1 of argv
    set playlistName to item 2 of argv
    tell application "{app_name}"
        set targetFolder to first folder playlist whose persistent ID is folderId
        set props to {{name:playlistName}}
        set newPlaylist to make new user playlist with properties props at targetFolder
        return persistent ID of newPlaylist
    end tell
end run
"""


def _add_tracks_script(app_name: str) -> str:
    return f"""\
on run argv
    set playlistId to item 1 of argv
    with timeout of 600 seconds
        tell application "{app_name}"
            set lib to library playlist 1
            set targetPlaylist to first user playlist whose persistent ID is playlistId
            set addedCount to 0
            repeat with i from 2 to count of argv
                set trackId to item i of argv
                try
                    set matchedTracks to (every track of lib whose persistent ID is trackId)
                    if (count of matchedTracks) > 0 then
                        duplicate (item 1 of matchedTracks) to targetPlaylist
                        set addedCount to addedCount + 1
                    end if
                end try
            end repeat
            return addedCount as text
        end tell
    end timeout
end run
"""


class MusicClient:
    """Client for reading groupings and creating playlists in macOS Music / iTunes."""

    def __init__(
        self,
        app_name: str | None = None,
        *,
        runner: CommandRunner | None = None,
        history: GenerationHistory | None = None,
        batch_size: int = DEFAULT_TRACK_BATCH_SIZE,
    ) -> None:
        resolved_app = detect_music_app() if app_name is None else app_name
        self.app_name = _validate_app_name(resolved_app)
        self._runner: CommandRunner = runner if runner is not None else subprocess.run
        self.history: GenerationHistory = history if history is not None else GenerationHistory()
        if batch_size < 1:
            raise ValueError("batch_size must be >= 1.")
        self._batch_size = batch_size

    def _run_applescript(self, script: str, args: Sequence[str] = ()) -> str:
        command = ["osascript", "-", *args]
        try:
            completed = self._runner(
                command,
                input=script,
                capture_output=True,
                text=True,
                check=False,
            )
        except FileNotFoundError as exc:
            raise MusicClientError(
                "macOS 'osascript' utility was not found. This application requires macOS."
            ) from exc

        if completed.returncode != 0:
            stderr = (completed.stderr or "").strip()
            if "-1743" in stderr or "Not authorized to send Apple events" in stderr:
                raise PermissionDeniedError(
                    f"macOS blocked Automation access to {self.app_name}. "
                    "Grant access in System Settings > Privacy & Security > Automation "
                    "and try again."
                )
            message = stderr or f"osascript exited with status {completed.returncode}."
            raise MusicClientError(f"{self.app_name} scripting error: {message}")

        return (completed.stdout or "").rstrip("\r\n")

    def get_groupings(self) -> list[GroupingSummary]:
        """Fetch all unique non-empty track groupings, counts, and track persistent IDs."""
        raw_output = self._run_applescript(_get_groupings_script(self.app_name))
        if not raw_output:
            return []

        entries: list[tuple[str, str]] = []
        for record in raw_output.split(RECORD_SEPARATOR):
            if not record:
                continue
            if UNIT_SEPARATOR in record:
                grouping_name, track_id = record.split(UNIT_SEPARATOR, 1)
                entries.append((grouping_name, track_id))
            else:
                entries.append((record, ""))
        return summarize_grouping_entries(entries)

    def get_tracks_for_grouping(self, grouping: str) -> list[Track]:
        """Fetch all library tracks whose grouping matches `grouping`."""
        if not grouping or not grouping.strip():
            raise ValueError("Grouping must not be empty.")

        raw_output = self._run_applescript(
            _get_tracks_for_grouping_script(self.app_name),
            args=(grouping,),
        )
        if not raw_output:
            return []

        tracks: list[Track] = []
        for record in raw_output.split(RECORD_SEPARATOR):
            if not record:
                continue
            parts = record.split(UNIT_SEPARATOR)
            if len(parts) < 4:
                continue
            persistent_id, name, artist, album = parts[0], parts[1], parts[2], parts[3]
            if not persistent_id:
                continue
            tracks.append(
                Track(
                    persistent_id=persistent_id,
                    name=name,
                    artist=artist,
                    album=album,
                    grouping=grouping,
                )
            )
        return tracks

    def ensure_folder(
        self,
        folder_name: str,
        behavior: ExistingFolderBehavior = ExistingFolderBehavior.REUSE_AND_CLEAR,
    ) -> str:
        """Create or prepare a folder playlist and return its persistent ID."""
        clean_name = folder_name.strip()
        if not clean_name:
            raise ValueError("Folder name must not be empty.")

        folder_id = self._run_applescript(
            _ensure_folder_script(self.app_name),
            args=(clean_name, behavior.value),
        )
        if not folder_id:
            raise MusicClientError(f"Failed to obtain persistent ID for folder '{clean_name}'.")
        return folder_id

    def create_playlist(self, folder_id: str, playlist_name: str) -> str:
        """Create a user playlist inside the folder identified by `folder_id`."""
        clean_name = playlist_name.strip()
        if not clean_name:
            raise ValueError("Playlist name must not be empty.")

        playlist_id = self._run_applescript(
            _create_playlist_script(self.app_name),
            args=(folder_id, clean_name),
        )
        if not playlist_id:
            raise MusicClientError(f"Failed to obtain persistent ID for playlist '{clean_name}'.")
        return playlist_id

    def add_tracks_to_playlist(self, playlist_id: str, track_ids: Sequence[str]) -> int:
        """Duplicate tracks by persistent ID into an existing playlist in batches."""
        if not track_ids:
            return 0

        total_added = 0
        script = _add_tracks_script(self.app_name)
        for start in range(0, len(track_ids), self._batch_size):
            batch = track_ids[start : start + self._batch_size]
            raw_count = self._run_applescript(script, args=(playlist_id, *batch))
            try:
                total_added += int(raw_count.strip())
            except ValueError as exc:
                raise MusicClientError(
                    f"Unexpected track count response from {self.app_name}: '{raw_count}'."
                ) from exc
        return total_added

    def generate_playlists(
        self,
        request: GenerationRequest,
        *,
        progress_callback: ProgressCallback | None = None,
        rng: random.Random | None = None,
    ) -> GenerationResult:
        """Execute end-to-end temporary playlist generation in Apple Music / iTunes."""
        errors = validate_request(request)
        if errors:
            raise ValueError(" ".join(errors))

        target_run = None
        if request.append_to_run_id is not None:
            target_run = self.history.get_run(request.append_to_run_id)
            if target_run is None:
                raise MusicClientError(
                    f"Past playlist run '{request.append_to_run_id}' was not found in history."
                )
            if target_run.grouping != request.grouping:
                raise ValueError(
                    f"Past run '{target_run.run_id}' belongs to grouping "
                    f"'{target_run.grouping}', not '{request.grouping}'."
                )

        folder_name = (
            target_run.folder_name if target_run is not None else request.folder_name.strip()
        )
        folder_behavior = (
            ExistingFolderBehavior.REUSE_AND_APPEND
            if target_run is not None
            else request.existing_folder_behavior
        )
        prefix = request.prefix.strip()
        start_index = (
            next_playlist_index(target_run.playlist_names, prefix) if target_run is not None else 1
        )
        total_steps = request.playlist_count + 2

        def emit(step: int, message: str) -> None:
            if progress_callback is not None:
                progress_callback(
                    GenerationProgress(
                        current_step=step,
                        total_steps=total_steps,
                        message=message,
                    )
                )

        emit(0, f"Loading tracks for grouping '{request.grouping}'...")
        tracks = self.get_tracks_for_grouping(request.grouping)
        if not tracks:
            raise MusicClientError(
                f"No tracks were found for grouping '{request.grouping}' in {self.app_name}."
            )

        skipped_previous = 0
        if request.only_new_tracks:
            used_ids = self.history.get_used_track_ids(request.grouping)
            tracks, skipped_previous = filter_new_tracks(tracks, used_ids)
            if not tracks:
                raise MusicClientError(
                    f"No newly added tracks found for grouping '{request.grouping}' "
                    f"({skipped_previous} track(s) were already used in previous generations)."
                )

        plans = distribute_tracks(
            tracks,
            request.playlist_count,
            prefix,
            shuffle=request.shuffle,
            zero_pad=request.zero_pad,
            start_index=start_index,
            rng=rng,
        )

        emit(1, f"Preparing playlist folder '{folder_name}'...")
        folder_id = self.ensure_folder(folder_name, folder_behavior)

        created_names: list[str] = []
        total_added = 0
        recorded_ids: list[str] = []
        for idx, plan in enumerate(plans, start=1):
            emit(
                idx + 1,
                f"Creating '{plan.name}' ({len(plan.tracks)} tracks)...",
            )
            playlist_id = self.create_playlist(folder_id, plan.name)
            track_ids = [track.persistent_id for track in plan.tracks]
            added = self.add_tracks_to_playlist(playlist_id, track_ids)
            total_added += added
            if added > 0:
                recorded_ids.extend(track_ids)
            created_names.append(plan.name)

        if target_run is not None:
            saved_run = self.history.append_to_run(
                target_run.run_id,
                playlist_names=created_names,
                track_ids=recorded_ids,
            )
            appended = True
            verb = "Appended"
        else:
            saved_run = self.history.record_run(
                grouping=request.grouping,
                folder_name=folder_name,
                prefix=prefix,
                playlist_names=created_names,
                track_ids=recorded_ids,
                zero_pad=request.zero_pad,
            )
            appended = False
            verb = "Created"

        emit(
            total_steps,
            f"{verb} {len(created_names)} playlists ({total_added} tracks) in '{folder_name}'.",
        )
        return GenerationResult(
            folder_name=folder_name,
            created_playlists=created_names,
            total_tracks_added=total_added,
            skipped_previous_tracks=skipped_previous,
            run=saved_run,
            appended=appended,
        )
