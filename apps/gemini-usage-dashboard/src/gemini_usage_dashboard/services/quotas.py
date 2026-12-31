"""Gemini Web App subscription quota windows, rollovers, adjustments, and sync overrides."""

from __future__ import annotations

import calendar
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from gemini_usage_dashboard.models import (
    AppSettings,
    SubscriptionQuota,
    SubscriptionUsageLog,
    SubscriptionWindowHistory,
    db,
    ensure_naive_utc,
    to_iso_utc,
    utc_now,
)
from gemini_usage_dashboard.seed import get_app_settings
from gemini_usage_dashboard.services.rate_limits import evaluate_alert_level


def compute_window_end_utc(quota: SubscriptionQuota, window_start_utc: datetime) -> datetime:
    """Compute the UTC end timestamp for a quota window starting at `window_start_utc`."""
    start = ensure_naive_utc(window_start_utc)
    window_value = max(1, int(quota.window_value or 1))

    if quota.window_type == "rolling_hours":
        return start + timedelta(hours=window_value)
    if quota.window_type == "rolling_days":
        return start + timedelta(days=window_value)

    tz = ZoneInfo(quota.reset_timezone or "UTC")
    local_start = start.replace(tzinfo=UTC).astimezone(tz)
    reset_hour = int(quota.reset_hour) if quota.reset_hour is not None else 0

    if quota.window_type == "daily":
        candidate = local_start.replace(hour=reset_hour, minute=0, second=0, microsecond=0)
        if candidate <= local_start:
            candidate = (candidate + timedelta(days=1)).replace(
                hour=reset_hour, minute=0, second=0, microsecond=0
            )
        return candidate.astimezone(UTC).replace(tzinfo=None)

    if quota.window_type == "monthly":
        year = local_start.year
        month = local_start.month + 1
        if month > 12:
            month = 1
            year += 1
        last_day = calendar.monthrange(year, month)[1]
        day = min(local_start.day, last_day)
        next_local = local_start.replace(
            year=year, month=month, day=day, hour=reset_hour, minute=0, second=0, microsecond=0
        )
        return next_local.astimezone(UTC).replace(tzinfo=None)

    return start + timedelta(hours=window_value)


def _current_window_logs(quota: SubscriptionQuota) -> list[SubscriptionUsageLog]:
    start = ensure_naive_utc(quota.current_window_start_utc)
    return (
        db.session.query(SubscriptionUsageLog)
        .filter(
            SubscriptionUsageLog.quota_id == quota.id,
            SubscriptionUsageLog.timestamp_utc >= start,
        )
        .order_by(SubscriptionUsageLog.timestamp_utc.asc(), SubscriptionUsageLog.id.asc())
        .all()
    )


def rollover_quota_if_expired(
    quota: SubscriptionQuota,
    *,
    now_utc: datetime | None = None,
    commit: bool = True,
) -> bool:
    """Archive the completed window to `subscription_window_history` if expired.

    Returns True if a rollover occurred.
    """
    current = ensure_naive_utc(now_utc) if now_utc is not None else utc_now()
    window_start = ensure_naive_utc(quota.current_window_start_utc)
    window_end = compute_window_end_utc(quota, window_start)

    if current < window_end:
        return False

    logs = _current_window_logs(quota)
    if logs:
        peak_value = max(log.resulting_value for log in logs)
        history = SubscriptionWindowHistory(
            quota_id=quota.id,
            window_start_utc=window_start,
            window_end_utc=window_end,
            peak_value=peak_value,
            limit_value=quota.limit_value,
            adjustment_count=len(logs),
            archived_at_utc=current,
        )
        db.session.add(history)

    # Advance window start to the current active boundary.
    quota.current_window_start_utc = current
    if commit:
        db.session.commit()
    else:
        db.session.flush()
    return True


