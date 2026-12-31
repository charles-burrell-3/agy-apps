"""CSV/JSON usage event and full dashboard configuration export/import helpers."""

from __future__ import annotations

import csv
import io
import json
from typing import Any

from gemini_usage_dashboard.models import (
    ApiModelConfig,
    ApiUsageEvent,
    SubscriptionQuota,
    db,
    utc_now,
)
from gemini_usage_dashboard.seed import get_app_settings
from gemini_usage_dashboard.services.pricing import EventValidationError, ingest_usage_event

CSV_EVENT_COLUMNS = (
    "timestamp_utc",
    "source",
    "project_tag",
    "model",
    "endpoint",
    "prompt_tokens",
    "output_tokens",
    "thinking_tokens",
    "cached_tokens",
    "total_tokens",
    "estimated_cost_usd",
    "pricing_unknown",
    "latency_ms",
    "http_status",
    "is_rate_limited",
    "stream_aborted",
    "error_reason",
    "idempotency_key",
)


def export_events_csv(events: list[ApiUsageEvent]) -> str:
    """Serialize `ApiUsageEvent` rows to CSV text."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=CSV_EVENT_COLUMNS)
    writer.writeheader()
    for event in events:
        row = event.to_dict()
        writer.writerow({col: row.get(col, "") for col in CSV_EVENT_COLUMNS})
    return buf.getvalue()


def export_events_json(events: list[ApiUsageEvent]) -> str:
    """Serialize `ApiUsageEvent` rows to formatted JSON text."""
    payload = {"events": [event.to_dict() for event in events]}
    return json.dumps(payload, indent=2)


def _parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes"}


def import_events_payload(raw_text: str, *, fmt: str = "json") -> dict[str, Any]:
    """Import API usage events from JSON or CSV text with idempotency deduplication."""
    records: list[dict[str, Any]] = []
    if fmt == "csv":
        reader = csv.DictReader(io.StringIO(raw_text))
        for row in reader:
            cleaned: dict[str, Any] = {
                "timestamp_utc": row.get("timestamp_utc") or None,
                "source": row.get("source") or "import",
                "project_tag": row.get("project_tag") or "default",
                "model": row.get("model") or "",
                "endpoint": row.get("endpoint") or "generateContent",
                "prompt_tokens": int(row["prompt_tokens"]) if row.get("prompt_tokens") else 0,
                "output_tokens": int(row["output_tokens"]) if row.get("output_tokens") else 0,
                "thinking_tokens": int(row["thinking_tokens"]) if row.get("thinking_tokens") else 0,
                "cached_tokens": int(row["cached_tokens"]) if row.get("cached_tokens") else 0,
                "http_status": int(row["http_status"]) if row.get("http_status") else 200,
                "is_rate_limited": _parse_bool(row.get("is_rate_limited", False)),
                "stream_aborted": _parse_bool(row.get("stream_aborted", False)),
                "error_reason": row.get("error_reason") or None,
                "idempotency_key": row.get("idempotency_key") or None,
            }
            if row.get("total_tokens"):
                cleaned["total_tokens"] = int(row["total_tokens"])
            if row.get("latency_ms"):
                cleaned["latency_ms"] = int(row["latency_ms"])
            records.append(cleaned)
    else:
        parsed = json.loads(raw_text)
        if isinstance(parsed, dict) and isinstance(parsed.get("events"), list):
            records = parsed["events"]
        elif isinstance(parsed, list):
            records = parsed
        else:
            raise ValueError("JSON import must be a list of events or an object with 'events'.")

    inserted = 0
    deduplicated = 0
    errors: list[dict[str, Any]] = []
    for idx, rec in enumerate(records):
        rec_copy = dict(rec) if isinstance(rec, dict) else rec
        if isinstance(rec_copy, dict) and not rec_copy.get("source"):
            rec_copy["source"] = "import"
        try:
            _, was_dup = ingest_usage_event(rec_copy, commit=False)
            if was_dup:
                deduplicated += 1
            else:
                inserted += 1
        except EventValidationError as exc:
            errors.append({"index": idx, "errors": exc.errors})

    db.session.commit()
    return {
        "inserted": inserted,
        "deduplicated": deduplicated,
        "failed": len(errors),
        "errors": errors,
    }


def export_full_config() -> dict[str, Any]:
    """Export app settings, API models, and subscription quota definitions as JSON-ready dict."""
    settings = get_app_settings()
    models = db.session.query(ApiModelConfig).order_by(ApiModelConfig.model_id.asc()).all()
    quotas = (
        db.session.query(SubscriptionQuota)
        .order_by(SubscriptionQuota.sort_order.asc(), SubscriptionQuota.id.asc())
        .all()
    )
    return {
        "settings": settings.to_dict(),
        "models": [m.to_dict() for m in models],
        "quotas": [q.to_dict() for q in quotas],
    }


def import_full_config(payload: dict[str, Any]) -> dict[str, int]:
    """Restore settings, API models, and subscription quotas from an exported JSON payload."""
    if not isinstance(payload, dict):
        raise ValueError("Configuration payload must be a JSON object.")

    settings_data = payload.get("settings")
    if isinstance(settings_data, dict):
        settings = get_app_settings()
        allowed_fields = {
            "active_api_tier",
            "spend_cap_10m_usd",
            "monthly_api_budget_usd",
            "billing_cycle_reset_day",
            "subscription_plan_name",
            "subscription_monthly_fee_usd",
            "warning_threshold_pct",
            "critical_threshold_pct",
            "api_rpd_timezone",
            "display_timezone",
            "webhook_url",
            "theme",
        }
        for key, value in settings_data.items():
            if key in allowed_fields:
                setattr(settings, key, value)

    models_upserted = 0
    for item in payload.get("models", []):
        if not isinstance(item, dict) or not item.get("model_id"):
            continue
        model_id = str(item["model_id"]).strip()
        existing = (
            db.session.query(ApiModelConfig).filter(ApiModelConfig.model_id == model_id).first()
        )
        if existing is None:
            existing = ApiModelConfig(
                model_id=model_id, display_name=item.get("display_name") or model_id
            )
            db.session.add(existing)
        for field in (
            "display_name",
            "tier",
            "rpm_limit",
            "tpm_limit",
            "rpd_limit",
            "input_price_per_1m",
            "output_price_per_1m",
            "thinking_price_per_1m",
            "cached_price_per_1m",
            "long_context_threshold_tokens",
            "long_context_input_price_per_1m",
            "long_context_output_price_per_1m",
            "enabled",
            "is_user_customized",
        ):
            if field in item:
                setattr(existing, field, item[field])
        models_upserted += 1

    quotas_upserted = 0
    for item in payload.get("quotas", []):
        if not isinstance(item, dict) or not item.get("name"):
            continue
        name = str(item["name"]).strip()
        existing_q = (
            db.session.query(SubscriptionQuota).filter(SubscriptionQuota.name == name).first()
        )
        if existing_q is None:
            existing_q = SubscriptionQuota(name=name, current_window_start_utc=utc_now())
            db.session.add(existing_q)
        for field in (
            "unit",
            "limit_value",
            "window_type",
            "window_value",
            "reset_timezone",
            "reset_hour",
            "enabled",
            "sort_order",
        ):
            if field in item:
                setattr(existing_q, field, item[field])
        if "quick_increments" in item:
            existing_q.quick_increments_json = json.dumps(item["quick_increments"])
        quotas_upserted += 1

    db.session.commit()
    return {"models_upserted": models_upserted, "quotas_upserted": quotas_upserted}
