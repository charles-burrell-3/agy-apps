"""Idempotent first-boot seeder loading starter presets from `seed_data.json`."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from gemini_usage_dashboard.models import (
    ApiModelConfig,
    AppSettings,
    SubscriptionQuota,
    db,
    utc_now,
)

SEED_DATA_PATH = Path(__file__).resolve().parent / "seed_data.json"


def load_seed_data() -> dict[str, Any]:
    """Load starter models, tiers, plans, and Web App quota definitions."""
    return json.loads(SEED_DATA_PATH.read_text(encoding="utf-8"))


def get_app_settings() -> AppSettings:
    """Return the singleton `AppSettings` row (creating defaults if missing)."""
    settings = db.session.get(AppSettings, 1)
    if settings is None:
        seed = load_seed_data()["default_settings"]
        settings = AppSettings(id=1, **seed)
        db.session.add(settings)
        db.session.commit()
    return settings


def seed_database() -> None:
    """Seed empty tables on first boot without overwriting any existing user edits."""
    data = load_seed_data()

    if db.session.get(AppSettings, 1) is None:
        db.session.add(AppSettings(id=1, **data["default_settings"]))

    if db.session.query(ApiModelConfig).count() == 0:
        for item in data["starter_models"]:
            db.session.add(ApiModelConfig(**item))

    if db.session.query(SubscriptionQuota).count() == 0:
        now = utc_now()
        for item in data["starter_quotas"]:
            quota_fields = {k: v for k, v in item.items() if k != "quick_increments"}
            quota_fields["quick_increments_json"] = json.dumps(item.get("quick_increments", []))
            quota_fields["current_window_start_utc"] = now
            db.session.add(SubscriptionQuota(**quota_fields))

    db.session.commit()


def add_missing_starter_presets() -> dict[str, int]:
    """Non-destructively insert any missing starter models or Web App quota trackers."""
    data = load_seed_data()
    models_added = 0
    quotas_added = 0

    existing_models = {row[0] for row in db.session.query(ApiModelConfig.model_id).all()}
    for item in data["starter_models"]:
        if item["model_id"] not in existing_models:
            db.session.add(ApiModelConfig(**item))
            models_added += 1

    existing_quotas = {row[0] for row in db.session.query(SubscriptionQuota.name).all()}
    now = utc_now()
    for item in data["starter_quotas"]:
        if item["name"] not in existing_quotas:
            quota_fields = {k: v for k, v in item.items() if k != "quick_increments"}
            quota_fields["quick_increments_json"] = json.dumps(item.get("quick_increments", []))
            quota_fields["current_window_start_utc"] = now
            db.session.add(SubscriptionQuota(**quota_fields))
            quotas_added += 1

    if db.session.get(AppSettings, 1) is None:
        db.session.add(AppSettings(id=1, **data["default_settings"]))

    db.session.commit()
    return {"models_added": models_added, "quotas_added": quotas_added}
