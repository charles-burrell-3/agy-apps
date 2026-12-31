"""Flask application factory for the Gemini Usage & Limits Dashboard."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from flask import Flask

from cb3_common.assets import load_license_text
from cb3_common.metadata import COMPANY_NAME, DEFAULT_DEVELOPER, DEFAULT_EMAIL, DEFAULT_LICENSE
from gemini_usage_dashboard.config import DefaultConfig
from gemini_usage_dashboard.models import db
from gemini_usage_dashboard.seed import get_app_settings, seed_database
from gemini_usage_dashboard.services.alerts import evaluate_global_banners

__all__ = ["__version__", "__version_name__", "create_app"]
__version__ = "0.1.0"
__version_name__ = "The Patriarch"

CHANGELOG_URL = "https://github.com/charles-burrell-3/agy-apps/blob/main/apps/gemini-usage-dashboard/CHANGELOG.md"


def _load_changelog_text() -> str:
    candidate = Path(__file__).resolve().parents[2] / "CHANGELOG.md"
    if candidate.is_file():
        return candidate.read_text(encoding="utf-8")
    return "Changelog is unavailable."


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    """Create and configure the Flask application via the Application Factory pattern."""
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
    )
    app.config.from_object(DefaultConfig)

    if test_config is not None:
        app.config.update(test_config)

    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        app.config["SQLALCHEMY_DATABASE_URI"] = DefaultConfig.build_database_uri()

    db.init_app(app)

    from gemini_usage_dashboard.routes.api_usage import api_usage_bp
    from gemini_usage_dashboard.routes.dashboard import dashboard_bp
    from gemini_usage_dashboard.routes.settings import settings_bp
    from gemini_usage_dashboard.routes.subscriptions import subscriptions_bp

    app.register_blueprint(dashboard_bp)
    app.register_blueprint(api_usage_bp)
    app.register_blueprint(subscriptions_bp)
    app.register_blueprint(settings_bp)

    version_display = f"{__version__} ({__version_name__})" if __version_name__ else __version__
    app_info = {
        "name": "Gemini Usage & Limits Dashboard",
        "version": __version__,
        "version_display": version_display,
        "company": COMPANY_NAME,
        "developer": f"{DEFAULT_DEVELOPER} ({DEFAULT_EMAIL})",
        "license_type": DEFAULT_LICENSE,
        "license_text": load_license_text(),
        "changelog_url": CHANGELOG_URL,
        "changelog_text": _load_changelog_text(),
    }

    @app.context_processor
    def inject_global_context() -> dict[str, Any]:
        settings = get_app_settings()
        return {
            "app_info": app_info,
            "app_settings": settings,
            "global_banners": evaluate_global_banners(settings=settings),
            "proxy_enabled": bool(app.config.get("PROXY_ENABLED", False)),
        }

    with app.app_context():
        db.create_all()
        seed_database()

    return app
