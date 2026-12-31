# Gemini Usage & Limits Dashboard

[![Version](https://img.shields.io/badge/version-0.1.0-blue)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](../../LICENSE)
[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Web-Flask%20%2B%20SQLAlchemy-000000?logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![Bootstrap](https://img.shields.io/badge/UI-Bootstrap%205-7952B3?logo=bootstrap&logoColor=white)](https://getbootstrap.com/)
[![uv](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json)](https://github.com/astral-sh/uv)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![pytest](https://img.shields.io/badge/tests-pytest-0A9EDC?logo=pytest&logoColor=white)](https://docs.pytest.org/)
[![Coverage](https://img.shields.io/badge/coverage-%E2%89%A580%25-brightgreen)](#make-targets)

# Details

## Developer
Charles Burrell

## Email
deltafront@gmail.com

## Version
`v0.1.0 (The Patriarch)` — versioned independently of the workspace and sibling apps. Upcoming release names are stored in [version-names.txt](version-names.txt) (and removed as used during release). Release tags follow `gemini-usage-dashboard-{version}-{name}` (kebab-case name, e.g., `gemini-usage-dashboard-v0.1.0-the-patriarch`). See [apps/gemini-usage-dashboard/CHANGELOG.md](CHANGELOG.md) for changes specific to this application (all changes and releases are also recorded in the master [CHANGELOG.md](../../CHANGELOG.md)).

## Purpose
A local-first Flask web dashboard (`127.0.0.1`) for tracking usage, rate limits, subscription quotas, and spend across both the **Gemini API** (Google AI Studio / GCP-linked projects) and **Gemini Web App subscriptions** (Free, Google AI Plus, Google AI Pro, Google AI Ultra, or Custom).

Phase 1 MVP capabilities:
- **Unified Overview (`/`):** KPI cards (API Spend MTD vs. budget + Total Gemini Spend, Token breakdown, API Rate-Limit Pressure & `429`s, Web App Allowance), interactive theme-aware Chart.js time-series & model/project breakdown charts, inline Web App quick-log controls, and recent API events.
- **Gemini API Tracking (`/api-usage` & `/api/v1/usage/events`):**
  - Direct JSON ingestion (`POST /api/v1/usage/events` and atomic `/batch` up to 500 events) with `models/` normalization, `idempotency_key` deduplication, cached + thinking + long-context pricing math, and unknown model fallback (`pricing_unknown = true`).
  - Rolling 60s **RPM** & **TPM** (cached input counted 1:1 toward TPM), rolling **10-Minute Spend Cap**, Pacific-midnight (`America/Los_Angeles`) **RPD** with live countdown, and `429` incident tracking.
  - Copy-pasteable `google-genai` & `curl` Quick Connect snippets, filterable paginated activity log, manual event entry, and CSV/JSON import & export.
- **Gemini Web App Subscriptions (`/subscriptions`):**
  - 5-hour rolling compute allowance, rolling 7-day weekly ceiling, and optional discrete counters (Deep Research, Imagen, Veo).
  - Weighted no-reload quick-log buttons, inline **Sync %** reconciliation, **Mark Capped (100%)**, live countdown timers, and automatic rollover archiving (`subscription_window_history`).
- **Data-Driven Settings (`/settings`):**
  - Four tabs for editing models & pricing (pinning unknown models at top), budgets/tiers/alerts, Web App plans & trackers, and JSON config export/import + non-destructive starter preset restoration.
- **Bootstrap 5 Responsive UI & CompanyB Branding:**
  - Light/dark theme toggle (`data-bs-theme`, persisted in `localStorage`, defaulting to OS preference), mobile & desktop friendly layout, reusable Jinja2 macros, shared **CompanyB** logo, **Help** modal, and **About** modal with Changelog viewer.

> Part of [agy-cb3](../../README.md).

# Development

## Prerequisites
- [uv](https://docs.astral.sh/uv/) (`>= 0.5`)
- Python `>= 3.12` (managed automatically by `uv` from the workspace root)

## Setup and Installation
From the repository root:
```bash
make update
```
Or from this app directory (`apps/gemini-usage-dashboard`):
```bash
make update
```

## Running locally
From the **repository root** (recommended):
```bash
make run-gemini-usage-dashboard
# or
make run APP=gemini-usage-dashboard
```
Or from inside `apps/gemini-usage-dashboard`:
```bash
make run
```
This starts the Flask server on `http://127.0.0.1:5000` as a **detached background task**, records its PID in `apps/gemini-usage-dashboard/instance/dashboard.pid`, writes server output to `apps/gemini-usage-dashboard/instance/dashboard.log`, and opens the dashboard in your default browser.

Data is persisted locally in `apps/gemini-usage-dashboard/instance/usage.db` (overridable via `GEMINI_DASHBOARD_DB_PATH` or `SQLALCHEMY_DATABASE_URI`). Pass `GEMINI_DASHBOARD_NO_BROWSER=1` to skip auto-opening the browser, `GEMINI_DASHBOARD_PORT=5050` to bind a different port, or `--foreground` to run in the foreground.

### Stopping the background task
Stop the running server from the shell using any of these commands:
```bash
# 1. Stop using the saved PID file (from the repository root)
kill $(cat apps/gemini-usage-dashboard/instance/dashboard.pid)

# 2. Or kill the specific PID printed when the server started
kill <PID>

# 3. Or stop via the Make target / CLI helper
make stop-gemini-usage-dashboard          # from repository root
make stop                                 # from apps/gemini-usage-dashboard

# 4. Fallback: find and stop whatever is listening on port 5000
kill $(lsof -ti tcp:5000)
```

To inspect server logs or check if it is running:
```bash
tail -f apps/gemini-usage-dashboard/instance/dashboard.log
uv run --package gemini-usage-dashboard gemini-usage-dashboard --status
```

## Make Targets

| Target | Description |
| :--- | :--- |
| `update` | Sync workspace dependencies for this app via `uv` and activate git hooks |
| `hooks` | Configure repository `core.hooksPath` to `.githooks` |
| `run` | Start the local Flask server on `127.0.0.1:5000` in the background and open it in the browser |
| `stop` | Stop the running background dashboard server using `instance/dashboard.pid` |
| `test` | Run this app's `pytest` unit test suite with a minimum 80% code coverage requirement |
| `lint` | Run `ruff` static analysis and formatting checks for this app |
| `format` | Auto-fix lint issues and format code for this app using `ruff` |
| `build` | Build source and wheel distributions for `gemini-usage-dashboard` |
| `clean` | Remove build artifacts, caches, and coverage files for this app |
