"""Overview dashboard routes, summary JSON API, health check, and shared brand logo."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any

from flask import Blueprint, Response, current_app, jsonify, render_template, request, send_file
from sqlalchemy import func, text

from cb3_common.assets import get_logo_path
from gemini_usage_dashboard.models import ApiUsageEvent, db, utc_now
from gemini_usage_dashboard.seed import get_app_settings
from gemini_usage_dashboard.services.quotas import get_all_quota_statuses
from gemini_usage_dashboard.services.rate_limits import (
    evaluate_alert_level,
    get_all_rate_limit_meters,
    get_billing_cycle_start_utc,
)

dashboard_bp = Blueprint("dashboard", __name__)

RANGE_DELTAS = {
    "24h": timedelta(hours=24),
    "7d": timedelta(days=7),
    "30d": timedelta(days=30),
}


def build_usage_summary(
    *,
    range_key: str = "30d",
    project_tag: str = "all",
    source: str = "all",
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Compute unified Overview KPIs, Chart.js series, rate limits, and Web App quotas."""
    current = now_utc or utc_now()
    settings = get_app_settings()
    selected_range = range_key if range_key in (*RANGE_DELTAS.keys(), "all") else "30d"

    query = db.session.query(ApiUsageEvent)
    if selected_range in RANGE_DELTAS:
        cutoff = current - RANGE_DELTAS[selected_range]
        query = query.filter(ApiUsageEvent.timestamp_utc >= cutoff)
    if project_tag and project_tag != "all":
        query = query.filter(ApiUsageEvent.project_tag == project_tag)
    if source and source != "all":
        query = query.filter(ApiUsageEvent.source == source)

    events = query.order_by(ApiUsageEvent.timestamp_utc.asc()).all()

    # Billing cycle MTD spend (unfiltered by range so budget tracking stays accurate)
    cycle_start = get_billing_cycle_start_utc(
        current, settings.billing_cycle_reset_day, settings.display_timezone
    )
    mtd_query = db.session.query(
        func.coalesce(func.sum(ApiUsageEvent.estimated_cost_usd), 0.0)
    ).filter(
        ApiUsageEvent.timestamp_utc >= cycle_start,
        ApiUsageEvent.is_rate_limited.is_(False),
    )
    if project_tag and project_tag != "all":
        mtd_query = mtd_query.filter(ApiUsageEvent.project_tag == project_tag)
    api_spend_mtd = round(float(mtd_query.scalar() or 0.0), 4)
    total_gemini_spend_mtd = round(api_spend_mtd + float(settings.subscription_monthly_fee_usd), 2)
    budget_pct, budget_level = evaluate_alert_level(
        api_spend_mtd,
        settings.monthly_api_budget_usd,
        warning_pct=settings.warning_threshold_pct,
        critical_pct=settings.critical_threshold_pct,
    )

    total_prompt = 0
    total_output_thinking = 0
    total_cached = 0
    total_requests = 0
    total_429 = 0
    range_spend = 0.0

    bucket_spend: dict[str, float] = defaultdict(float)
    bucket_tokens: dict[str, int] = defaultdict(int)
    bucket_requests: dict[str, int] = defaultdict(int)
    bucket_429: dict[str, int] = defaultdict(int)
    by_model_spend: dict[str, float] = defaultdict(float)
    by_model_tokens: dict[str, int] = defaultdict(int)
    by_project_spend: dict[str, float] = defaultdict(float)

    use_hourly = selected_range == "24h"
    for ev in events:
        bucket = ev.timestamp_utc.strftime("%m-%d %H:00" if use_hourly else "%Y-%m-%d")
        if ev.is_rate_limited:
            total_429 += 1
            bucket_429[bucket] += 1
            continue
        total_requests += 1
        total_prompt += ev.prompt_tokens
        total_output_thinking += ev.output_tokens + ev.thinking_tokens
        total_cached += ev.cached_tokens
        range_spend += ev.estimated_cost_usd

        bucket_spend[bucket] += ev.estimated_cost_usd
        bucket_tokens[bucket] += ev.total_tokens
        bucket_requests[bucket] += 1
        by_model_spend[ev.model] += ev.estimated_cost_usd
        by_model_tokens[ev.model] += ev.total_tokens
        by_project_spend[ev.project_tag] += ev.estimated_cost_usd

    labels = sorted(set(bucket_spend.keys()) | set(bucket_requests.keys()) | set(bucket_429.keys()))
    rate_meters = get_all_rate_limit_meters(
        now_utc=current, settings=settings, project_tag=project_tag
    )
    quotas = get_all_quota_statuses(now_utc=current, settings=settings)

    primary_5h = next(
        (q for q in quotas if q["window_type"] == "rolling_hours" and q["unit"] == "percent"),
        quotas[0] if quotas else None,
    )
    primary_weekly = next(
        (q for q in quotas if q["window_type"] == "rolling_days" and q["unit"] == "percent"),
        quotas[1] if len(quotas) > 1 else None,
    )

    recent_events = [
        ev.to_dict()
        for ev in db.session.query(ApiUsageEvent)
        .order_by(ApiUsageEvent.timestamp_utc.desc(), ApiUsageEvent.id.desc())
        .limit(5)
        .all()
    ]

    return {
        "filters": {"range": selected_range, "project": project_tag, "source": source},
        "kpis": {
            "api_spend_mtd_usd": api_spend_mtd,
            "monthly_api_budget_usd": settings.monthly_api_budget_usd,
            "budget_pct": budget_pct,
            "budget_level": budget_level,
            "subscription_monthly_fee_usd": settings.subscription_monthly_fee_usd,
            "total_gemini_spend_mtd_usd": total_gemini_spend_mtd,
            "range_spend_usd": round(range_spend, 4),
            "total_requests": total_requests,
            "total_429": total_429,
            "prompt_tokens": total_prompt,
            "output_thinking_tokens": total_output_thinking,
            "cached_tokens": total_cached,
            "total_tokens": total_prompt + total_output_thinking,
            "peak_pressure_pct": rate_meters["peak_pressure_pct"],
            "peak_dimension": rate_meters["peak_dimension"],
            "rate_limited_today": rate_meters["rate_limited_today"],
            "rate_limit_alert_level": rate_meters["alert_level"],
        },
        "charts": {
            "labels": labels,
            "spend_usd": [round(bucket_spend[lbl], 6) for lbl in labels],
            "tokens": [bucket_tokens[lbl] for lbl in labels],
            "requests": [bucket_requests[lbl] for lbl in labels],
            "rate_limited": [bucket_429[lbl] for lbl in labels],
            "by_model": [
                {
                    "model": m,
                    "spend_usd": round(by_model_spend[m], 6),
                    "tokens": by_model_tokens[m],
                }
                for m in sorted(by_model_spend, key=lambda k: by_model_spend[k], reverse=True)
            ],
            "by_project": [
                {"project": p, "spend_usd": round(by_project_spend[p], 6)}
                for p in sorted(by_project_spend, key=lambda k: by_project_spend[k], reverse=True)
            ],
        },
        "rate_limits": rate_meters,
        "quotas": quotas,
        "primary_5h_quota": primary_5h,
        "primary_weekly_quota": primary_weekly,
        "recent_events": recent_events,
    }


