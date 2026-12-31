"""Gemini API usage view, direct JSON ingestion API, manual entry, and CSV/JSON import/export."""

from __future__ import annotations

import math

from flask import Blueprint, Response, flash, jsonify, redirect, render_template, request, url_for

from gemini_usage_dashboard.models import ApiModelConfig, ApiUsageEvent, db
from gemini_usage_dashboard.services.exports import (
    export_events_csv,
    export_events_json,
    import_events_payload,
)
from gemini_usage_dashboard.services.pricing import EventValidationError, ingest_usage_event
from gemini_usage_dashboard.services.rate_limits import (
    get_all_rate_limit_meters,
    get_model_rate_limit_snapshot,
)

api_usage_bp = Blueprint("api_usage", __name__)

MAX_BATCH_EVENTS = 500
PAGE_SIZE = 25


@api_usage_bp.route("/api-usage")
def index() -> str:
    """Gemini API usage, rate limits, Quick Connect snippets, and paginated Activity Log."""
    model_filter = request.args.get("model", "all").strip()
    project_filter = request.args.get("project", "all").strip()
    source_filter = request.args.get("source", "all").strip()
    only_429 = request.args.get("only_429", "") == "1"
    page = max(1, request.args.get("page", 1, type=int))

    query = db.session.query(ApiUsageEvent)
    if model_filter and model_filter != "all":
        query = query.filter(ApiUsageEvent.model == model_filter)
    if project_filter and project_filter != "all":
        query = query.filter(ApiUsageEvent.project_tag == project_filter)
    if source_filter and source_filter != "all":
        query = query.filter(ApiUsageEvent.source == source_filter)
    if only_429:
        query = query.filter(ApiUsageEvent.is_rate_limited.is_(True))

    total_events = query.count()
    total_pages = max(1, math.ceil(total_events / PAGE_SIZE))
    page = min(page, total_pages)
    events = (
        query.order_by(ApiUsageEvent.timestamp_utc.desc(), ApiUsageEvent.id.desc())
        .offset((page - 1) * PAGE_SIZE)
        .limit(PAGE_SIZE)
        .all()
    )

    rate_meters = get_all_rate_limit_meters(project_tag=project_filter)
    configured_models = (
        db.session.query(ApiModelConfig).order_by(ApiModelConfig.model_id.asc()).all()
    )
    distinct_models = sorted(
        {m.model_id for m in configured_models}
        | {row[0] for row in db.session.query(ApiUsageEvent.model).distinct().all()}
    )
    distinct_projects = [
        row[0]
        for row in db.session.query(ApiUsageEvent.project_tag)
        .distinct()
        .order_by(ApiUsageEvent.project_tag.asc())
        .all()
    ]

    return render_template(
        "api_usage/index.html",
        rate_meters=rate_meters,
        events=events,
        total_events=total_events,
        page=page,
        total_pages=total_pages,
        models=distinct_models,
        configured_models=configured_models,
        projects=distinct_projects,
        filters={
            "model": model_filter,
            "project": project_filter,
            "source": source_filter,
            "only_429": only_429,
        },
        active_nav="api_usage",
    )


@api_usage_bp.route("/api/v1/usage/events", methods=["POST"])
def ingest_single_event() -> tuple[Response, int]:
    """Direct JSON ingestion endpoint for a single Gemini API usage event."""
    payload = request.get_json(silent=True)
    if payload is None:
        return jsonify({"error": "Invalid or missing JSON payload."}), 400

    try:
        event, deduplicated = ingest_usage_event(payload, commit=True)
    except EventValidationError as exc:
        return jsonify({"error": "Validation failed.", "fields": exc.errors}), 422

    snapshot = get_model_rate_limit_snapshot(event.model, project_tag=event.project_tag)
    body = {
        "event_id": event.id,
        "deduplicated": deduplicated,
        "model": event.model,
        "estimated_cost_usd": round(event.estimated_cost_usd, 8),
        "pricing_unknown": event.pricing_unknown,
        "rate_limit_snapshot": {
            "rpm": {"used": snapshot["rpm"]["used"], "limit": snapshot["rpm"]["limit"]},
            "tpm": {"used": snapshot["tpm"]["used"], "limit": snapshot["tpm"]["limit"]},
            "rpd": {"used": snapshot["rpd"]["used"], "limit": snapshot["rpd"]["limit"]},
            "spend_10m_usd": {
                "used": snapshot["spend_10m_usd"]["used"],
                "limit": snapshot["spend_10m_usd"]["limit"],
            },
            "alert_level": snapshot["alert_level"],
        },
    }
    return jsonify(body), (200 if deduplicated else 201)


