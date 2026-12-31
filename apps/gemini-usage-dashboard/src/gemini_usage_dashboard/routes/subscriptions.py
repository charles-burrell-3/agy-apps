"""Gemini Web App subscription tracker views and no-reload quick-log/override APIs."""

from __future__ import annotations

import json

from flask import Blueprint, Response, flash, jsonify, redirect, render_template, request, url_for

from gemini_usage_dashboard.models import (
    SubscriptionQuota,
    SubscriptionWindowHistory,
    db,
    utc_now,
)
from gemini_usage_dashboard.services.quotas import (
    adjust_quota,
    get_all_quota_statuses,
    override_quota,
)

subscriptions_bp = Blueprint("subscriptions", __name__)


@subscriptions_bp.route("/subscriptions")
def index() -> str:
    """Web App subscription compute allowance, optional counters, and rollover history."""
    all_statuses = get_all_quota_statuses(include_disabled=False)
    primary_quotas = [q for q in all_statuses if q["unit"] == "percent"]
    discrete_quotas = [q for q in all_statuses if q["unit"] != "percent"]

    history_rows = (
        db.session.query(SubscriptionWindowHistory, SubscriptionQuota.name, SubscriptionQuota.unit)
        .join(SubscriptionQuota, SubscriptionQuota.id == SubscriptionWindowHistory.quota_id)
        .order_by(SubscriptionWindowHistory.window_end_utc.desc())
        .limit(30)
        .all()
    )
    return render_template(
        "subscriptions/index.html",
        primary_quotas=primary_quotas,
        discrete_quotas=discrete_quotas,
        history_rows=history_rows,
        active_nav="subscriptions",
    )


@subscriptions_bp.route("/api/v1/subscriptions/quotas/<int:quota_id>/adjust", methods=["POST"])
def adjust_quota_api(quota_id: int) -> tuple[Response, int]:
    """Increment or decrement a Web App quota tracker without page reload."""
    quota = db.session.get(SubscriptionQuota, quota_id)
    if quota is None:
        return jsonify({"error": "Quota tracker not found."}), 404

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or "delta" not in payload:
        return jsonify({"error": "JSON body with numeric 'delta' is required."}), 400

    try:
        delta = float(payload["delta"])
    except (TypeError, ValueError):
        return jsonify({"error": "'delta' must be numeric."}), 422

    note = str(payload.get("note", "") or "")
    status = adjust_quota(quota, delta, note=note)
    return jsonify(status), 200


@subscriptions_bp.route("/api/v1/subscriptions/quotas/<int:quota_id>/override", methods=["POST"])
def override_quota_api(quota_id: int) -> tuple[Response, int]:
    """Directly reconcile a Web App quota (`Sync %`) or mark it capped (`100%`)."""
    quota = db.session.get(SubscriptionQuota, quota_id)
    if quota is None:
        return jsonify({"error": "Quota tracker not found."}), 404

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "JSON body is required."}), 400

    mark_capped = bool(payload.get("mark_capped", False))
    used_value = payload.get("used_value")
    note = str(payload.get("note", "") or "")

    try:
        parsed_val = float(used_value) if used_value is not None else None
        status = override_quota(
            quota,
            used_value=parsed_val,
            mark_capped=mark_capped,
            note=note or None,
        )
    except (TypeError, ValueError) as exc:
        return jsonify({"error": str(exc)}), 422

    return jsonify(status), 200


@subscriptions_bp.route("/subscriptions/quotas/new", methods=["POST"])
def create_quota() -> Response:
    """Create a new custom Web App quota tracker from the modal form."""
    name = request.form.get("name", "").strip()
    unit = request.form.get("unit", "count").strip()
    window_type = request.form.get("window_type", "rolling_hours").strip()
    reset_timezone = request.form.get("reset_timezone", "UTC").strip() or "UTC"
    try:
        limit_value = float(request.form.get("limit_value", "100"))
        window_value = int(request.form.get("window_value", "5"))
    except ValueError:
        flash("Limit and window value must be numeric.", "danger")
        return redirect(url_for("subscriptions.index"))

    if not name or limit_value <= 0 or window_value <= 0:
        flash("Provide a unique name, positive limit, and positive window duration.", "danger")
        return redirect(url_for("subscriptions.index"))

    if db.session.query(SubscriptionQuota).filter(SubscriptionQuota.name == name).first():
        flash(f"A tracker named '{name}' already exists.", "warning")
        return redirect(url_for("subscriptions.index"))

    increments = (
        [{"label": "+1%", "delta": 1}, {"label": "+5%", "delta": 5}, {"label": "-1%", "delta": -1}]
        if unit == "percent"
        else [{"label": "+1", "delta": 1}, {"label": "-1", "delta": -1}]
    )
    sort_order = (db.session.query(SubscriptionQuota).count() or 0) + 1
    quota = SubscriptionQuota(
        name=name,
        unit=unit if unit in {"percent", "count"} else "count",
        limit_value=limit_value,
        window_type=window_type
        if window_type in {"daily", "rolling_hours", "rolling_days", "monthly"}
        else "rolling_hours",
        window_value=window_value,
        reset_timezone=reset_timezone,
        current_window_start_utc=utc_now(),
        quick_increments_json=json.dumps(increments),
        enabled=True,
        sort_order=sort_order,
    )
    db.session.add(quota)
    db.session.commit()
    flash(f"Created tracker '{name}'.", "success")
    return redirect(url_for("subscriptions.index"))
