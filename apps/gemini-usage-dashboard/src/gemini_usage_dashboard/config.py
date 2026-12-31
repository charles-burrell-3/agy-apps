"""Configuration objects for the Gemini Usage & Limits Dashboard."""

from __future__ import annotations

import os
from pathlib import Path


def default_instance_dir() -> Path:
    """Return the local `instance/` directory anchored to the app root."""
    app_root = Path(__file__).resolve().parents[2]
    if (app_root / "pyproject.toml").is_file():
        return app_root / "instance"
    return Path.cwd() / "instance"


def default_database_uri() -> str:
    """Resolve the SQLite database URI from env vars or local app `instance/usage.db`."""
    explicit_uri = os.environ.get("SQLALCHEMY_DATABASE_URI", "").strip()
    if explicit_uri:
        return explicit_uri

    db_path_env = os.environ.get("GEMINI_DASHBOARD_DB_PATH", "").strip()
    if db_path_env:
        db_path = Path(db_path_env).expanduser().resolve()
    else:
        db_path = default_instance_dir() / "usage.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{db_path}"


class DefaultConfig:
    """Default local-first configuration bound to 127.0.0.1."""

    SECRET_KEY = os.environ.get("SECRET_KEY", "local-dev-gemini-usage-dashboard")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    HOST = os.environ.get("GEMINI_DASHBOARD_HOST", "127.0.0.1")
    PORT = int(os.environ.get("GEMINI_DASHBOARD_PORT", "5000"))
    PROXY_ENABLED = False
    JSON_SORT_KEYS = False

    @staticmethod
    def build_database_uri() -> str:
        return default_database_uri()


class TestConfig(DefaultConfig):
    """Isolated in-memory configuration for pytest."""

    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
