"""Unit tests for Web App subscription quota windows, rollovers, and idempotent seeding."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from gemini_usage_dashboard.models import (
    ApiModelConfig,
    SubscriptionQuota,
    SubscriptionWindowHistory,
    db,
)
from gemini_usage_dashboard.seed import add_missing_starter_presets, seed_database
from gemini_usage_dashboard.services.quotas import (
    adjust_quota,
    compute_window_end_utc,
    get_quota_status,
    override_quota,
)


def test_idempotent_seeding_preserves_user_edits_and_restores_missing(app) -> None:
    pro = db.session.query(ApiModelConfig).filter(ApiModelConfig.model_id == "gemini-2.5-pro").one()
    pro.input_price_per_1m = 9.99
    pro.is_user_customized = True
    db.session.commit()

    # Re-running seed_database must NOT overwrite user edits
    seed_database()
    reloaded = (
        db.session.query(ApiModelConfig).filter(ApiModelConfig.model_id == "gemini-2.5-pro").one()
    )
    assert reloaded.input_price_per_1m == pytest.approx(9.99)

    # Deleting one starter model and restoring presets adds only the missing one
    flash = (
        db.session.query(ApiModelConfig).filter(ApiModelConfig.model_id == "gemini-2.5-flash").one()
    )
    db.session.delete(flash)
    db.session.commit()

    restored = add_missing_starter_presets()
    assert restored["models_added"] == 1
    assert restored["quotas_added"] == 0
    assert db.session.query(ApiModelConfig).filter(
        ApiModelConfig.model_id == "gemini-2.5-pro"
    ).one().input_price_per_1m == pytest.approx(9.99)


def test_compute_window_end_all_window_types(app) -> None:
    start = datetime(2026, 12, 30, 10, 0, 0)

    q_hours = SubscriptionQuota(name="h", window_type="rolling_hours", window_value=5)
    assert compute_window_end_utc(q_hours, start) == datetime(2026, 12, 30, 15, 0, 0)

    q_days = SubscriptionQuota(name="d", window_type="rolling_days", window_value=7)
    assert compute_window_end_utc(q_days, start) == datetime(2027, 1, 6, 10, 0, 0)

    q_daily = SubscriptionQuota(
        name="day", window_type="daily", window_value=1, reset_timezone="UTC", reset_hour=0
    )
    assert compute_window_end_utc(q_daily, start) == datetime(2026, 12, 31, 0, 0, 0)

    q_monthly = SubscriptionQuota(
        name="mon", window_type="monthly", window_value=1, reset_timezone="UTC", reset_hour=0
    )
    assert compute_window_end_utc(q_monthly, start) == datetime(2027, 1, 30, 0, 0, 0)


def test_quota_adjust_override_mark_capped_and_rollover_archive(app) -> None:
    quota = (
        db.session.query(SubscriptionQuota)
        .filter(SubscriptionQuota.name == "5-Hour Compute Allowance")
        .one()
    )
    t0 = datetime(2026, 12, 30, 12, 0, 0)
    quota.current_window_start_utc = t0
    db.session.commit()

    # Weighted quick-log adjustments
    s1 = adjust_quota(quota, 10, note="Deep Research", now_utc=t0 + timedelta(minutes=5))
    assert s1["used_value"] == 10.0
    assert s1["alert_level"] == "normal"

    # Undo clamps cleanly at 0
    s2 = adjust_quota(quota, -50, note="Undo", now_utc=t0 + timedelta(minutes=10))
    assert s2["used_value"] == 0.0

    # Sync % override triggers warning at 75%
    s3 = override_quota(quota, used_value=75, now_utc=t0 + timedelta(minutes=20))
    assert s3["used_value"] == 75.0
    assert s3["alert_level"] == "warning"

    # Mark Capped hits 100% critical
    s4 = override_quota(quota, mark_capped=True, now_utc=t0 + timedelta(minutes=30))
    assert s4["used_value"] == 100.0
    assert s4["alert_level"] == "critical"

    # Invalid negative override raises ValueError
    with pytest.raises(ValueError, match="used_value"):
        override_quota(quota, used_value=-5, now_utc=t0 + timedelta(minutes=35))

    # Advance past 5-hour rolling expiry -> archives previous window & resets usage to 0
    after_expiry = t0 + timedelta(hours=6)
    s5 = get_quota_status(quota, now_utc=after_expiry)
    assert s5["used_value"] == 0.0
    assert s5["alert_level"] == "normal"

    archived = (
        db.session.query(SubscriptionWindowHistory)
        .filter(SubscriptionWindowHistory.quota_id == quota.id)
        .all()
    )
    assert len(archived) == 1
    assert archived[0].peak_value == 100.0
    assert archived[0].adjustment_count == 4
