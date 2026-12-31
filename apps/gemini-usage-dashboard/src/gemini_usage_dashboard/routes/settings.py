"""Settings views and CRUD endpoints for models, budgets/tiers, Web App trackers, and presets."""

from __future__ import annotations

import json

from flask import Blueprint, Response, flash, redirect, render_template, request, url_for

from gemini_usage_dashboard.models import (
    ApiModelConfig,
    ApiUsageEvent,
    SubscriptionQuota,
    db,
)
from gemini_usage_dashboard.seed import (
    add_missing_starter_presets,
    get_app_settings,
    load_seed_data,
)
from gemini_usage_dashboard.services.exports import export_full_config, import_full_config
from gemini_usage_dashboard.services.pricing import normalize_model_id

settings_bp = Blueprint("settings", __name__)


def _opt_int(raw: str | None) -> int | None:
    text = (raw or "").strip()
    return int(text) if text else None


def _opt_float(raw: str | None) -> float | None:
    text = (raw or "").strip()
    return float(text) if text else None


@settings_bp.route("/settings")
def index() -> str:
    """Four-tab Settings screen (Models, Budgets/Tiers/Alerts, Web App Plan/Trackers, Data)."""
    active_tab = request.args.get("tab", "models")
    seed_data = load_seed_data()
    settings = get_app_settings()
    models = db.session.query(ApiModelConfig).order_by(ApiModelConfig.model_id.asc()).all()
    quotas = (
        db.session.query(SubscriptionQuota)
        .order_by(SubscriptionQuota.sort_order.asc(), SubscriptionQuota.id.asc())
        .all()
    )
    unknown_models = sorted(
        {
            row[0]
            for row in db.session.query(ApiUsageEvent.model)
            .filter(ApiUsageEvent.pricing_unknown.is_(True))
            .distinct()
            .all()
        }
        - {m.model_id for m in models}
    )

    api_tier_options = [(t["id"], t["label"]) for t in seed_data["api_tiers"]]
    subscription_plan_options = [
        (p["name"], f"{p['name']} (${p['monthly_fee_usd']:.2f}/mo, {p['multiplier']})")
        for p in seed_data["subscription_plans"]
    ]

    return render_template(
        "settings/index.html",
        active_tab=active_tab,
        settings=settings,
        models=models,
        unknown_models=unknown_models,
        quotas=quotas,
        api_tier_options=api_tier_options,
        subscription_plan_options=subscription_plan_options,
        active_nav="settings",
    )


@settings_bp.route("/settings/models", methods=["POST"])
def upsert_model() -> Response:
    """Create or update an `ApiModelConfig` entry and clear unknown-pricing flags."""
    raw_id = request.form.get("model_id", "")
    model_id = normalize_model_id(raw_id)
    if not model_id:
        flash("Model ID is required.", "danger")
        return redirect(url_for("settings.index", tab="models"))

    try:
        display_name = request.form.get("display_name", "").strip() or model_id
        tier = request.form.get("tier", "tier_1").strip() or "tier_1"
        rpm_limit = _opt_int(request.form.get("rpm_limit"))
        tpm_limit = _opt_int(request.form.get("tpm_limit"))
        rpd_limit = _opt_int(request.form.get("rpd_limit"))
        input_price = float(request.form.get("input_price_per_1m", "0") or 0)
        output_price = float(request.form.get("output_price_per_1m", "0") or 0)
        thinking_price = _opt_float(request.form.get("thinking_price_per_1m"))
        cached_price = float(request.form.get("cached_price_per_1m", "0") or 0)
        lc_threshold = _opt_int(request.form.get("long_context_threshold_tokens"))
        lc_input = _opt_float(request.form.get("long_context_input_price_per_1m"))
        lc_output = _opt_float(request.form.get("long_context_output_price_per_1m"))
        enabled = request.form.get("enabled") == "on"
    except ValueError:
        flash("Numeric pricing and rate-limit fields must contain valid numbers.", "danger")
        return redirect(url_for("settings.index", tab="models"))

    existing = db.session.query(ApiModelConfig).filter(ApiModelConfig.model_id == model_id).first()
    if existing is None:
        existing = ApiModelConfig(model_id=model_id, display_name=display_name)
        db.session.add(existing)

    existing.display_name = display_name
    existing.tier = tier
    existing.rpm_limit = rpm_limit
    existing.tpm_limit = tpm_limit
    existing.rpd_limit = rpd_limit
    existing.input_price_per_1m = input_price
    existing.output_price_per_1m = output_price
    existing.thinking_price_per_1m = thinking_price
    existing.cached_price_per_1m = cached_price
    existing.long_context_threshold_tokens = lc_threshold
    existing.long_context_input_price_per_1m = lc_input
    existing.long_context_output_price_per_1m = lc_output
    existing.enabled = enabled
    existing.is_user_customized = True
    db.session.commit()

    flash(f"Saved model configuration for '{model_id}'.", "success")
    return redirect(url_for("settings.index", tab="models"))


@settings_bp.route("/settings/models/<int:model_id>/delete", methods=["POST"])
def delete_model(model_id: int) -> Response:
    """Delete an `ApiModelConfig` row."""
    model = db.session.get(ApiModelConfig, model_id)
    if model is not None:
        name = model.model_id
        db.session.delete(model)
        db.session.commit()
        flash(f"Deleted model '{name}'.", "info")
    return redirect(url_for("settings.index", tab="models"))