@dashboard_bp.route("/")
def index() -> str:
    """Unified Overview screen."""
    range_key = request.args.get("range", "30d")
    project_tag = request.args.get("project", "all")
    source = request.args.get("source", "all")

    summary = build_usage_summary(range_key=range_key, project_tag=project_tag, source=source)
    projects = [
        row[0]
        for row in db.session.query(ApiUsageEvent.project_tag)
        .distinct()
        .order_by(ApiUsageEvent.project_tag.asc())
        .all()
    ]
    return render_template(
        "dashboard/index.html",
        summary=summary,
        projects=projects,
        active_nav="overview",
    )


@dashboard_bp.route("/api/v1/usage/summary", methods=["GET"])
def usage_summary_api() -> Response:
    """JSON summary for KPIs, rate-limit meters, and Chart.js time-series/breakdowns."""
    range_key = request.args.get("range", "30d")
    project_tag = request.args.get("project", "all")
    source = request.args.get("source", "all")
    return jsonify(build_usage_summary(range_key=range_key, project_tag=project_tag, source=source))


@dashboard_bp.route("/api/v1/health", methods=["GET"])
def health_check() -> Response:
    """Liveness and SQLite connectivity check."""
    db.session.execute(text("SELECT 1"))
    return jsonify(
        {
            "status": "ok",
            "db": "ok",
            "proxy_enabled": bool(current_app.config.get("PROXY_ENABLED", False)),
        }
    )


@dashboard_bp.route("/brand/logo.png", methods=["GET"])
def company_logo() -> Response:
    """Serve the shared CompanyB logo PNG from `cb3-common`."""
    logo_path = get_logo_path()
    if logo_path is None or not logo_path.is_file():
        return Response(status=404)
    return send_file(logo_path, mimetype="image/png")
