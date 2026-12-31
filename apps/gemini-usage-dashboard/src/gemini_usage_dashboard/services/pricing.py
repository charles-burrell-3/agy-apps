"""Token pricing math, model normalization, and API usage event ingestion."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from gemini_usage_dashboard.models import (
    ApiModelConfig,
    ApiUsageEvent,
    db,
    ensure_naive_utc,
    utc_now,
)

VALID_SOURCES = frozenset({"proxy", "sdk", "import", "manual", "gcp"})


@dataclass(frozen=True)
class CostBreakdown:
    """Computed USD cost and pricing status for an API usage event."""

    estimated_cost_usd: float
    pricing_unknown: bool
    used_long_context_rates: bool = False


class EventValidationError(ValueError):
    """Raised when an incoming usage event payload fails validation."""

    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__("Invalid usage event payload.")
        self.errors = errors


def normalize_model_id(raw_model: str) -> str:
    """Strip whitespace and any leading `models/` prefix from a Gemini model ID."""
    cleaned = raw_model.strip()
    if cleaned.lower().startswith("models/"):
        cleaned = cleaned[len("models/") :].strip()
    return cleaned


def calculate_event_cost(
    model_config: ApiModelConfig | None,
    *,
    prompt_tokens: int,
    output_tokens: int,
    thinking_tokens: int = 0,
    cached_tokens: int = 0,
) -> CostBreakdown:
    """Compute estimated USD cost per Gemini billing rules.

    - `cached_tokens` is treated as a subset of `prompt_tokens` (never additive).
    - `thinking_tokens` uses `thinking_price_per_1m` when set, otherwise `output_price_per_1m`.
    - When `long_context_threshold_tokens` is exceeded (`prompt_tokens > threshold`),
      switches to long-context input/output rates if configured.
    - When `model_config` is None, returns `$0.0` with `pricing_unknown=True`.
    """
    if model_config is None:
        return CostBreakdown(estimated_cost_usd=0.0, pricing_unknown=True)

    prompt = max(0, int(prompt_tokens))
    output = max(0, int(output_tokens))
    thinking = max(0, int(thinking_tokens))
    cached = max(0, int(cached_tokens))

    use_long_context = (
        model_config.long_context_threshold_tokens is not None
        and prompt > model_config.long_context_threshold_tokens
    )

    input_rate = (
        model_config.long_context_input_price_per_1m
        if use_long_context and model_config.long_context_input_price_per_1m is not None
        else model_config.input_price_per_1m
    )
    output_rate = (
        model_config.long_context_output_price_per_1m
        if use_long_context and model_config.long_context_output_price_per_1m is not None
        else model_config.output_price_per_1m
    )
    thinking_rate = (
        model_config.thinking_price_per_1m
        if model_config.thinking_price_per_1m is not None
        else output_rate
    )
    cached_rate = model_config.cached_price_per_1m

    billable_cached = min(prompt, cached)
    billable_non_cached = max(0, prompt - billable_cached)

    cost = (
        (billable_non_cached * input_rate)
        + (billable_cached * cached_rate)
        + (output * output_rate)
        + (thinking * thinking_rate)
    ) / 1_000_000.0

    return CostBreakdown(
        estimated_cost_usd=round(cost, 8),
        pricing_unknown=False,
        used_long_context_rates=use_long_context,
    )


def _parse_non_negative_int(
    payload: dict[str, Any],
    field: str,
    errors: dict[str, str],
    *,
    default: int | None = 0,
    allow_none: bool = False,
) -> int | None:
    raw = payload.get(field, default)
    if raw is None:
        if allow_none:
            return None
        errors[field] = "Must be an integer >= 0."
        return 0
    if isinstance(raw, bool) or not isinstance(raw, int):
        try:
            if isinstance(raw, bool):
                raise ValueError("bool")
            value = int(raw)
        except (TypeError, ValueError):
            errors[field] = "Must be an integer >= 0."
            return default
    else:
        value = raw
    if value < 0:
        errors[field] = "Must be >= 0."
        return default
    return value


def _parse_timestamp(raw: Any, errors: dict[str, str]) -> datetime:
    if raw is None or raw == "":
        return utc_now()
    if isinstance(raw, datetime):
        return ensure_naive_utc(raw)
    if not isinstance(raw, str):
        errors["timestamp_utc"] = "Must be an ISO-8601 UTC timestamp string."
        return utc_now()
    text = raw.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        errors["timestamp_utc"] = "Invalid ISO-8601 timestamp."
        return utc_now()
    return ensure_naive_utc(parsed)


def validate_and_normalize_event(payload: Any) -> dict[str, Any]:
    """Validate and normalize a single incoming usage event dictionary."""
    if not isinstance(payload, dict):
        raise EventValidationError({"payload": "Expected a JSON object."})

    errors: dict[str, str] = {}
    raw_model = payload.get("model")
    if not isinstance(raw_model, str) or not normalize_model_id(raw_model):
        errors["model"] = "A non-empty model string is required."
        model = ""
    else:
        model = normalize_model_id(raw_model)

    endpoint = str(payload.get("endpoint") or "generateContent").strip() or "generateContent"
    project_tag = str(payload.get("project_tag") or "default").strip() or "default"

    source = str(payload.get("source") or "sdk").strip().lower()
    if source not in VALID_SOURCES:
        errors["source"] = f"Must be one of: {', '.join(sorted(VALID_SOURCES))}."

    prompt_tokens = _parse_non_negative_int(payload, "prompt_tokens", errors, default=0) or 0
    output_tokens = _parse_non_negative_int(payload, "output_tokens", errors, default=0) or 0
    thinking_tokens = _parse_non_negative_int(payload, "thinking_tokens", errors, default=0) or 0
    cached_tokens = _parse_non_negative_int(payload, "cached_tokens", errors, default=0) or 0

    default_total = prompt_tokens + output_tokens + thinking_tokens
    if "total_tokens" in payload and payload["total_tokens"] is not None:
        total_tokens = (
            _parse_non_negative_int(payload, "total_tokens", errors, default=default_total)
            or default_total
        )
    else:
        total_tokens = default_total

    latency_ms = _parse_non_negative_int(
        payload, "latency_ms", errors, default=None, allow_none=True
    )

    http_status = _parse_non_negative_int(payload, "http_status", errors, default=200)
    if http_status is None or not (100 <= http_status <= 599):
        errors["http_status"] = "Must be a valid HTTP status code (100-599)."
        http_status = 200

    raw_idem = payload.get("idempotency_key")
    idempotency_key: str | None = None
    if raw_idem is not None and raw_idem != "":
        if not isinstance(raw_idem, str):
            errors["idempotency_key"] = "Must be a string."
        else:
            idempotency_key = raw_idem.strip()
            if len(idempotency_key) > 128:
                errors["idempotency_key"] = "Maximum length is 128 characters."

    is_rate_limited = bool(payload.get("is_rate_limited", http_status == 429))
    stream_aborted = bool(payload.get("stream_aborted", False))
    raw_error = payload.get("error_reason")
    error_reason = str(raw_error).strip()[:255] if raw_error else None
    timestamp_utc = _parse_timestamp(payload.get("timestamp_utc"), errors)

    if errors:
        raise EventValidationError(errors)

    return {
        "timestamp_utc": timestamp_utc,
        "source": source,
        "project_tag": project_tag[:128],
        "model": model[:128],
        "endpoint": endpoint[:64],
        "prompt_tokens": prompt_tokens,
        "output_tokens": output_tokens,
        "thinking_tokens": thinking_tokens,
        "cached_tokens": cached_tokens,
        "total_tokens": total_tokens,
        "latency_ms": latency_ms,
        "http_status": http_status,
        "is_rate_limited": is_rate_limited,
        "stream_aborted": stream_aborted,
        "error_reason": error_reason,
        "idempotency_key": idempotency_key,
    }


def ingest_usage_event(
    payload: dict[str, Any],
    *,
    commit: bool = True,
) -> tuple[ApiUsageEvent, bool]:
    """Validate, deduplicate, price, and persist a single `ApiUsageEvent`.

    Returns `(event, deduplicated)`.
    """
    normalized = validate_and_normalize_event(payload)

    idem_key = normalized["idempotency_key"]
    if idem_key:
        existing = (
            db.session.query(ApiUsageEvent)
            .filter(ApiUsageEvent.idempotency_key == idem_key)
            .first()
        )
        if existing is not None:
            return existing, True

    model_config = (
        db.session.query(ApiModelConfig)
        .filter(ApiModelConfig.model_id == normalized["model"])
        .first()
    )

    if normalized["is_rate_limited"] or normalized["http_status"] >= 400:
        cost_breakdown = CostBreakdown(
            estimated_cost_usd=0.0,
            pricing_unknown=model_config is None,
        )
    else:
        cost_breakdown = calculate_event_cost(
            model_config,
            prompt_tokens=normalized["prompt_tokens"],
            output_tokens=normalized["output_tokens"],
            thinking_tokens=normalized["thinking_tokens"],
            cached_tokens=normalized["cached_tokens"],
        )

    event = ApiUsageEvent(
        **normalized,
        estimated_cost_usd=cost_breakdown.estimated_cost_usd,
        pricing_unknown=cost_breakdown.pricing_unknown,
    )
    db.session.add(event)
    if commit:
        db.session.commit()
    else:
        db.session.flush()
    return event, False