@settings_bp.route("/settings/general", methods=["POST"])
def update_general_settings() -> Response:
    """Update budgets, active API tier, 10-min spend cap, thresholds, timezones, and theme."""
    settings = get_app_settings()
    try:
        settings.active_api_tier = request.form.get("active_api_tier", settings.active_api_tier)
        settings.spend_cap_10m_usd = _opt_float(request.form.get("spend_cap_10m_usd"))
        settings.monthly_api_budget_usd = float(
            request.form.get("monthly_api_budget_usd", settings.monthly_api_budget_usd)
        )
        reset_day = int(
            request.form.get("billing_cycle_reset_day", settings.billing_cycle_reset_day)
        )
        settings.billing_cycle_reset_day = max(1, min(28, reset_day))
        settings.warning_threshold_pct = float(
            request.form.get("warning_threshold_pct", settings.warning_threshold_pct)
        )
        settings.critical_threshold_pct = float(
            request.form.get("critical_threshold_pct", settings.critical_threshold_pct)
        )
        settings.api_rpd_timezone = (
            request.form.get("api_rpd_timezone", "America/Los_Angeles").strip()
            or "America/Los_Angeles"
        )
        settings.display_timezone = (
            request.form.get("display_timezone", "America/Los_Angeles").strip()
            or "America/Los_Angeles"
        )
        webhook = request.form.get("webhook_url", "").strip()
        settings.webhook_url = webhook or None
        theme = request.form.get("theme", "auto").strip()
        if theme in {"auto", "light", "dark"}:
            settings.theme = theme
    except ValueError:
        flash("Please provide valid numeric values for budgets and thresholds.", "danger")
        return redirect(url_for("settings.index", tab="budgets"))

    db.session.commit()
    flash("Updated budgets, tier, and alert settings.", "success")
    return redirect(url_for("settings.index", tab="budgets"))


@settings_bp.route("/settings/plan", methods=["POST"])
def update_subscription_plan() -> Response:
    """Update the active Gemini Web App subscription plan name and monthly fee."""
    settings = get_app_settings()
    plan_name = request.form.get("subscription_plan_name", "").strip()
    try:
        fee = float(request.form.get("subscription_monthly_fee_usd", "0") or 0)
    except ValueError:
        flash("Monthly subscription fee must be a valid number.", "danger")
        return redirect(url_for("settings.index", tab="subscriptions"))

    if plan_name:
        settings.subscription_plan_name = plan_name
    settings.subscription_monthly_fee_usd = max(0.0, fee)
    db.session.commit()
    flash(f"Updated Web App plan to '{settings.subscription_plan_name}'.", "success")
    return redirect(url_for("settings.index", tab="subscriptions"))


@settings_bp.route("/settings/quotas/<int:quota_id>", methods=["POST"])
def update_quota_settings(quota_id: int) -> Response:
    """Edit or toggle an existing Web App subscription tracker."""
    quota = db.session.get(SubscriptionQuota, quota_id)
    if quota is None:
        flash("Quota tracker not found.", "warning")
        return redirect(url_for("settings.index", tab="subscriptions"))

    try:
        quota.limit_value = float(request.form.get("limit_value", quota.limit_value))
        quota.window_value = int(request.form.get("window_value", quota.window_value))
    except ValueError:
        flash("Limit and window values must be numeric.", "danger")
        return redirect(url_for("settings.index", tab="subscriptions"))

    quota.enabled = request.form.get("enabled") == "on"
    db.session.commit()
    flash(f"Updated tracker '{quota.name}'.", "success")
    return redirect(url_for("settings.index", tab="subscriptions"))


@settings_bp.route("/settings/quotas/<int:quota_id>/delete", methods=["POST"])
def delete_quota(quota_id: int) -> Response:
    """Delete a Web App subscription tracker."""
    quota = db.session.get(SubscriptionQuota, quota_id)
    if quota is not None:
        name = quota.name
        db.session.delete(quota)
        db.session.commit()
        flash(f"Deleted tracker '{name}'.", "info")
    return redirect(url_for("settings.index", tab="subscriptions"))


@settings_bp.route("/settings/presets/restore", methods=["POST"])
def restore_starter_presets() -> Response:
    """Non-destructively add any missing starter models or trackers."""
    result = add_missing_starter_presets()
    flash(
        f"Added {result['models_added']} missing model(s) and "
        f"{result['quotas_added']} missing tracker(s).",
        "success",
    )
    return redirect(url_for("settings.index", tab="data"))


@settings_bp.route("/settings/config/export", methods=["GET"])
def export_config() -> Response:
    """Download full JSON configuration backup."""
    return Response(
        json.dumps(export_full_config(), indent=2),
        mimetype="application/json",
        headers={"Content-Disposition": "attachment; filename=gemini_dashboard_config.json"},
    )


@settings_bp.route("/settings/config/import", methods=["POST"])
def import_config() -> Response:
    """Restore settings, models, and trackers from an uploaded/pasted JSON config."""
    raw_text = ""
    uploaded = request.files.get("config_file")
    if uploaded and uploaded.filename:
        raw_text = uploaded.read().decode("utf-8", errors="replace")
    else:
        raw_text = request.form.get("config_json", "").strip()

    if not raw_text:
        flash("Provide a JSON file or paste configuration JSON to import.", "warning")
        return redirect(url_for("settings.index", tab="data"))

    try:
        payload = json.loads(raw_text)
        result = import_full_config(payload)
    except (ValueError, json.JSONDecodeError) as exc:
        flash(f"Configuration import failed: {exc}", "danger")
        return redirect(url_for("settings.index", tab="data"))

    flash(
        f"Restored configuration ({result['models_upserted']} model(s), "
        f"{result['quotas_upserted']} tracker(s)).",
        "success",
    )
    return redirect(url_for("settings.index", tab="data"))