@api_usage_bp.route("/api/v1/usage/events/batch", methods=["POST"])
def ingest_batch_events() -> tuple[Response, int]:
    """Atomic batch ingestion endpoint accepting up to 500 events."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get("events"), list):
        return jsonify({"error": "Expected JSON object with an 'events' list."}), 400

    events_list = payload["events"]
    if not events_list:
        return jsonify({"error": "'events' list must not be empty."}), 422
    if len(events_list) > MAX_BATCH_EVENTS:
        return (
            jsonify({"error": f"Batch size exceeds maximum of {MAX_BATCH_EVENTS} events."}),
            422,
        )

    results: list[dict[str, object]] = []
    inserted = 0
    deduplicated_count = 0
    try:
        for idx, item in enumerate(events_list):
            try:
                event, was_dup = ingest_usage_event(item, commit=False)
            except EventValidationError as exc:
                db.session.rollback()
                return (
                    jsonify(
                        {
                            "error": f"Validation failed at event index {idx}.",
                            "index": idx,
                            "fields": exc.errors,
                        }
                    ),
                    422,
                )
            if was_dup:
                deduplicated_count += 1
            else:
                inserted += 1
            results.append(
                {
                    "event_id": event.id,
                    "deduplicated": was_dup,
                    "model": event.model,
                    "estimated_cost_usd": round(event.estimated_cost_usd, 8),
                    "pricing_unknown": event.pricing_unknown,
                }
            )
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise

    return (
        jsonify(
            {
                "inserted": inserted,
                "deduplicated": deduplicated_count,
                "events": results,
            }
        ),
        201,
    )


@api_usage_bp.route("/api-usage/manual", methods=["POST"])
def create_manual_event() -> Response:
    """Handle manual API usage event submission from the UI modal."""
    payload = {
        "model": request.form.get("model", ""),
        "endpoint": request.form.get("endpoint", "generateContent"),
        "project_tag": request.form.get("project_tag", "default"),
        "prompt_tokens": request.form.get("prompt_tokens", "0"),
        "output_tokens": request.form.get("output_tokens", "0"),
        "thinking_tokens": request.form.get("thinking_tokens", "0"),
        "cached_tokens": request.form.get("cached_tokens", "0"),
        "http_status": request.form.get("http_status", "200"),
        "latency_ms": request.form.get("latency_ms") or None,
        "source": "manual",
        "error_reason": request.form.get("error_reason") or None,
    }
    try:
        event, _ = ingest_usage_event(payload, commit=True)
    except EventValidationError as exc:
        msg = "; ".join(f"{k}: {v}" for k, v in exc.errors.items())
        flash(f"Could not log manual event: {msg}", "danger")
        return redirect(url_for("api_usage.index"))

    flash(
        f"Logged {event.model} event (#{event.id}, est. ${event.estimated_cost_usd:.5f}).",
        "success",
    )
    return redirect(url_for("api_usage.index"))


@api_usage_bp.route("/api-usage/export.<fmt>", methods=["GET"])
def export_events(fmt: str) -> Response:
    """Export all recorded API usage events as CSV or JSON."""
    events = (
        db.session.query(ApiUsageEvent)
        .order_by(ApiUsageEvent.timestamp_utc.desc(), ApiUsageEvent.id.desc())
        .all()
    )
    if fmt == "csv":
        return Response(
            export_events_csv(events),
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=gemini_usage_events.csv"},
        )
    if fmt == "json":
        return Response(
            export_events_json(events),
            mimetype="application/json",
            headers={"Content-Disposition": "attachment; filename=gemini_usage_events.json"},
        )
    return Response("Unsupported export format.", status=400)


@api_usage_bp.route("/api-usage/import", methods=["POST"])
def import_events() -> Response:
    """Import API usage events from uploaded CSV/JSON file or pasted text."""
    fmt = request.form.get("format", "json").strip().lower()
    raw_text = ""
    uploaded = request.files.get("file")
    if uploaded and uploaded.filename:
        raw_text = uploaded.read().decode("utf-8", errors="replace")
        if uploaded.filename.lower().endswith(".csv"):
            fmt = "csv"
    else:
        raw_text = request.form.get("payload_text", "").strip()

    if not raw_text:
        flash("Provide a CSV/JSON file or paste payload text to import.", "warning")
        return redirect(url_for("api_usage.index"))

    try:
        summary = import_events_payload(raw_text, fmt=fmt)
    except (ValueError, KeyError) as exc:
        flash(f"Import failed: {exc}", "danger")
        return redirect(url_for("api_usage.index"))

    flash(
        f"Imported {summary['inserted']} event(s) "
        f"({summary['deduplicated']} deduplicated, {summary['failed']} failed).",
        "success" if summary["failed"] == 0 else "warning",
    )
    return redirect(url_for("api_usage.index"))
