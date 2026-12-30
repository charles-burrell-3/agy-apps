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
    DeduplicationResult,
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
DEFAULT_SCAN_CHUNK_SIZE = 500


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


def _get_track_count_script(app_name: str) -> str:
    return f"""\
tell application "{app_name}"
    set lib to library playlist 1
    return (count of tracks of lib) as text
end tell
"""


def _get_tracks_chunk_script(app_name: str) -> str:
    return f"""\
on run argv
    set startIdx to (item 1 of argv) as integer
    set endIdx to (item 2 of argv) as integer
    with timeout of 600 seconds
        tell application "{app_name}"
            set lib to library playlist 1
            set totalCount to count of tracks of lib
            if totalCount is 0 or startIdx > totalCount then
                return ""
            end if
            if endIdx > totalCount then
                set endIdx to totalCount
            end if
            script FastLists
                property idList : {{}}
                property nameList : {{}}
                property artistList : {{}}
                property albumList : {{}}
                property grpList : {{}}
                property durList : {{}}
                property brList : {{}}
                property sizeList : {{}}
                property playList : {{}}
                property rowList : {{}}
            end script
            set idList of FastLists to persistent ID of (tracks startIdx thru endIdx of lib)
            set nameList of FastLists to name of (tracks startIdx thru endIdx of lib)
            set artistList of FastLists to artist of (tracks startIdx thru endIdx of lib)
            set albumList of FastLists to album of (tracks startIdx thru endIdx of lib)
            try
                set grpList of FastLists to grouping of (tracks startIdx thru endIdx of lib)
            on error
                set grpList of FastLists to {{}}
            end try
            try
                set durList of FastLists to duration of (tracks startIdx thru endIdx of lib)
            on error
                set durList of FastLists to {{}}
            end try
            try
                set brList of FastLists to bit rate of (tracks startIdx thru endIdx of lib)
            on error
                set brList of FastLists to {{}}
            end try
            try
                set sizeList of FastLists to size of (tracks startIdx thru endIdx of lib)
            on error
                set sizeList of FastLists to {{}}
            end try
            try
                set playList of FastLists to played count of (tracks startIdx thru endIdx of lib)
            on error
                set playList of FastLists to {{}}
            end try
            if class of (idList of FastLists) is not list then
                set idList of FastLists to {{idList of FastLists}}
            end if
            if class of (nameList of FastLists) is not list then
                set nameList of FastLists to {{nameList of FastLists}}
            end if
            if class of (artistList of FastLists) is not list then
                set artistList of FastLists to {{artistList of FastLists}}
            end if
            if class of (albumList of FastLists) is not list then
                set albumList of FastLists to {{albumList of FastLists}}
            end if
            if class of (grpList of FastLists) is not list then
                set grpList of FastLists to {{grpList of FastLists}}
            end if
            if class of (durList of FastLists) is not list then
                set durList of FastLists to {{durList of FastLists}}
            end if
            if class of (brList of FastLists) is not list then
                set brList of FastLists to {{brList of FastLists}}
            end if
            if class of (sizeList of FastLists) is not list then
                set sizeList of FastLists to {{sizeList of FastLists}}
            end if
            if class of (playList of FastLists) is not list then
                set playList of FastLists to {{playList of FastLists}}
            end if
            set us to character id 31
            set chunkCount to count of (idList of FastLists)
            set nameCount to count of (nameList of FastLists)
            set artistCount to count of (artistList of FastLists)
            set albumCount to count of (albumList of FastLists)
            set grpCount to count of (grpList of FastLists)
            set durCount to count of (durList of FastLists)
            set brCount to count of (brList of FastLists)
            set sizeCount to count of (sizeList of FastLists)
            set playCount to count of (playList of FastLists)
            repeat with i from 1 to chunkCount
                set tid to item i of (idList of FastLists)
                if i <= nameCount then
                    set tname to item i of (nameList of FastLists)
                else
                    set tname to ""
                end if
                if i <= artistCount then
                    set tartist to item i of (artistList of FastLists)
                else
                    set tartist to ""
                end if
                if i <= albumCount then
                    set talbum to item i of (albumList of FastLists)
                else
                    set talbum to ""
                end if
                if i <= grpCount then
                    set tgrp to item i of (grpList of FastLists)
                else
                    set tgrp to ""
                end if
                if i <= durCount then
                    set tdur to item i of (durList of FastLists)
                else
                    set tdur to 0
                end if
                if i <= brCount then
                    set tbr to item i of (brList of FastLists)
                else
                    set tbr to 0
                end if
                if i <= sizeCount then
                    set tsize to item i of (sizeList of FastLists)
                else
                    set tsize to 0
                end if
                if i <= playCount then
                    set tplay to item i of (playList of FastLists)
                else
                    set tplay to 0
                end if
                if tname is missing value then set tname to ""
                if tartist is missing value then set tartist to ""
                if talbum is missing value then set talbum to ""
                if tgrp is missing value then set tgrp to ""
                if tdur is missing value then set tdur to 0
                if tbr is missing value then set tbr to 0
                if tsize is missing value then set tsize to 0
                if tplay is missing value then set tplay to 0
                set rowText to (tid as text) & us & (tname as text) & us & (tartist as text)
                set rowText to rowText & us & (talbum as text) & us & (tgrp as text)
                set rowText to rowText & us & (tdur as text) & us & (tbr as text)
                set rowText to rowText & us & (tsize as text) & us & (tplay as text)
                set end of (rowList of FastLists) to rowText
            end repeat
            set AppleScript's text item delimiters to (character id 30)
            return (rowList of FastLists) as text
        end tell
    end timeout
end run
"""


