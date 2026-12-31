"""SQLAlchemy declarative models for the Gemini Usage & Limits Dashboard."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def utc_now() -> datetime:
    """Return current UTC timestamp as a timezone-naive datetime for SQLite consistency."""
    return datetime.now(UTC).replace(tzinfo=None)


def ensure_naive_utc(dt: datetime) -> datetime:
    """Convert any aware or naive datetime to timezone-naive UTC."""
    if dt.tzinfo is not None:
        return dt.astimezone(UTC).replace(tzinfo=None)
    return dt


def to_iso_utc(dt: datetime | None) -> str | None:
    """Format a UTC datetime as an ISO-8601 string ending in `Z`."""
    if dt is None:
        return None
    return ensure_naive_utc(dt).replace(tzinfo=UTC).isoformat().replace("+00:00", "Z")


class ApiUsageEvent(db.Model):
    """Single Gemini API call usage & rate-limit event."""

    __tablename__ = "api_usage_events"

    id = db.Column(db.Integer, primary_key=True)
    timestamp_utc = db.Column(db.DateTime, nullable=False, index=True, default=utc_now)
    source = db.Column(db.String(32), nullable=False, default="sdk")
    project_tag = db.Column(db.String(128), nullable=False, index=True, default="default")
    model = db.Column(db.String(128), nullable=False, index=True)
    endpoint = db.Column(db.String(64), nullable=False, default="generateContent")
    prompt_tokens = db.Column(db.Integer, nullable=False, default=0)
    output_tokens = db.Column(db.Integer, nullable=False, default=0)
    thinking_tokens = db.Column(db.Integer, nullable=False, default=0)
    cached_tokens = db.Column(db.Integer, nullable=False, default=0)
    total_tokens = db.Column(db.Integer, nullable=False, default=0)
    estimated_cost_usd = db.Column(db.Float, nullable=False, default=0.0)
    pricing_unknown = db.Column(db.Boolean, nullable=False, default=False)
    latency_ms = db.Column(db.Integer, nullable=True)
    http_status = db.Column(db.Integer, nullable=False, default=200)
    is_rate_limited = db.Column(db.Boolean, nullable=False, default=False)
    stream_aborted = db.Column(db.Boolean, nullable=False, default=False)
    error_reason = db.Column(db.String(255), nullable=True)
    idempotency_key = db.Column(db.String(128), nullable=True, unique=True)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "timestamp_utc": to_iso_utc(self.timestamp_utc),
            "source": self.source,
            "project_tag": self.project_tag,
            "model": self.model,
            "endpoint": self.endpoint,
            "prompt_tokens": self.prompt_tokens,
            "output_tokens": self.output_tokens,
            "thinking_tokens": self.thinking_tokens,
            "cached_tokens": self.cached_tokens,
            "total_tokens": self.total_tokens,
            "estimated_cost_usd": round(self.estimated_cost_usd, 8),
            "pricing_unknown": self.pricing_unknown,
            "latency_ms": self.latency_ms,
            "http_status": self.http_status,
            "is_rate_limited": self.is_rate_limited,
            "stream_aborted": self.stream_aborted,
            "error_reason": self.error_reason,
            "idempotency_key": self.idempotency_key,
        }


class ApiModelConfig(db.Model):
    """Data-driven pricing and rate-limit configuration for a Gemini API model."""

    __tablename__ = "api_model_configs"

    id = db.Column(db.Integer, primary_key=True)
    model_id = db.Column(db.String(128), nullable=False, unique=True)
    display_name = db.Column(db.String(128), nullable=False)
    tier = db.Column(db.String(32), nullable=False, default="tier_1")
    rpm_limit = db.Column(db.Integer, nullable=True)
    tpm_limit = db.Column(db.Integer, nullable=True)
    rpd_limit = db.Column(db.Integer, nullable=True)
    input_price_per_1m = db.Column(db.Float, nullable=False, default=0.0)
    output_price_per_1m = db.Column(db.Float, nullable=False, default=0.0)
    thinking_price_per_1m = db.Column(db.Float, nullable=True)
    cached_price_per_1m = db.Column(db.Float, nullable=False, default=0.0)
    long_context_threshold_tokens = db.Column(db.Integer, nullable=True)
    long_context_input_price_per_1m = db.Column(db.Float, nullable=True)
    long_context_output_price_per_1m = db.Column(db.Float, nullable=True)
    enabled = db.Column(db.Boolean, nullable=False, default=True)
    is_user_customized = db.Column(db.Boolean, nullable=False, default=False)
    updated_at = db.Column(db.DateTime, nullable=False, default=utc_now, onupdate=utc_now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "model_id": self.model_id,
            "display_name": self.display_name,
            "tier": self.tier,
            "rpm_limit": self.rpm_limit,
            "tpm_limit": self.tpm_limit,
            "rpd_limit": self.rpd_limit,
            "input_price_per_1m": self.input_price_per_1m,
            "output_price_per_1m": self.output_price_per_1m,
            "thinking_price_per_1m": self.thinking_price_per_1m,
            "cached_price_per_1m": self.cached_price_per_1m,
            "long_context_threshold_tokens": self.long_context_threshold_tokens,
            "long_context_input_price_per_1m": self.long_context_input_price_per_1m,
            "long_context_output_price_per_1m": self.long_context_output_price_per_1m,
            "enabled": self.enabled,
            "is_user_customized": self.is_user_customized,
            "updated_at": to_iso_utc(self.updated_at),
        }


class SubscriptionQuota(db.Model):
    """Gemini Web App subscription allowance or discrete activity tracker."""

    __tablename__ = "subscription_quotas"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(128), nullable=False, unique=True)
    unit = db.Column(db.String(32), nullable=False, default="percent")
    limit_value = db.Column(db.Float, nullable=False, default=100.0)
    window_type = db.Column(db.String(32), nullable=False, default="rolling_hours")
    window_value = db.Column(db.Integer, nullable=False, default=5)
    reset_timezone = db.Column(db.String(64), nullable=False, default="UTC")
    reset_hour = db.Column(db.Integer, nullable=True)
    current_window_start_utc = db.Column(db.DateTime, nullable=False, default=utc_now)
    quick_increments_json = db.Column(db.Text, nullable=False, default="[]")
    enabled = db.Column(db.Boolean, nullable=False, default=True)
    sort_order = db.Column(db.Integer, nullable=False, default=0)

    usage_logs = db.relationship(
        "SubscriptionUsageLog",
        back_populates="quota",
        cascade="all, delete-orphan",
        order_by="SubscriptionUsageLog.timestamp_utc.desc()",
    )
    window_history = db.relationship(
        "SubscriptionWindowHistory",
        back_populates="quota",
        cascade="all, delete-orphan",
        order_by="SubscriptionWindowHistory.window_end_utc.desc()",
    )

    @property
    def quick_increments(self) -> list[dict[str, Any]]:
        try:
            parsed = json.loads(self.quick_increments_json or "[]")
            return parsed if isinstance(parsed, list) else []
        except json.JSONDecodeError:
            return []

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "unit": self.unit,
            "limit_value": self.limit_value,
            "window_type": self.window_type,
            "window_value": self.window_value,
            "reset_timezone": self.reset_timezone,
            "reset_hour": self.reset_hour,
            "current_window_start_utc": to_iso_utc(self.current_window_start_utc),
            "quick_increments": self.quick_increments,
            "enabled": self.enabled,
            "sort_order": self.sort_order,
        }


class SubscriptionUsageLog(db.Model):
    """Audit log entry for a Web App quota adjustment, sync override, or cap mark."""

    __tablename__ = "subscription_usage_logs"

    id = db.Column(db.Integer, primary_key=True)
    quota_id = db.Column(
        db.Integer,
        db.ForeignKey("subscription_quotas.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    timestamp_utc = db.Column(db.DateTime, nullable=False, index=True, default=utc_now)
    event_type = db.Column(db.String(32), nullable=False, default="adjust")
    delta = db.Column(db.Float, nullable=False, default=0.0)
    resulting_value = db.Column(db.Float, nullable=False, default=0.0)
    note = db.Column(db.String(255), nullable=True)

    quota = db.relationship("SubscriptionQuota", back_populates="usage_logs")


class SubscriptionWindowHistory(db.Model):
    """Archived record of a completed subscription quota window."""

    __tablename__ = "subscription_window_history"

    id = db.Column(db.Integer, primary_key=True)
    quota_id = db.Column(
        db.Integer,
        db.ForeignKey("subscription_quotas.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    window_start_utc = db.Column(db.DateTime, nullable=False)
    window_end_utc = db.Column(db.DateTime, nullable=False)
    peak_value = db.Column(db.Float, nullable=False, default=0.0)
    limit_value = db.Column(db.Float, nullable=False, default=100.0)
    adjustment_count = db.Column(db.Integer, nullable=False, default=0)
    archived_at_utc = db.Column(db.DateTime, nullable=False, default=utc_now)

    quota = db.relationship("SubscriptionQuota", back_populates="window_history")


class AppSettings(db.Model):
    """Singleton row (id=1) holding dashboard budgets, tiers, alerts, and UI preferences."""

    __tablename__ = "app_settings"

    id = db.Column(db.Integer, primary_key=True)
    active_api_tier = db.Column(db.String(32), nullable=False, default="tier_1")
    spend_cap_10m_usd = db.Column(db.Float, nullable=True, default=10.0)
    monthly_api_budget_usd = db.Column(db.Float, nullable=False, default=25.0)
    billing_cycle_reset_day = db.Column(db.Integer, nullable=False, default=1)
    subscription_plan_name = db.Column(db.String(64), nullable=False, default="Google AI Pro")
    subscription_monthly_fee_usd = db.Column(db.Float, nullable=False, default=19.99)
    warning_threshold_pct = db.Column(db.Float, nullable=False, default=70.0)
    critical_threshold_pct = db.Column(db.Float, nullable=False, default=90.0)
    api_rpd_timezone = db.Column(db.String(64), nullable=False, default="America/Los_Angeles")
    display_timezone = db.Column(db.String(64), nullable=False, default="America/Los_Angeles")
    webhook_url = db.Column(db.String(512), nullable=True)
    theme = db.Column(db.String(16), nullable=False, default="auto")

    def to_dict(self) -> dict[str, Any]:
        return {
            "active_api_tier": self.active_api_tier,
            "spend_cap_10m_usd": self.spend_cap_10m_usd,
            "monthly_api_budget_usd": self.monthly_api_budget_usd,
            "billing_cycle_reset_day": self.billing_cycle_reset_day,
            "subscription_plan_name": self.subscription_plan_name,
            "subscription_monthly_fee_usd": self.subscription_monthly_fee_usd,
            "warning_threshold_pct": self.warning_threshold_pct,
            "critical_threshold_pct": self.critical_threshold_pct,
            "api_rpd_timezone": self.api_rpd_timezone,
            "display_timezone": self.display_timezone,
            "webhook_url": self.webhook_url,
            "theme": self.theme,
        }


class AlertDispatchLog(db.Model):
    """Deduplication log ensuring webhook alerts fire once per threshold crossing."""

    __tablename__ = "alert_dispatch_log"

    id = db.Column(db.Integer, primary_key=True)
    alert_key = db.Column(db.String(255), nullable=False, index=True)
    dispatched_at_utc = db.Column(db.DateTime, nullable=False, default=utc_now)
    http_status = db.Column(db.Integer, nullable=True)
