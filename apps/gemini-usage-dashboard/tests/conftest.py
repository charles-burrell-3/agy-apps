"""Shared pytest fixtures with isolated in-memory SQLite databases."""

from __future__ import annotations

import pytest

from gemini_usage_dashboard import create_app
from gemini_usage_dashboard.models import db


@pytest.fixture()
def app():
    flask_app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "SECRET_KEY": "test-secret",
        }
    )
    with flask_app.app_context():
        yield flask_app
        db.session.remove()
        db.drop_all()
        db.engine.dispose()


@pytest.fixture()
def client(app):
    return app.test_client()
