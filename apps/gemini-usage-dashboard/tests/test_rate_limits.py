"""Unit tests for RPM, TPM (cached 1:1), Pacific-midnight RPD, and 10-min spend cap."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from gemini_usage_dashboard.services.pricing import ingest_usage_event
from gemini_usage_dashboard.services.rate_limits import (
    evaluate_alert_level,
    get_all_rate_limit_meters,
    get_billing_cycle_start_utc,
    get_model_rate_limit_snapshot,
    get_rpd_window_bounds_utc,
)


def test_rpd_window_bounds_pacific_midnight_standard_and_dst() -> None:
    # Winter (PST = UTC-8): 2026-12-30 15:00 UTC is 07:00 PST -> midnight PST is 08:00 UTC
    start_pst, end_pst = get_rpd_window_bounds_utc(
        datetime(2026, 12, 30, 15, 0, 0), "America/Los_Angeles"
    )
    assert start_pst == datetime(2026, 12, 30, 8, 0, 0)
    assert end_pst == datetime(2026, 12, 31, 8, 0, 0)

    # Summer (PDT = UTC-7): 2026-07-15 06:30 UTC -> 23:30 PDT Jul 14 -> midnight is 07:00 UTC
    start_pdt, end_pdt = get_rpd_window_bounds_utc(
        datetime(2026, 7, 15, 6, 30, 0), "America/Los_Angeles"
    )
    assert start_pdt == datetime(2026, 7, 14, 7, 0, 0)
    assert end_pdt == datetime(2026, 7, 15, 7, 0, 0)


def test_billing_cycle_start_handles_before_and_after_reset_day() -> None:
    after = get_billing_cycle_start_utc(datetime(2026, 12, 20, 18, 0), reset_day=15)
    assert after == datetime(2026, 12, 15, 8, 0)

    before = get_billing_cycle_start_utc(datetime(2026, 12, 5, 18, 0), reset_day=15)
    assert before == datetime(2026, 11, 15, 8, 0)


def test_evaluate_alert_level_thresholds() -> None:
    assert evaluate_alert_level(50, None) == (None, "normal")
    assert evaluate_alert_level(50, 100) == (50.0, "normal")
    assert evaluate_alert_level(75, 100) == (75.0, "warning")
    assert evaluate_alert_level(95, 100) == (95.0, "critical")


def test_rate_limit_snapshot_rpm_tpm_rpd_10m_spend_and_429(app) -> None:
    now = datetime(2026, 12, 30, 18, 0, 0)

    # Event within last 60 seconds (cached tokens count 1:1 toward TPM via prompt_tokens)
    ingest_usage_event(
        {
            "model": "gemini-2.5-pro",
            "prompt_tokens": 50_000,
            "cached_tokens": 40_000,
            "output_tokens": 1_000,
            "timestamp_utc": (now - timedelta(seconds=20)).isoformat() + "Z",
        }
    )
    # Event 5 minutes ago (counts in 10-min spend and RPD, NOT in 60s RPM/TPM)
    ingest_usage_event(
        {
            "model": "gemini-2.5-pro",
            "prompt_tokens": 100_000,
            "output_tokens": 2_000,
            "timestamp_utc": (now - timedelta(minutes=5)).isoformat() + "Z",
        }
    )
    # Event 20 minutes ago (counts in RPD, NOT in 10-min spend or 60s RPM/TPM)
    ingest_usage_event(
        {
            "model": "gemini-2.5-pro",
            "prompt_tokens": 10_000,
            "output_tokens": 500,
            "timestamp_utc": (now - timedelta(minutes=20)).isoformat() + "Z",
        }
    )
    # 429 incident within last 60s: tracked as incident, does NOT inflate RPM/TPM/RPD
    ingest_usage_event(
        {
            "model": "gemini-2.5-pro",
            "http_status": 429,
            "error_reason": "RESOURCE_EXHAUSTED",
            "timestamp_utc": (now - timedelta(seconds=10)).isoformat() + "Z",
        }
    )

    snap = get_model_rate_limit_snapshot("gemini-2.5-pro", now_utc=now)
    assert snap["rpm"]["used"] == 1
    assert snap["tpm"]["used"] == 50_000
    assert snap["rpd"]["used"] == 3
    assert snap["rate_limited_today"] == 1
    assert snap["spend_10m_usd"]["used"] == pytest.approx(0.035 + 0.145, abs=1e-4)
    assert snap["alert_level"] == "warning"

    all_meters = get_all_rate_limit_meters(now_utc=now)
    assert all_meters["rate_limited_today"] == 1
    assert len(all_meters["models"]) >= 4
