"""Persistent history of past playlist runs and previously used tracks."""

from __future__ import annotations

import json
import os
import uuid
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path

from local_itunes_tools.models import PlaylistRun

HISTORY_SCHEMA_VERSION = 2


def default_history_path() -> Path:
    """Return the default macOS application-support path for generation history."""
    override = os.environ.get("LOCAL_ITUNES_TOOLS_HISTORY_PATH", "").strip()
    if override:
        return Path(override).expanduser()
    return Path.home() / "Library" / "Application Support" / "local-itunes-tools" / "history.json"


def utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return datetime.now(UTC).isoformat()


def format_local_timestamp(iso_timestamp: str) -> str:
    """Format an ISO-8601 timestamp into a readable local date/time string."""
    if not iso_timestamp:
        return ""
    try:
        parsed = datetime.fromisoformat(iso_timestamp)
    except ValueError:
        return iso_timestamp
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone().strftime("%Y-%m-%d %H:%M:%S")


def _unique_preserve_order(values: Iterable[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    ordered: list[str] = []
    for val in values:
        if val and val not in seen:
            seen.add(val)
            ordered.append(val)
    return tuple(ordered)


class GenerationHistory:
    """Stores past playlist runs and previously used track IDs per grouping."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path if path is not None else default_history_path()
        self._groupings: dict[str, set[str]] = {}
        self._timestamps: dict[str, str] = {}
        self._runs: dict[str, PlaylistRun] = {}
        self.load()

    def load(self) -> None:
        """Load saved history and runs from disk, tolerating missing or corrupt files."""
        self._groupings = {}
        self._timestamps = {}
        self._runs = {}
        if not self.path.exists():
            return

        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return

        if not isinstance(raw, dict):
            return

        groupings_data = raw.get("groupings", {})
        if isinstance(groupings_data, dict):
            for grouping_name, entry in groupings_data.items():
                if not isinstance(grouping_name, str) or not isinstance(entry, dict):
                    continue
                track_ids = entry.get("used_track_ids", [])
                if isinstance(track_ids, list):
                    cleaned = {str(tid) for tid in track_ids if isinstance(tid, str) and tid}
                    if cleaned:
                        self._groupings[grouping_name] = cleaned
                timestamp = entry.get("last_generated_at")
                if isinstance(timestamp, str) and timestamp:
                    self._timestamps[grouping_name] = timestamp

        runs_data = raw.get("runs", [])
        if isinstance(runs_data, list):
            for item in runs_data:
                run = self._parse_run(item)
                if run is not None:
                    self._runs[run.run_id] = run
                    if run.track_ids:
                        self._groupings.setdefault(run.grouping, set()).update(run.track_ids)

    @staticmethod
    def _parse_run(item: object) -> PlaylistRun | None:
        if not isinstance(item, dict):
            return None
        run_id = item.get("run_id")
        grouping = item.get("grouping")
        folder_name = item.get("folder_name")
        prefix = item.get("prefix")
        created_at = item.get("created_at")
        updated_at = item.get("updated_at")
        if not all(
            isinstance(v, str) and v
            for v in (run_id, grouping, folder_name, prefix, created_at, updated_at)
        ):
            return None

        raw_playlists = item.get("playlist_names", [])
        playlist_names = (
            tuple(p for p in raw_playlists if isinstance(p, str) and p)
            if isinstance(raw_playlists, list)
            else ()
        )
        raw_tracks = item.get("track_ids", [])
        track_ids = (
            _unique_preserve_order(t for t in raw_tracks if isinstance(t, str) and t)
            if isinstance(raw_tracks, list)
            else ()
        )
        zero_pad = bool(item.get("zero_pad", False))
        return PlaylistRun(
            run_id=run_id,
            grouping=grouping,
            folder_name=folder_name,
            prefix=prefix,
            playlist_names=playlist_names,
            track_ids=track_ids,
            created_at=created_at,
            updated_at=updated_at,
            zero_pad=zero_pad,
        )

    def save(self) -> None:
        """Persist current history and past runs atomically to disk."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        serialized_runs = [
            {
                "run_id": run.run_id,
                "grouping": run.grouping,
                "folder_name": run.folder_name,
                "prefix": run.prefix,
                "playlist_names": list(run.playlist_names),
                "track_ids": list(run.track_ids),
                "created_at": run.created_at,
                "updated_at": run.updated_at,
                "zero_pad": run.zero_pad,
            }
            for run in self.get_all_runs()
        ]
        payload = {
            "version": HISTORY_SCHEMA_VERSION,
            "groupings": {
                name: {
                    "used_track_ids": sorted(ids),
                    **(
                        {"last_generated_at": self._timestamps[name]}
                        if name in self._timestamps
                        else {}
                    ),
                }
                for name, ids in sorted(self._groupings.items())
            },
            "runs": serialized_runs,
        }
        tmp_path = self.path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        tmp_path.replace(self.path)

    def get_used_track_ids(self, grouping: str) -> frozenset[str]:
        """Return the set of track persistent IDs previously generated for `grouping`."""
        used = set(self._groupings.get(grouping, set()))
        for run in self._runs.values():
            if run.grouping == grouping:
                used.update(run.track_ids)
        return frozenset(used)

    def get_run(self, run_id: str) -> PlaylistRun | None:
        """Look up a past playlist run by its unique ID."""
        return self._runs.get(run_id)

    def get_all_runs(self) -> list[PlaylistRun]:
        """Return all past runs ordered by most recently updated first."""
        return sorted(
            self._runs.values(),
            key=lambda run: (run.updated_at, run.created_at, run.run_id),
            reverse=True,
        )

    def get_runs_for_grouping(self, grouping: str) -> list[PlaylistRun]:
        """Return past runs associated with `grouping`, newest updated first."""
        return [run for run in self.get_all_runs() if run.grouping == grouping]

    def record_tracks(self, grouping: str, track_ids: Iterable[str]) -> int:
        """Record track persistent IDs as used for `grouping` and persist to disk.

        Returns the number of newly recorded track IDs.
        """
        new_ids = {tid for tid in track_ids if tid}
        if not grouping or not new_ids:
            return 0

        existing = self._groupings.setdefault(grouping, set())
        before = len(existing)
        existing.update(new_ids)
        self._timestamps[grouping] = utc_now_iso()
        self.save()
        return len(existing) - before

    def record_run(
        self,
        *,
        grouping: str,
        folder_name: str,
        prefix: str,
        playlist_names: Iterable[str],
        track_ids: Iterable[str],
        zero_pad: bool = False,
        timestamp: str | None = None,
    ) -> PlaylistRun:
        """Record a brand-new playlist generation run and persist it to disk."""
        now = timestamp if timestamp is not None else utc_now_iso()
        clean_playlists = tuple(name for name in playlist_names if name)
        clean_tracks = _unique_preserve_order(track_ids)
        run = PlaylistRun(
            run_id=uuid.uuid4().hex[:12],
            grouping=grouping,
            folder_name=folder_name,
            prefix=prefix,
            playlist_names=clean_playlists,
            track_ids=clean_tracks,
            created_at=now,
            updated_at=now,
            zero_pad=zero_pad,
        )
        self._runs[run.run_id] = run
        if clean_tracks:
            self._groupings.setdefault(grouping, set()).update(clean_tracks)
        self._timestamps[grouping] = now
        self.save()
        return run

    def append_to_run(
        self,
        run_id: str,
        *,
        playlist_names: Iterable[str],
        track_ids: Iterable[str],
        timestamp: str | None = None,
    ) -> PlaylistRun:
        """Append newly generated playlists and tracks to an existing run.

        Preserves `created_at` (date/time generated) and updates `updated_at`.
        """
        existing = self._runs.get(run_id)
        if existing is None:
            raise KeyError(f"Unknown playlist run ID '{run_id}'.")

        now = timestamp if timestamp is not None else utc_now_iso()
        added_playlists = tuple(name for name in playlist_names if name)
        merged_playlists = existing.playlist_names + added_playlists
        merged_tracks = _unique_preserve_order((*existing.track_ids, *track_ids))

        updated = PlaylistRun(
            run_id=existing.run_id,
            grouping=existing.grouping,
            folder_name=existing.folder_name,
            prefix=existing.prefix,
            playlist_names=merged_playlists,
            track_ids=merged_tracks,
            created_at=existing.created_at,
            updated_at=now,
            zero_pad=existing.zero_pad,
        )
        self._runs[run_id] = updated
        if merged_tracks:
            self._groupings.setdefault(existing.grouping, set()).update(merged_tracks)
        self._timestamps[existing.grouping] = now
        self.save()
        return updated

    def clear_grouping(self, grouping: str) -> bool:
        """Remove saved track history and past runs for a single grouping."""
        matching_run_ids = [
            run_id for run_id, run in self._runs.items() if run.grouping == grouping
        ]
        existed = (
            grouping in self._groupings or grouping in self._timestamps or bool(matching_run_ids)
        )
        self._groupings.pop(grouping, None)
        self._timestamps.pop(grouping, None)
        for run_id in matching_run_ids:
            self._runs.pop(run_id, None)
        if existed:
            self.save()
        return existed

    def clear_all(self) -> None:
        """Remove all saved generation history and past runs."""
        self._groupings.clear()
        self._timestamps.clear()
        self._runs.clear()
        self.save()
