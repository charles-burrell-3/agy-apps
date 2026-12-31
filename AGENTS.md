# agy-cb3 Workspace Rules & Context

## Repository Overview
- **Workspace root:** `/Users/charlie/Projects/agy-cb3` (renamed from `agy-playlist-gen`)
- **Developer:** Charles Burrell (`deltafront@gmail.com`)
- **Company / Brand:** `CompanyB`
- **License:** MIT (`LICENSE` at root and `common/LICENSE`)
- **Toolchain:** Python `>=3.12` (pinned `3.14` in `.python-version`), `uv` (installed at `~/.local/bin/uv`), `PySide6`, `pytest` + `pytest-cov` (`>=80%` coverage enforced per package), `ruff` (`line-length = 100`, `src = ["common/src", "apps/*/src"]`).

## Workspace Structure (`uv` Workspace)
- `pyproject.toml`: Root virtual workspace (`package = false`, `members = ["common", "apps/*"]`) + shared dev dependencies and `ruff` configuration.
- `Makefile`: Master Makefile runnable from the repository root (`update`, `run`, `run-local-itunes-tools`, `run-music-video-gen`, `run-gemini-usage-dashboard`, `test`, `lint`, `format`, `build`, `clean`). Auto-resolves `uv` from `PATH`, `~/.local/bin/uv`, or `/opt/homebrew/bin/uv`.
- `README.md`: Master README with GitHub Shields.io badges, Applications table (versions + links to each child app's `README.md` and `CHANGELOG.md`), Versioning & Changelogs policy, and Make Targets table.
- `CHANGELOG.md`: Master workspace changelog recording **all** changes across the workspace, `common`, and every app under `apps/`, with links to each package's individual changelog.
- `common/` (`cb3-common` package, independently versioned with `common/CHANGELOG.md` and `common/version-names.txt`):
  - `common/logo.png`: Shared CompanyB logo.
  - `common/LICENSE`: Shared MIT license text.
  - `common/CHANGELOG.md`: Package-specific changelog for `cb3-common`.
  - `common/src/cb3_common/`: Reusable `AppMetadata`, `get_logo_path()`, `load_license_text()`, `CompanyBLogoLabel`, `apply_company_icon()`, `AboutDialog`, and `install_about_menu()`.
  - `common/tests/test_common.py`: Unit tests for `cb3-common`.
- `apps/local-itunes-tools/` (`local-itunes-tools` package, Python module `local_itunes_tools`, independently versioned with `apps/local-itunes-tools/CHANGELOG.md` and `apps/local-itunes-tools/version-names.txt`):
  - macOS desktop app (PySide6 + AppleScript `osascript` targeting `Music.app` with `iTunes.app` fallback).
  - Features: tabbed UI with **Grouping Playlists** (gather library groupings with persistent IDs, search/filter groupings, distribute tracks evenly across `n` temporary playlists `{prefix}-{number}`, incremental **Only use newly added songs** mode with per-grouping history at `~/Library/Application Support/local-itunes-tools/history.json`, **Past Runs** table with **Append to Selected Run**) and **Deduplicate Library** (scan library tracks, match duplicates by Name/Artist/Album, Duration ±2s, or Name/Artist, configurable Keep Strategies, manual checkbox overrides, safety warnings, and batched removal), plus CompanyB logo + About dialog.

- `apps/music-video-gen/` (`music-video-gen` package, Python module `music_video_gen`, independently versioned with `apps/music-video-gen/CHANGELOG.md` and `apps/music-video-gen/version-names.txt`):
  - macOS desktop app (PySide6 + SQLite `ProjectRepository` + `afinfo`/`ffprobe`/`wave` audio inspection) for creating music videos from generated audio tracks; supports creating and persisting uniquely named projects (one track per project) in `apps/music-video-gen/projects.db`, selecting saved projects from the main screen with a **Project Overview** (project name, track name, length in minutes and seconds), Help dialogs & menu, and CompanyB logo + About dialog with Changelog link.
- `apps/gemini-usage-dashboard/` (`gemini-usage-dashboard` package, Python module `gemini_usage_dashboard`, independently versioned with `apps/gemini-usage-dashboard/CHANGELOG.md` and `apps/gemini-usage-dashboard/version-names.txt`):
  - Local-first Flask + Flask-SQLAlchemy (SQLite at `apps/gemini-usage-dashboard/instance/usage.db`) + Bootstrap 5 (light/dark themes, responsive desktop & mobile layout, Jinja2 macros, Chart.js) web dashboard tracking Gemini API usage/rate limits/spend (RPM/TPM/Pacific-midnight RPD/10-min spend cap, `POST /api/v1/usage/events` & `/batch`) and Gemini Web App subscription quotas (5-hour rolling compute allowance, 7-day weekly ceiling, quick-log, Sync %, Mark Capped, rollover history), plus CompanyB logo, Help modal, and About modal with Changelog viewer.

## Mandatory Conventions for Every App in `apps/*` (and `common/`)
1. **Shared Branding (`cb3-common`):** Every app under `apps/` must depend on `cb3-common` (`[tool.uv.sources] cb3-common = { workspace = true }`), display the CompanyB logo (`CompanyBLogoLabel` + `apply_company_icon`), and provide an **About** page (`AppMetadata` + `AboutDialog` + `install_about_menu`) showing the app details, version, developer, and MIT license.
2. **Independent Versioning, Version Names, Changelogs & Tagging:**
   - `common/` (`cb3-common`) and every app under `apps/<app>/` must be versioned **separately** (their own `version` in `pyproject.toml`, matching `__version__` in `src/<pkg>/__init__.py`, and version badge in their `README.md` linking to their own `CHANGELOG.md`).
   - Each package stores its available release version names in its own `version-names.txt` file (e.g., `apps/<app>/version-names.txt`, `common/version-names.txt`), one name per line. When creating/scaffolding a new app, always create `version-names.txt` as an **empty** file (do not pre-populate it with entries).
   - **Tagging & Releasing Workflow** (overrides the `[USED]` prefix behavior in the global `version-names` skill for this repository):
     1. Take the next version name from the package's `version-names.txt` and **remove** it from `version-names.txt` once used.
     2. Record the release **version and version name** (plus release notes) in **both** the package's individual `CHANGELOG.md` (`common/CHANGELOG.md` or `apps/<app>/CHANGELOG.md`) **and** the master root `CHANGELOG.md`.
     3. Update the package's `pyproject.toml`, `src/<pkg>/__init__.py`, package `README.md`, and root `README.md` listing.
     4. Tag the release using `{app-name}-{version}-{name}`, with `{name}` converted to lowercase **kebab-case** (e.g., `Animal Logic` → `animal-logic`, tag `local-itunes-tools-v0.1.0-animal-logic`).
   - Every change across `common/`, `apps/*`, and workspace-level files must always be recorded in the master root `CHANGELOG.md` in addition to the relevant package's `CHANGELOG.md`.
3. **Documentation:** Each app must have its own `apps/<app>/README.md` with GitHub Shields.io badges and Make Targets table, and be registered in the root `README.md` **Applications** table (with version, `README.md`, and `CHANGELOG.md` links).
4. **Root Runnability:** Each app must define a console script in `[project.scripts]` and be runnable from the repository root via `make run-<app>` and `make run APP=<app>`.
5. **Testing & Quality:** Maintain `>=80%` unit test coverage per package (`make test`) and zero `ruff` lint/format errors (`make lint`), including unit tests verifying `__version__` matches `pyproject.toml` and `CHANGELOG.md` exists.
6. **Branch Naming:** Feature work for each app proceeds on its own branch formatted as `feature/{app}/{description}` (enforced by `.githooks/pre-push` matching `^(feature|fix|documentation|cleanup)/[a-z0-9._-]+(/[a-z0-9._-]+)?$`).

## Pending Verification After Workspace Rename
The directory was renamed from `/Users/charlie/Projects/agy-playlist-gen` to `/Users/charlie/Projects/agy-cb3` and `cb3-common` + About dialog changes were added immediately afterward while the prior chat session's terminal CWD still pointed to the old path. First verification commands to run in `/Users/charlie/Projects/agy-cb3`:
1. `make update` (recreates `.venv` and installs `cb3-common` + `local-itunes-tools` + `music-video-gen`)
2. `make test` (runs `pytest` with `>=80%` coverage on `common/`, `apps/local-itunes-tools/`, and `apps/music-video-gen/`)
3. `make lint` (`ruff check .` and `ruff format --check .`)
4. `make build` (`uv build --all-packages`)

## Prior Conversation History
- Original setup conversation ID: `da2a554b-19e2-488c-9b59-27e101622a1a`
- Compact transcript: `/Users/charlie/.gemini/antigravity/brain/da2a554b-19e2-488c-9b59-27e101622a1a/.system_generated/logs/transcript.jsonl`
- Handoff summary: `/Users/charlie/.gemini/antigravity/brain/da2a554b-19e2-488c-9b59-27e101622a1a/handoff.md`
