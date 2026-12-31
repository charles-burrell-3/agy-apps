"""Integration tests for Flask pages, ingestion APIs, subscriptions APIs, settings, and exports."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

from gemini_usage_dashboard import __version__, __version_name__
from gemini_usage_dashboard.models import ApiModelConfig, SubscriptionQuota, db


def test_all_four_screens_health_and_company_branding(client) -> None:
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.get_json() == {"status": "ok", "db": "ok", "proxy_enabled": False}

    logo = client.get("/brand/logo.png")
    assert logo.status_code == 200
    assert logo.mimetype == "image/png"

    for path in (
        "/",
        "/api-usage",
        "/subscriptions",
        "/settings",
        "/settings?tab=budgets",
        "/settings?tab=subscriptions",
        "/settings?tab=data",
    ):
        resp = client.get(path)
        assert resp.status_code == 200, f"Failed GET {path}"
        html = resp.get_data(as_text=True)
        assert "CompanyB" in html
        assert "data-bs-theme" in html
        assert "aboutModal" in html
        assert "helpModal" in html
        assert __version_name__ in html


def test_ingestion_single_and_batch_and_summary_api(client) -> None:
    # Missing JSON -> 400
    bad_json = client.post("/api/v1/usage/events", data="not json")
    assert bad_json.status_code == 400

    # Validation error -> 422
    bad_fields = client.post("/api/v1/usage/events", json={"model": "", "prompt_tokens": -1})
    assert bad_fields.status_code == 422
    assert "fields" in bad_fields.get_json()

    # Valid single event -> 201 Created with rate_limit_snapshot
    ev_resp = client.post(
        "/api/v1/usage/events",
        json={
            "model": "models/gemini-2.5-pro",
            "endpoint": "generateContent",
            "prompt_tokens": 12450,
            "output_tokens": 1820,
            "thinking_tokens": 640,
            "cached_tokens": 8000,
            "project_tag": "my-app",
            "idempotency_key": "req-001",
        },
    )
    assert ev_resp.status_code == 201
    data = ev_resp.get_json()
    assert data["deduplicated"] is False
    assert data["model"] == "gemini-2.5-pro"
    assert data["pricing_unknown"] is False
    assert data["estimated_cost_usd"] > 0
    assert data["rate_limit_snapshot"]["rpm"]["used"] == 1
    assert data["rate_limit_snapshot"]["tpm"]["used"] == 12450

    # Deduplication -> 200 OK
    dup_resp = client.post(
        "/api/v1/usage/events",
        json={"model": "gemini-2.5-pro", "prompt_tokens": 1, "idempotency_key": "req-001"},
    )
    assert dup_resp.status_code == 200
    assert dup_resp.get_json()["deduplicated"] is True

    # Batch ingestion: invalid batch rolls back atomically
    bad_batch = client.post(
        "/api/v1/usage/events/batch",
        json={
            "events": [
                {"model": "gemini-2.5-flash", "prompt_tokens": 100, "idempotency_key": "b-1"},
                {"model": "", "prompt_tokens": -10},
            ]
        },
    )
    assert bad_batch.status_code == 422

    # Valid batch ingestion
    good_batch = client.post(
        "/api/v1/usage/events/batch",
        json={
            "events": [
                {"model": "gemini-2.5-flash", "prompt_tokens": 5000, "output_tokens": 500},
                {"model": "gemini-unknown-x", "prompt_tokens": 1000, "output_tokens": 200},
                {"model": "gemini-2.5-pro", "http_status": 429, "error_reason": "RATE_LIMIT"},
            ]
        },
    )
    assert good_batch.status_code == 201
    assert good_batch.get_json()["inserted"] == 3

    # Summary JSON & global banners reflect unknown pricing + 429 incident
    summary = client.get("/api/v1/usage/summary?range=30d&project=all").get_json()
    assert summary["kpis"]["total_requests"] == 3
    assert summary["kpis"]["total_429"] == 1

    overview_html = client.get("/?range=24h&project=my-app").get_data(as_text=True)
    assert "gemini-unknown-x" in overview_html
    assert "429" in overview_html


def test_manual_event_csv_and_json_export_import_roundtrip(client) -> None:
    resp = client.post(
        "/api-usage/manual",
        data={
            "model": "gemini-2.5-flash",
            "project_tag": "manual-proj",
            "prompt_tokens": "2000",
            "output_tokens": "300",
            "http_status": "200",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert "Logged gemini-2.5-flash" in resp.get_data(as_text=True)

    csv_resp = client.get("/api-usage/export.csv")
    assert csv_resp.status_code == 200
    assert "gemini-2.5-flash" in csv_resp.get_data(as_text=True)

    json_resp = client.get("/api-usage/export.json")
    assert json_resp.status_code == 200
    exported_json = json_resp.get_data(as_text=True)
    assert "manual-proj" in exported_json

    assert client.get("/api-usage/export.xml").status_code == 400

    # Import JSON with idempotency key twice -> second deduplicates
    import_payload = json.dumps(
        {
            "events": [
                {
                    "model": "gemini-2.5-pro",
                    "prompt_tokens": 1000,
                    "output_tokens": 200,
                    "idempotency_key": "imp-1",
                }
            ]
        }
    )
    r1 = client.post(
        "/api-usage/import",
        data={"format": "json", "payload_text": import_payload},
        follow_redirects=True,
    )
    assert "Imported 1 event(s)" in r1.get_data(as_text=True)
    r2 = client.post(
        "/api-usage/import",
        data={"format": "json", "payload_text": import_payload},
        follow_redirects=True,
    )
    assert "1 deduplicated" in r2.get_data(as_text=True)

    # Import CSV text
    csv_text = "model,prompt_tokens,output_tokens,idempotency_key\ngemini-2.5-flash,500,50,csv-1\n"
    r3 = client.post(
        "/api-usage/import",
        data={"format": "csv", "payload_text": csv_text},
        follow_redirects=True,
    )
    assert "Imported 1 event(s)" in r3.get_data(as_text=True)


def test_subscriptions_apis_and_custom_tracker(app, client) -> None:
    quota = (
        db.session.query(SubscriptionQuota)
        .filter(SubscriptionQuota.name == "5-Hour Compute Allowance")
        .one()
    )

    adj = client.post(
        f"/api/v1/subscriptions/quotas/{quota.id}/adjust",
        json={"delta": 10, "note": "Deep Research"},
    )
    assert adj.status_code == 200
    assert adj.get_json()["used_value"] == 10.0

    ov = client.post(
        f"/api/v1/subscriptions/quotas/{quota.id}/override",
        json={"used_value": 80},
    )
    assert ov.status_code == 200
    assert ov.get_json()["alert_level"] == "warning"

    cap = client.post(
        f"/api/v1/subscriptions/quotas/{quota.id}/override",
        json={"mark_capped": True},
    )
    assert cap.status_code == 200
    assert cap.get_json()["used_value"] == 100.0
    assert cap.get_json()["alert_level"] == "critical"

    assert (
        client.post("/api/v1/subscriptions/quotas/9999/adjust", json={"delta": 1}).status_code
        == 404
    )
    assert (
        client.post(f"/api/v1/subscriptions/quotas/{quota.id}/adjust", json={}).status_code == 400
    )

    # Create a custom tracker via form
    created = client.post(
        "/subscriptions/quotas/new",
        data={
            "name": "Custom Counter",
            "unit": "count",
            "limit_value": "15",
            "window_type": "daily",
            "window_value": "1",
            "reset_timezone": "UTC",
        },
        follow_redirects=True,
    )
    assert created.status_code == 200
    assert "Custom Counter" in created.get_data(as_text=True)


def test_settings_crud_presets_and_config_export_import(app, client) -> None:
    # Upsert a new model
    r_model = client.post(
        "/settings/models",
        data={
            "model_id": "models/gemini-custom-test",
            "display_name": "Gemini Custom",
            "tier": "custom",
            "rpm_limit": "50",
            "tpm_limit": "100000",
            "input_price_per_1m": "1.0",
            "output_price_per_1m": "4.0",
            "cached_price_per_1m": "0.25",
            "enabled": "on",
        },
        follow_redirects=True,
    )
    assert "Saved model configuration" in r_model.get_data(as_text=True)

    custom = (
        db.session.query(ApiModelConfig)
        .filter(ApiModelConfig.model_id == "gemini-custom-test")
        .one()
    )
    r_del = client.post(f"/settings/models/{custom.id}/delete", follow_redirects=True)
    assert "Deleted model" in r_del.get_data(as_text=True)

    # Update general budgets & tier settings
    r_gen = client.post(
        "/settings/general",
        data={
            "active_api_tier": "tier_2",
            "spend_cap_10m_usd": "200",
            "monthly_api_budget_usd": "50",
            "billing_cycle_reset_day": "5",
            "warning_threshold_pct": "75",
            "critical_threshold_pct": "95",
            "api_rpd_timezone": "America/Los_Angeles",
            "display_timezone": "America/Los_Angeles",
            "theme": "dark",
        },
        follow_redirects=True,
    )
    assert "Updated budgets" in r_gen.get_data(as_text=True)

    # Update Web App plan
    r_plan = client.post(
        "/settings/plan",
        data={
            "subscription_plan_name": "Google AI Ultra",
            "subscription_monthly_fee_usd": "99.99",
        },
        follow_redirects=True,
    )
    assert "Google AI Ultra" in r_plan.get_data(as_text=True)

    # Export full config, restore presets, and re-import config
    cfg_resp = client.get("/settings/config/export")
    assert cfg_resp.status_code == 200
    cfg_text = cfg_resp.get_data(as_text=True)
    assert "Google AI Ultra" in cfg_text

    r_presets = client.post("/settings/presets/restore", follow_redirects=True)
    assert r_presets.status_code == 200

    r_imp = client.post(
        "/settings/config/import",
        data={"config_json": cfg_text},
        follow_redirects=True,
    )
    assert "Restored configuration" in r_imp.get_data(as_text=True)


def test_package_version_and_changelog_exist() -> None:
    package_root = Path(__file__).resolve().parents[1]
    pyproject = tomllib.loads((package_root / "pyproject.toml").read_text(encoding="utf-8"))
    assert __version__ == pyproject["project"]["version"]
    assert __version_name__ == "The Patriarch"
    assert (package_root / "CHANGELOG.md").is_file()
    version_names_path = package_root / "version-names.txt"
    assert version_names_path.is_file()
    remaining_names = version_names_path.read_text(encoding="utf-8").splitlines()
    assert "The Patriarch" not in remaining_names
    assert len(remaining_names) > 0
    assert (package_root.parents[1] / "CHANGELOG.md").is_file()
