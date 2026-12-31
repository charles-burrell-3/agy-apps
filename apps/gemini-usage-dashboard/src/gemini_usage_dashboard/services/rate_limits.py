"""Gemini API rate-limit calculations (RPM, TPM, Pacific-midnight RPD, 10-min spend cap)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func

from gemini_usage_dashboard.models import (
    ApiModelConfig,
    ApiUsageEvent,
    AppSettings,
    db,
    ensure_naive_utc,
    to_iso_utc,
    utc_now,
)
from gemini_usage_dashboard.seed import get_app_settings


def evaluate_alert_level(
    used: float,
    limit: float | None,
    *,
    warning_pct: float = 70.0,
    critical_pct: float = 90.0,
) -> tuple[float | None, str]:
    """Return `(percentage, alert_level)` for a usage meter."""
    if limit is None or limit <= 0:
        return None, "normal"
    pct = round((used / limit) * 100.0, 2)
    if pct >= critical_pct:
        return pct, "critical"
    if pct >= warning_pct:
        return pct, "warning"
    return pct, "normal"


def _worst_level(levels: list[str]) -> str:
    order = {"normal": 0, "warning": 1, "critical": 2}
    worst = "normal"
    for level in levels:
        if order.get(level, 0) > order[worst]:
            worst = level
    return worst


def get_rpd_window_bounds_utc(
    now_utc: datetime | None = None,
    timezone_name: str = "America/Los_Angeles",
) -> tuple[datetime, datetime]:
    """Return `(window_start_utc, next_reset_utc)` aligned to midnight in `timezone_name`."""
    current = ensure_naive_utc(now_utc) if now_utc is not None else utc_now()
    tz = ZoneInfo(timezone_name)
    local_now = current.replace(tzinfo=UTC).astimezone(tz)
    local_midnight = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
    next_local_midnight = (local_midnight + timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    start_utc = local_midnight.astimezone(UTC).replace(tzinfo=None)
    end_utc = next_local_midnight.astimezone(UTC).replace(tzinfo=None)
    return start_utc, end_utc


def get_billing_cycle_start_utc(
    now_utc: datetime | None = None,
    reset_day: int = 1,
    timezone_name: str = "America/Los_Angeles",
) -> datetime:
    """Compute the UTC start of the active monthly billing cycle."""
    current = ensure_naive_utc(now_utc) if now_utc is not None else utc_now()
    tz = ZoneInfo(timezone_name)
    local_now = current.replace(tzinfo=UTC).astimezone(tz)
    clamped_day = max(1, min(28, int(reset_day)))
    if local_now.day >= clamped_day:
        cycle_local = local_now.replace(day=clamped_day, hour=0, minute=0, second=0, microsecond=0)
    else:
        first_of_month = local_now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        prev_month_last = first_of_month - timedelta(days=1)
        cycle_local = prev_month_last.replace(
            day=clamped_day, hour=0, minute=0, second=0, microsecond=0
        )
    return cycle_local.astimezone(UTC).replace(tzinfo=None)


def get_ten_minute_spend_snapshot(
    *,
    now_utc: datetime | None = None,
    settings: AppSettings | None = None,
    project_tag: str | None = None,
) -> dict[str, Any]:
    """Calculate rolling 10-minute spend across the project against `spend_cap_10m_usd`."""
    current = ensure_naive_utc(now_utc) if now_utc is not None else utc_now()
    cfg = settings or get_app_settings()
    cutoff = current - timedelta(minutes=10)

    query = db.session.query(func.coalesce(func.sum(ApiUsageEvent.estimated_cost_usd), 0.0)).filter(
        ApiUsageEvent.timestamp_utc >= cutoff,
        ApiUsageEvent.timestamp_utc <= current,
        ApiUsageEvent.is_rate_limited.is_(False),
    )
    if project_tag and project_tag != "all":
        query = query.filter(ApiUsageEvent.project_tag == project_tag)

    used_usd = round(float(query.scalar() or 0.0), 6)
    limit_usd = cfg.spend_cap_10m_usd
    pct, level = evaluate_alert_level(
        used_usd,
        limit_usd,
        warning_pct=cfg.warning_threshold_pct,
        critical_pct=cfg.critical_threshold_pct,
    )
    return {
        "used": used_usd,
        "limit": limit_usd,
        "pct": pct,
        "alert_level": level,
    }


def get_model_rate_limit_snapshot(
    model_id: str,
    *,
    now_utc: datetime | None = None,
    settings: AppSettings | None = None,
    project_tag: str | None = None,
) -> dict[str, Any]:
    """Compute RPM, TPM (cached 1:1), Pacific-midnight RPD, 10-min spend, and 429 count."""
    current = ensure_naive_utc(now_utc) if now_utc is not None else utc_now()
    cfg = settings or get_app_settings()
    model_cfg = db.session.query(ApiModelConfig).filter(ApiModelConfig.model_id == model_id).first()

    minute_cutoff = current - timedelta(seconds=60)
    rpd_start_utc, rpd_reset_utc = get_rpd_window_bounds_utc(current, cfg.api_rpd_timezone)

    def _base_filter(q):
        q = q.filter(
            ApiUsageEvent.model == model_id,
            ApiUsageEvent.timestamp_utc <= current,
            ApiUsageEvent.is_rate_limited.is_(False),
        )
        if project_tag and project_tag != "all":
            q = q.filter(ApiUsageEvent.project_tag == project_tag)
        return q

    minute_row = (
        _base_filter(
            db.session.query(
                func.count(ApiUsageEvent.id),
                func.coalesce(func.sum(ApiUsageEvent.prompt_tokens), 0),
            )
        )
        .filter(ApiUsageEvent.timestamp_utc >= minute_cutoff)
        .one()
    )
    rpm_used = int(minute_row[0] or 0)
    # Cached input tokens are a subset of prompt_tokens and count 1:1 toward TPM.
    tpm_used = int(minute_row[1] or 0)

    rpd_used = int(
        _base_filter(db.session.query(func.count(ApiUsageEvent.id)))
        .filter(ApiUsageEvent.timestamp_utc >= rpd_start_utc)
        .scalar()
        or 0
    )

    rate_limited_q = db.session.query(func.count(ApiUsageEvent.id)).filter(
        ApiUsageEvent.model == model_id,
        ApiUsageEvent.timestamp_utc >= rpd_start_utc,
        ApiUsageEvent.timestamp_utc <= current,
        ApiUsageEvent.is_rate_limited.is_(True),
    )
    if project_tag and project_tag != "all":
        rate_limited_q = rate_limited_q.filter(ApiUsageEvent.project_tag == project_tag)
    rate_limited_24h = int(rate_limited_q.scalar() or 0)

    rpm_limit = model_cfg.rpm_limit if model_cfg else None
    tpm_limit = model_cfg.tpm_limit if model_cfg else None
    rpd_limit = model_cfg.rpd_limit if model_cfg else None

    rpm_pct, rpm_level = evaluate_alert_level(
        rpm_used,
        rpm_limit,
        warning_pct=cfg.warning_threshold_pct,
        critical_pct=cfg.critical_threshold_pct,
    )
    tpm_pct, tpm_level = evaluate_alert_level(
        tpm_used,
        tpm_limit,
        warning_pct=cfg.warning_threshold_pct,
        critical_pct=cfg.critical_threshold_pct,
    )
    rpd_pct, rpd_level = evaluate_alert_level(
        rpd_used,
        rpd_limit,
        warning_pct=cfg.warning_threshold_pct,
        critical_pct=cfg.critical_threshold_pct,
    )

    spend_10m = get_ten_minute_spend_snapshot(
        now_utc=current, settings=cfg, project_tag=project_tag
    )
    alert_level = _worst_level([rpm_level, tpm_level, rpd_level, spend_10m["alert_level"]])
    if rate_limited_24h > 0 and alert_level == "normal":
        alert_level = "warning"

    return {
        "model_id": model_id,
        "display_name": model_cfg.display_name if model_cfg else model_id,
        "rpm": {"used": rpm_used, "limit": rpm_limit, "pct": rpm_pct, "alert_level": rpm_level},
        "tpm": {"used": tpm_used, "limit": tpm_limit, "pct": tpm_pct, "alert_level": tpm_level},
        "rpd": {
            "used": rpd_used,
            "limit": rpd_limit,
            "pct": rpd_pct,
            "alert_level": rpd_level,
            "next_reset_utc": to_iso_utc(rpd_reset_utc),
        },
        "spend_10m_usd": {
            "used": spend_10m["used"],
            "limit": spend_10m["limit"],
            "pct": spend_10m["pct"],
            "alert_level": spend_10m["alert_level"],
        },
        "rate_limited_today": rate_limited_24h,
        "alert_level": alert_level,
    }


def get_all_rate_limit_meters(
    *,
    now_utc: datetime | None = None,
    settings: AppSettings | None = None,
    project_tag: str | None = None,
) -> dict[str, Any]:
    """Build project-wide 10-min spend meter, per-model meters, and peak pressure."""
    current = ensure_naive_utc(now_utc) if now_utc is not None else utc_now()
    cfg = settings or get_app_settings()
    _, rpd_reset_utc = get_rpd_window_bounds_utc(current, cfg.api_rpd_timezone)

    models = (
        db.session.query(ApiModelConfig)
        .filter(ApiModelConfig.enabled.is_(True))
        .order_by(ApiModelConfig.model_id.asc())
        .all()
    )
    spend_10m = get_ten_minute_spend_snapshot(
        now_utc=current, settings=cfg, project_tag=project_tag
    )

    per_model = [
        get_model_rate_limit_snapshot(
            model.model_id, now_utc=current, settings=cfg, project_tag=project_tag
        )
        for model in models
    ]

    all_pcts: list[tuple[float, str]] = []
    if spend_10m["pct"] is not None:
        all_pcts.append((spend_10m["pct"], "10-Min Spend Cap"))

    levels = [spend_10m["alert_level"]]
    total_429_today = 0
    for snap in per_model:
        levels.append(snap["alert_level"])
        total_429_today += snap["rate_limited_today"]
        for dim_key, dim_label in (("rpm", "RPM"), ("tpm", "TPM"), ("rpd", "RPD")):
            dim_pct = snap[dim_key]["pct"]
            if dim_pct is not None:
                all_pcts.append((dim_pct, f"{snap['display_name']} {dim_label}"))

    peak_pct = 0.0
    peak_dimension = "No active limits"
    if all_pcts:
        peak_pct, peak_dimension = max(all_pcts, key=lambda pair: pair[0])

    return {
        "spend_10m_usd": spend_10m,
        "rpd_next_reset_utc": to_iso_utc(rpd_reset_utc),
        "rpd_timezone": cfg.api_rpd_timezone,
        "models": per_model,
        "peak_pressure_pct": round(peak_pct, 1),
        "peak_dimension": peak_dimension,
        "rate_limited_today": total_429_today,
        "alert_level": _worst_level(levels),
    }
