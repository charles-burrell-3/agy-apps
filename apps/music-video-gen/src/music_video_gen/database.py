"""SQLite persistence for Music Video Generator projects."""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from music_video_gen.models import Project, TrackInfo


class ProjectDatabaseError(RuntimeError):
    """Base error for project database operations."""


class DuplicateProjectNameError(ProjectDatabaseError):
    """Raised when creating or renaming a project to a name that already exists."""


class ProjectNotFoundError(ProjectDatabaseError):
    """Raised when an operation references a project ID that does not exist."""


def default_database_path() -> Path:
    """Return the default SQLite database path local to the app's root directory."""
    override = os.environ.get("MUSIC_VIDEO_GEN_DB_PATH", "").strip()
    if override:
        return Path(override).expanduser()
    app_root = Path(__file__).resolve().parents[2]
    if (app_root / "pyproject.toml").is_file():
        return app_root / "projects.db"
    return Path.cwd() / "projects.db"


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


class ProjectRepository:
    """SQLite-backed repository storing music video projects with unique names."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = (
            Path(db_path).expanduser() if db_path is not None else default_database_path()
        )
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    track_path TEXT NOT NULL,
                    track_name TEXT NOT NULL,
                    duration_seconds REAL NOT NULL,
                    file_size_bytes INTEGER NOT NULL DEFAULT 0,
                    file_type TEXT NOT NULL DEFAULT '',
                    data_format TEXT NOT NULL DEFAULT '',
                    bit_rate_bps INTEGER,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )

    @staticmethod
    def _row_to_project(row: sqlite3.Row) -> Project:
        track = TrackInfo(
            path=Path(row["track_path"]),
            duration_seconds=float(row["duration_seconds"]),
            file_size_bytes=int(row["file_size_bytes"]),
            file_type=str(row["file_type"] or ""),
            data_format=str(row["data_format"] or ""),
            bit_rate_bps=int(row["bit_rate_bps"]) if row["bit_rate_bps"] is not None else None,
        )
        return Project(
            id=int(row["id"]),
            name=str(row["name"]),
            track=track,
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    @staticmethod
    def _validate_name(name: str) -> str:
        clean = name.strip()
        if not clean:
            raise ValueError("Project name must not be empty.")
        return clean

    def project_name_exists(self, name: str, *, exclude_id: int | None = None) -> bool:
        """Return True if a project with `name` (case-insensitive) already exists."""
        clean = name.strip()
        if not clean:
            return False
        with self._connect() as conn:
            if exclude_id is None:
                row = conn.execute(
                    "SELECT 1 FROM projects WHERE name = ? COLLATE NOCASE LIMIT 1",
                    (clean,),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT 1 FROM projects WHERE name = ? COLLATE NOCASE AND id != ? LIMIT 1",
                    (clean, exclude_id),
                ).fetchone()
        return row is not None

    def create_project(self, name: str, track: TrackInfo) -> Project:
        """Save a new project with a unique name and one audio track."""
        clean_name = self._validate_name(name)
        now = utc_now_iso()
        try:
            with self._connect() as conn:
                cursor = conn.execute(
                    """
                    INSERT INTO projects (
                        name,
                        track_path,
                        track_name,
                        duration_seconds,
                        file_size_bytes,
                        file_type,
                        data_format,
                        bit_rate_bps,
                        created_at,
                        updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        clean_name,
                        str(track.path),
                        track.filename,
                        float(track.duration_seconds),
                        int(track.file_size_bytes),
                        track.file_type,
                        track.data_format,
                        track.bit_rate_bps,
                        now,
                        now,
                    ),
                )
                project_id = int(cursor.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise DuplicateProjectNameError(
                f"A project named '{clean_name}' already exists. Please choose a unique name."
            ) from exc

        return Project(
            id=project_id,
            name=clean_name,
            track=track,
            created_at=now,
            updated_at=now,
        )

    def list_projects(self) -> list[Project]:
        """Return all saved projects ordered by most recently updated first."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM projects ORDER BY updated_at DESC, id DESC"
            ).fetchall()
        return [self._row_to_project(row) for row in rows]

    def get_project(self, project_id: int) -> Project | None:
        """Fetch a saved project by its integer ID, or None if not found."""
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        return self._row_to_project(row) if row is not None else None

    def get_project_by_name(self, name: str) -> Project | None:
        """Fetch a saved project by its unique name (case-insensitive)."""
        clean = name.strip()
        if not clean:
            return None
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM projects WHERE name = ? COLLATE NOCASE",
                (clean,),
            ).fetchone()
        return self._row_to_project(row) if row is not None else None

    def update_project_track(self, project_id: int, track: TrackInfo) -> Project:
        """Replace the single audio track associated with an existing project."""
        now = utc_now_iso()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                UPDATE projects
                SET track_path = ?,
                    track_name = ?,
                    duration_seconds = ?,
                    file_size_bytes = ?,
                    file_type = ?,
                    data_format = ?,
                    bit_rate_bps = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    str(track.path),
                    track.filename,
                    float(track.duration_seconds),
                    int(track.file_size_bytes),
                    track.file_type,
                    track.data_format,
                    track.bit_rate_bps,
                    now,
                    project_id,
                ),
            )
            if cursor.rowcount == 0:
                raise ProjectNotFoundError(f"Project with ID {project_id} was not found.")
        updated = self.get_project(project_id)
        assert updated is not None
        return updated

    def rename_project(self, project_id: int, new_name: str) -> Project:
        """Rename an existing project while enforcing unique project names."""
        clean_name = self._validate_name(new_name)
        now = utc_now_iso()
        try:
            with self._connect() as conn:
                cursor = conn.execute(
                    "UPDATE projects SET name = ?, updated_at = ? WHERE id = ?",
                    (clean_name, now, project_id),
                )
                if cursor.rowcount == 0:
                    raise ProjectNotFoundError(f"Project with ID {project_id} was not found.")
        except sqlite3.IntegrityError as exc:
            raise DuplicateProjectNameError(
                f"A project named '{clean_name}' already exists. Please choose a unique name."
            ) from exc
        updated = self.get_project(project_id)
        assert updated is not None
        return updated

    def delete_project(self, project_id: int) -> bool:
        """Delete a project by ID; return True if a row was deleted."""
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        return cursor.rowcount > 0