def _delete_tracks_script(app_name: str) -> str:
    return f"""\
on run argv
    with timeout of 600 seconds
        tell application "{app_name}"
            set lib to library playlist 1
            set removedIds to {{}}
            repeat with i from 1 to count of argv
                set trackId to item i of argv
                try
                    set matchedTracks to (every track of lib whose persistent ID is trackId)
                    if (count of matchedTracks) > 0 then
                        delete (item 1 of matchedTracks)
                        set end of removedIds to trackId
                    end if
                end try
            end repeat
            set AppleScript's text item delimiters to (character id 31)
            return removedIds as text
        end tell
    end timeout
end run
"""


def _safe_float(raw: str) -> float:
    try:
        return float(raw.strip())
    except (ValueError, AttributeError):
        return 0.0


def _safe_int(raw: str) -> int:
    try:
        return int(float(raw.strip()))
    except (ValueError, AttributeError):
        return 0


class MusicClient:
    """Client for reading groupings and creating playlists in macOS Music / iTunes."""

    def __init__(
        self,
        app_name: str | None = None,
        *,
        runner: CommandRunner | None = None,
        history: GenerationHistory | None = None,
        batch_size: int = DEFAULT_TRACK_BATCH_SIZE,
        scan_chunk_size: int = DEFAULT_SCAN_CHUNK_SIZE,
    ) -> None:
        resolved_app = detect_music_app() if app_name is None else app_name
        self.app_name = _validate_app_name(resolved_app)
        self._runner: CommandRunner = runner if runner is not None else subprocess.run
        self.history: GenerationHistory = history if history is not None else GenerationHistory()
        if batch_size < 1:
            raise ValueError("batch_size must be >= 1.")
        if scan_chunk_size < 1:
            raise ValueError("scan_chunk_size must be >= 1.")
        self._batch_size = batch_size
        self._scan_chunk_size = scan_chunk_size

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

    @staticmethod
    def _parse_track_rows(raw_output: str) -> list[Track]:
        if not raw_output:
            return []

        tracks: list[Track] = []
        for record in raw_output.split(RECORD_SEPARATOR):
            if not record:
                continue
            parts = record.split(UNIT_SEPARATOR)
            if len(parts) < 4:
                continue
            persistent_id = parts[0].strip()
            if not persistent_id:
                continue
            name = parts[1]
            artist = parts[2]
            album = parts[3]
            grouping = parts[4] if len(parts) > 4 else ""
            duration_seconds = _safe_float(parts[5]) if len(parts) > 5 else 0.0
            bit_rate_kbps = _safe_int(parts[6]) if len(parts) > 6 else 0
            size_bytes = _safe_int(parts[7]) if len(parts) > 7 else 0
            played_count = _safe_int(parts[8]) if len(parts) > 8 else 0
            tracks.append(
                Track(
                    persistent_id=persistent_id,
                    name=name,
                    artist=artist,
                    album=album,
                    grouping=grouping,
                    duration_seconds=duration_seconds,
                    bit_rate_kbps=bit_rate_kbps,
                    size_bytes=size_bytes,
                    played_count=played_count,
                )
            )
        return tracks

    def get_all_tracks(
        self,
        *,
        progress_callback: ProgressCallback | None = None,
    ) -> list[Track]:
        """Fetch metadata for every track in the Apple Music / iTunes library in chunks."""
        raw_count = self._run_applescript(_get_track_count_script(self.app_name))
        try:
            total_tracks = int(raw_count.strip())
        except ValueError as exc:
            raise MusicClientError(
                f"Unexpected track count response from {self.app_name}: '{raw_count}'."
            ) from exc

        if total_tracks <= 0:
            return []

        chunk_script = _get_tracks_chunk_script(self.app_name)
        tracks: list[Track] = []
        ranges = [
            (start, min(start + self._scan_chunk_size - 1, total_tracks))
            for start in range(1, total_tracks + 1, self._scan_chunk_size)
        ]
        total_steps = len(ranges)

        for step_idx, (start_idx, end_idx) in enumerate(ranges, start=1):
            if progress_callback is not None:
                progress_callback(
                    GenerationProgress(
                        current_step=step_idx - 1,
                        total_steps=total_steps,
                        message=(
                            f"Scanning tracks {start_idx:,}–{end_idx:,} of {total_tracks:,}..."
                        ),
                    )
                )
            raw_chunk = self._run_applescript(
                chunk_script,
                args=(str(start_idx), str(end_idx)),
            )
            tracks.extend(self._parse_track_rows(raw_chunk))

        if progress_callback is not None:
            progress_callback(
                GenerationProgress(
                    current_step=total_steps,
                    total_steps=total_steps,
                    message=f"Scanned {len(tracks):,} tracks from {self.app_name}.",
                )
            )
        return tracks

    def remove_duplicate_tracks(
        self,
        track_ids: Sequence[str],
        *,
        progress_callback: ProgressCallback | None = None,
    ) -> DeduplicationResult:
        """Delete the specified track persistent IDs from the library in batches."""
        unique_ids: list[str] = []
        seen: set[str] = set()
        for raw_id in track_ids:
            clean = raw_id.strip()
            if clean and clean not in seen:
                seen.add(clean)
                unique_ids.append(clean)

        if not unique_ids:
            return DeduplicationResult(
                requested_count=0,
                removed_count=0,
                failed_count=0,
                removed_track_ids=(),
            )

        batches = [
            unique_ids[start : start + self._batch_size]
            for start in range(0, len(unique_ids), self._batch_size)
        ]
        total_steps = len(batches)
        removed_ids: list[str] = []
        script = _delete_tracks_script(self.app_name)

        for idx, batch in enumerate(batches, start=1):
            if progress_callback is not None:
                progress_callback(
                    GenerationProgress(
                        current_step=idx - 1,
                        total_steps=total_steps,
                        message=(
                            f"Removing batch {idx} of {total_steps} ({len(batch)} track(s))..."
                        ),
                    )
                )
            raw_removed = self._run_applescript(script, args=batch)
            if raw_removed:
                for removed_id in raw_removed.split(UNIT_SEPARATOR):
                    clean_removed = removed_id.strip()
                    if clean_removed:
                        removed_ids.append(clean_removed)

        removed_count = len(removed_ids)
        failed_count = max(0, len(unique_ids) - removed_count)
        if progress_callback is not None:
            progress_callback(
                GenerationProgress(
                    current_step=total_steps,
                    total_steps=total_steps,
                    message=(f"Removed {removed_count} of {len(unique_ids)} duplicate track(s)."),
                )
            )
        return DeduplicationResult(
            requested_count=len(unique_ids),
            removed_count=removed_count,
            failed_count=failed_count,
            removed_track_ids=tuple(removed_ids),
        )
