"""Threshold evaluation and global alert banner computation."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import func

from gemini_usage_dashboard.models import ApiUsageEvent, AppSettings, db, ensure_naive_utc, utc_now
from gemini_usage_dashboard.seed import get_app_settings
from gemini_usage_dashboard.services.quotas import get_all_quota_statuses
from gemini_usage_dashboard.services.rate_limits import (
    evaluate_alert_level,
    get_all_rate_limit_meters,
    get_billing_cycle_start_utc,
)


def evaluate_global_banners(
    *,
    now_utc: datetime | None = None,
    settings: AppSettings | None = None,
) -> list[dict[str, Any]]:
    """Collect active warning/critical banners shown beneath the global navbar."""
    current = ensure_naive_utc(now_utc) if now_utc is not None else utc_now()
    cfg = settings or get_app_settings()
    banners: list[dict[str, Any]] = []

    # 1. API Monthly Budget threshold
    cycle_start = get_billing_cycle_start_utc(
        current, cfg.billing_cycle_reset_day, cfg.display_timezone
    )
    mtd_spend = float(
        db.session.query(func.coalesce(func.sum(ApiUsageEvent.estimated_cost_usd), 0.0))
        .filter(
            ApiUsageEvent.timestamp_utc >= cycle_start,
            ApiUsageEvent.is_rate_limited.is_(False),
        )
        .scalar()
        or 0.0
    )
    budget_pct, budget_level = evaluate_alert_level(
        mtd_spend,
        cfg.monthly_api_budget_usd,
        warning_pct=cfg.warning_threshold_pct,
        critical_pct=cfg.critical_threshold_pct,
    )
    if budget_level in {"warning", "critical"}:
        banners.append(
            {
                "level": budget_level,
                "category": "api_budget",
                "message": (
                    f"API spend MTD (${mtd_spend:.2f}) is at {budget_pct:.1f}% of your "
                    f"${cfg.monthly_api_budget_usd:.2f} monthly budget."
                ),
            }
        )

    # 2. Rate-limit pressure & recent 429 incidents
    rate_meters = get_all_rate_limit_meters(now_utc=current, settings=cfg)
    if rate_meters["rate_limited_today"] > 0:
        count = rate_meters["rate_limited_today"]
        banners.append(
            {
                "level": "critical" if count >= 3 else "warning",
                "category": "rate_limit_429",
                "message": (
                    f"{count} HTTP 429 RESOURCE_EXHAUSTED rate-limit incident(s) "
                    "recorded since Pacific midnight."
                ),
            }
        )
    elif rate_meters["alert_level"] in {"warning", "critical"}:
        banners.append(
            {
                "level": rate_meters["alert_level"],
                "category": "rate_limit_pressure",
                "message": (
                    f"API rate-limit pressure at {rate_meters['peak_pressure_pct']:.1f}% "
                    f"({rate_meters['peak_dimension']})."
                ),
            }
        )

    # 3. Unknown pricing models
    unknown_models = [
        row[0]
        for row in db.session.query(ApiUsageEvent.model)
        .filter(ApiUsageEvent.pricing_unknown.is_(True))
        .distinct()
        .all()
    ]
    if unknown_models:
        preview = ", ".join(sorted(unknown_models)[:3])
        extra = f" (+{len(unknown_models) - 3} more)" if len(unknown_models) > 3 else ""
        banners.append(
            {
                "level": "warning",
                "category": "pricing_unknown",
                "message": (
                    f"Unconfigured model pricing detected for: {preview}{extra}. "
                    "Add rates in Settings → API Models & Pricing."
                ),
            }
        )

    # 4. Web App subscription quotas at warning/critical
    for quota in get_all_quota_statuses(now_utc=current, settings=cfg):
        if quota["alert_level"] in {"warning", "critical"}:
            banners.append(
                {
                    "level": quota["alert_level"],
                    "category": f"quota:{quota['id']}",
                    "message": (
                        f"Web App '{quota['name']}' is at {quota['pct']:.0f}% "
                        f"({quota['used_value']:g} / {quota['limit_value']:g})."
                    ),
                }
            )

    return banners
