"""Unit tests for Gemini API token cost math, normalization, and event ingestion."""

from __future__ import annotations

import pytest

from gemini_usage_dashboard.models import ApiModelConfig, ApiUsageEvent, db
from gemini_usage_dashboard.services.pricing import (
    EventValidationError,
    calculate_event_cost,
    ingest_usage_event,
    normalize_model_id,
    validate_and_normalize_event,
)


def test_normalize_model_id_strips_models_prefix() -> None:
    assert normalize_model_id("models/gemini-2.5-pro") == "gemini-2.5-pro"
    assert normalize_model_id("  MODELS/gemini-2.5-flash  ") == "gemini-2.5-flash"
    assert normalize_model_id("gemini-2.5-flash-lite") == "gemini-2.5-flash-lite"


def test_calculate_event_cost_cached_thinking_and_long_context(app) -> None:
    pro = db.session.query(ApiModelConfig).filter(ApiModelConfig.model_id == "gemini-2.5-pro").one()

    # Standard context: 12,450 prompt (8,000 cached, 4,450 non-cached), 1,820 out, 640 thinking
    standard = calculate_event_cost(
        pro,
        prompt_tokens=12_450,
        output_tokens=1_820,
        thinking_tokens=640,
        cached_tokens=8_000,
    )
    expected = (4_450 * 1.25 + 8_000 * 0.3125 + 1_820 * 10.0 + 640 * 10.0) / 1_000_000.0
    assert standard.pricing_unknown is False
    assert standard.used_long_context_rates is False
    assert standard.estimated_cost_usd == pytest.approx(expected, abs=1e-7)

    # Cached tokens exceeding prompt_tokens should clamp to prompt_tokens (never negative)
    clamped = calculate_event_cost(
        pro,
        prompt_tokens=1_000,
        output_tokens=0,
        cached_tokens=5_000,
    )
    assert clamped.estimated_cost_usd == pytest.approx((1_000 * 0.3125) / 1_000_000.0)

    # Long context (> 200,000 prompt tokens) switches input/output rates
    long_ctx = calculate_event_cost(
        pro,
        prompt_tokens=250_000,
        output_tokens=1_000,
        thinking_tokens=500,
        cached_tokens=50_000,
    )
    expected_lc = (200_000 * 2.5 + 50_000 * 0.3125 + 1_000 * 15.0 + 500 * 10.0) / 1_000_000.0
    assert long_ctx.used_long_context_rates is True
    assert long_ctx.estimated_cost_usd == pytest.approx(expected_lc, abs=1e-7)

    # Unknown model returns $0.0 and pricing_unknown=True
    unknown = calculate_event_cost(None, prompt_tokens=5000, output_tokens=500)
    assert unknown.estimated_cost_usd == 0.0
    assert unknown.pricing_unknown is True


def test_ingest_usage_event_dedup_unknown_model_and_429(app) -> None:
    ev1, dup1 = ingest_usage_event(
        {
            "model": "models/gemini-2.5-pro",
            "prompt_tokens": 10_000,
            "output_tokens": 500,
            "thinking_tokens": 200,
            "cached_tokens": 4_000,
            "idempotency_key": "req-abc-123",
            "timestamp_utc": "2026-12-30T19:50:00Z",
        }
    )
    assert dup1 is False
    assert ev1.model == "gemini-2.5-pro"
    assert ev1.total_tokens == 10_700
    assert ev1.pricing_unknown is False
    assert ev1.estimated_cost_usd > 0

    ev2, dup2 = ingest_usage_event(
        {
            "model": "gemini-2.5-pro",
            "prompt_tokens": 99_999,
            "output_tokens": 99_999,
            "idempotency_key": "req-abc-123",
        }
    )
    assert dup2 is True
    assert ev2.id == ev1.id
    assert db.session.query(ApiUsageEvent).count() == 1

    # Unknown model accepted with pricing_unknown=True and $0 cost
    unknown_ev, _ = ingest_usage_event(
        {"model": "gemini-9-experimental", "prompt_tokens": 1000, "output_tokens": 100}
    )
    assert unknown_ev.pricing_unknown is True
    assert unknown_ev.estimated_cost_usd == 0.0

    # HTTP 429 logs rate-limited with $0 cost
    rl_ev, _ = ingest_usage_event(
        {
            "model": "gemini-2.5-flash",
            "http_status": 429,
            "error_reason": "RESOURCE_EXHAUSTED",
        }
    )
    assert rl_ev.is_rate_limited is True
    assert rl_ev.estimated_cost_usd == 0.0


def test_validate_and_normalize_event_rejects_bad_inputs() -> None:
    with pytest.raises(EventValidationError) as exc1:
        validate_and_normalize_event("not-a-dict")
    assert "payload" in exc1.value.errors

    with pytest.raises(EventValidationError) as exc2:
        validate_and_normalize_event(
            {
                "model": "   ",
                "source": "invalid_src",
                "prompt_tokens": -5,
                "output_tokens": "abc",
                "http_status": 999,
                "idempotency_key": "x" * 129,
                "timestamp_utc": "not-a-date",
            }
        )
    errs = exc2.value.errors
    assert "model" in errs
    assert "source" in errs
    assert "prompt_tokens" in errs
    assert "output_tokens" in errs
    assert "http_status" in errs
    assert "idempotency_key" in errs
    assert "timestamp_utc" in errs
