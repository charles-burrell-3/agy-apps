# Changelog — Gemini Usage & Limits Dashboard (`gemini-usage-dashboard`)

All notable changes specific to the **Gemini Usage & Limits Dashboard** (`apps/gemini-usage-dashboard/`) application are documented in this file.
All changes are also recorded in the master workspace changelog: [CHANGELOG.md](../../CHANGELOG.md).

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this application is versioned independently following [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [v0.1.0] - 2026-12-30 (The Patriarch)

### Added
- Initial Phase 1 MVP of **Gemini Usage & Limits Dashboard** (`apps/gemini-usage-dashboard/`), built with Flask, Flask-SQLAlchemy (SQLite), Bootstrap 5 (light/dark themes, responsive desktop & mobile layout), reusable Jinja2 macros, and Chart.js.
- SQLAlchemy data model covering `api_usage_events`, `api_model_configs`, `subscription_quotas`, `subscription_usage_logs`, `subscription_window_history`, `app_settings`, and `alert_dispatch_log`, with idempotent first-boot seeding from `seed_data.json`.
- Direct usage ingestion API (`POST /api/v1/usage/events` and atomic `POST /api/v1/usage/events/batch`) with `models/` normalization, `idempotency_key` deduplication, cached + thinking + long-context token cost math, unknown model fallback (`pricing_unknown = true`), and live `rate_limit_snapshot` responses.
- Rate-limit calculation engine for rolling 60s RPM/TPM (cached input counted 1:1 toward TPM), 10-minute rolling spend cap, Pacific-midnight (`America/Los_Angeles`) RPD with DST-aware countdowns, and `429` incident tracking.
- Gemini Web App subscription tracking with 5-hour rolling compute allowance, 7-day weekly ceiling, optional discrete counters, weighted quick-log buttons, inline **Sync %**, **Mark Capped (100%)**, live countdown timers, and automatic rollover archiving into `subscription_window_history`.
- Four responsive Bootstrap 5 screens: **Overview** (`/`), **Gemini API** (`/api-usage`), **Web App** (`/subscriptions`), and **Settings** (`/settings`) including CSV/JSON usage import/export and full JSON config backup/restore.
- Shared **CompanyB** branding (`cb3-common` logo, **About** modal with developer/version/MIT license/Changelog link, and **Help** modal).
- Background daemon CLI (`gemini-usage-dashboard`) that launches Flask detached in the background (with PID tracking in `instance/dashboard.pid` and logs in `instance/dashboard.log`), opens the dashboard automatically in the default browser once healthy, and supports `--stop`, `--status`, `--foreground`, and `make stop` / `make stop-gemini-usage-dashboard`.
- Comprehensive `pytest` unit test suite with >= 80% code coverage enforcement.