def get_quota_status(
    quota: SubscriptionQuota,
    *,
    now_utc: datetime | None = None,
    settings: AppSettings | None = None,
) -> dict[str, Any]:
    """Compute live status, percentage, alert level, and countdown for a quota tracker."""
    current = ensure_naive_utc(now_utc) if now_utc is not None else utc_now()
    cfg = settings or get_app_settings()
    rollover_quota_if_expired(quota, now_utc=current, commit=True)

    logs = _current_window_logs(quota)
    used_value = round(logs[-1].resulting_value, 2) if logs else 0.0
    window_start = ensure_naive_utc(quota.current_window_start_utc)
    next_reset = compute_window_end_utc(quota, window_start)
    remaining_seconds = max(0, int((next_reset - current).total_seconds()))

    pct, alert_level = evaluate_alert_level(
        used_value,
        quota.limit_value,
        warning_pct=cfg.warning_threshold_pct,
        critical_pct=cfg.critical_threshold_pct,
    )
    return {
        "id": quota.id,
        "name": quota.name,
        "unit": quota.unit,
        "used_value": used_value,
        "limit_value": quota.limit_value,
        "pct": pct if pct is not None else 0.0,
        "alert_level": alert_level,
        "window_type": quota.window_type,
        "window_value": quota.window_value,
        "window_start_utc": to_iso_utc(window_start),
        "next_reset_utc": to_iso_utc(next_reset),
        "remaining_seconds": remaining_seconds,
        "quick_increments": quota.quick_increments,
        "enabled": quota.enabled,
        "adjustment_count": len(logs),
    }


def adjust_quota(
    quota: SubscriptionQuota,
    delta: float,
    *,
    note: str | None = None,
    now_utc: datetime | None = None,
    settings: AppSettings | None = None,
) -> dict[str, Any]:
    """Apply a relative delta to a quota tracker (clamped to `[0, limit]` for percent)."""
    current = ensure_naive_utc(now_utc) if now_utc is not None else utc_now()
    rollover_quota_if_expired(quota, now_utc=current, commit=False)

    logs = _current_window_logs(quota)
    # If this is the first activity in an idle rolling window, anchor the rolling timer now.
    if not logs and quota.window_type in {"rolling_hours", "rolling_days"} and delta > 0:
        quota.current_window_start_utc = current

    prev_value = logs[-1].resulting_value if logs else 0.0
    next_value = max(0.0, prev_value + float(delta))
    if quota.unit == "percent" and quota.limit_value > 0:
        next_value = min(quota.limit_value, next_value)
    next_value = round(next_value, 2)

    entry = SubscriptionUsageLog(
        quota_id=quota.id,
        timestamp_utc=current,
        event_type="adjust",
        delta=float(delta),
        resulting_value=next_value,
        note=(note.strip()[:255] if note else None),
    )
    db.session.add(entry)
    db.session.commit()
    return get_quota_status(quota, now_utc=current, settings=settings)


def override_quota(
    quota: SubscriptionQuota,
    *,
    used_value: float | None = None,
    mark_capped: bool = False,
    note: str | None = None,
    now_utc: datetime | None = None,
    settings: AppSettings | None = None,
) -> dict[str, Any]:
    """Directly reconcile a quota to an exact value (`Sync %`) or mark it capped (`100%`)."""
    current = ensure_naive_utc(now_utc) if now_utc is not None else utc_now()
    rollover_quota_if_expired(quota, now_utc=current, commit=False)

    logs = _current_window_logs(quota)
    prev_value = logs[-1].resulting_value if logs else 0.0

    if mark_capped:
        target = float(quota.limit_value)
        event_type = "mark_capped"
        default_note = "Marked capped"
    else:
        if used_value is None or float(used_value) < 0:
            raise ValueError("used_value must be a number >= 0.")
        target = float(used_value)
        if quota.unit == "percent" and quota.limit_value > 0:
            target = min(quota.limit_value, target)
        event_type = "override"
        default_note = "Manual sync override"

    if not logs and quota.window_type in {"rolling_hours", "rolling_days"} and target > 0:
        quota.current_window_start_utc = current

    target = round(target, 2)
    entry = SubscriptionUsageLog(
        quota_id=quota.id,
        timestamp_utc=current,
        event_type=event_type,
        delta=round(target - prev_value, 2),
        resulting_value=target,
        note=(note.strip()[:255] if note else default_note),
    )
    db.session.add(entry)
    db.session.commit()
    return get_quota_status(quota, now_utc=current, settings=settings)


def get_all_quota_statuses(
    *,
    include_disabled: bool = False,
    now_utc: datetime | None = None,
    settings: AppSettings | None = None,
) -> list[dict[str, Any]]:
    """Return live status dictionaries for subscription quota trackers."""
    query = db.session.query(SubscriptionQuota)
    if not include_disabled:
        query = query.filter(SubscriptionQuota.enabled.is_(True))
    quotas = query.order_by(SubscriptionQuota.sort_order.asc(), SubscriptionQuota.id.asc()).all()
    return [get_quota_status(q, now_utc=now_utc, settings=settings) for q in quotas]
