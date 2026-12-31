# Changelog

All notable changes across the `agy-cb3` workspace — including `common` (`cb3-common`) and every application under `apps/` — are documented in this master changelog.

Each workspace package is also versioned independently and maintains its own package-specific changelog:
- **cb3-common (`common/`)**: [common/CHANGELOG.md](common/CHANGELOG.md)
- **Local iTunes Tools (`apps/local-itunes-tools/`)**: [apps/local-itunes-tools/CHANGELOG.md](apps/local-itunes-tools/CHANGELOG.md)
- **Music Video Generator (`apps/music-video-gen/`)**: [apps/music-video-gen/CHANGELOG.md](apps/music-video-gen/CHANGELOG.md)
- **Gemini Usage & Limits Dashboard (`apps/gemini-usage-dashboard/`)**: [apps/gemini-usage-dashboard/CHANGELOG.md](apps/gemini-usage-dashboard/CHANGELOG.md)

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project and its packages adhere to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed
- **[workspace]** Updated `.githooks/pre-commit` to re-exec under native `arm64` on Apple Silicon when invoked via an `x86_64` (Rosetta) `git` binary so universal2 Python matches `arm64` wheels installed by `uv`.
- **[workspace]** Updated `.githooks/pre-push` to support per-app feature branch names matching `^(feature|fix|documentation|cleanup)/[a-z0-9._-]+(/[a-z0-9._-]+)?$` (e.g., `feature/{app}/{description}`).
- **[common]** Updated shared CompanyB logo assets (`common/logo.png` and `common/CompanyBlogoFinal.jpg`) to the new CompanyB logo across all apps.
- **[workspace]** Renamed top-level workspace directory and workspace project to `agy-cb3`.
- **[workspace]** Refactored repository into a multi-app `uv` workspace under `apps/`, moving Local iTunes Tools into `apps/local-itunes-tools/` (originally `apps/grouping-playlists/`) with its own `README.md`, `CHANGELOG.md`, `pyproject.toml`, and `Makefile`, while keeping all apps runnable and testable from the repository root.

### Added
- **[common]** Added `changelog_path` / `changelog_url` support and `ChangelogDialog` so `AboutDialog` displays a clickable **Changelog** link.
- **[common]** Added `version_name` / `version_display` to `AppMetadata` so `AboutDialog` displays the release version name alongside the semantic version across workspace apps (`local-itunes-tools`: `0.2.0 (Baby Mammoth)`, `music-video-gen`: `0.2.0 (Baile Átha Cliath)`).
- **[workspace]** Added `.githooks/pre-commit` git hook running `ruff` lint/format checks and `pytest` unit tests (>= 80% coverage per package) across `common` and all `apps/*`.
- **[workspace]** Added `.githooks/pre-push` git hook (configured via `core.hooksPath` and `make update`) that blocks pushing branches not matching `^(feature|fix|documentation|cleanup)\/[a-z0-9._-]+$`.
- **[workspace]** Added `run-music-video-gen` target in root `Makefile` and registered `music-video-gen` in root `README.md`.
- **[workspace]** Established independent versioning, per-package `CHANGELOG.md` files, per-package `version-names.txt` release name pools (removing names as used), and `{app-name}-{version}-{name}` (kebab-case name) git tagging for `common` (`cb3-common`) and every app under `apps/`, while continuing to record all changes and releases in this master `CHANGELOG.md`.
- **[common]** Created shared `common` (`cb3-common`) workspace package providing the **CompanyB** logo (`common/logo.png`), MIT license (`common/LICENSE`), standardized `AboutDialog` + `install_about_menu`, and dedicated [common/CHANGELOG.md](common/CHANGELOG.md).
- **[workspace]** Added MIT `LICENSE` at the repository root and GitHub badges across root and child READMEs.
- **[workspace]** Comprehensive `pytest` unit test suites with >= 80% coverage enforcement per package, `ruff` linting, and `Makefile` workflow.

## [gemini-usage-dashboard-v0.1.0-the-patriarch] - 2026-12-30 (The Patriarch)

### Added
- **[gemini-usage-dashboard]** Initial Phase 1 MVP Flask web dashboard in `apps/gemini-usage-dashboard/` (Flask-SQLAlchemy + SQLite, Bootstrap 5 responsive light/dark UI, reusable Jinja2 macros, Chart.js, and CompanyB branding with Help, About, and Changelog modals).
- **[gemini-usage-dashboard]** Direct Gemini API usage ingestion (`POST /api/v1/usage/events` and atomic `/batch`), rolling 60s RPM/TPM, 10-minute spend cap, Pacific-midnight RPD with live countdowns, `429` tracking, and CSV/JSON import & export.
- **[gemini-usage-dashboard]** Gemini Web App subscription quota tracking (5-hour rolling allowance, 7-day weekly ceiling, optional discrete counters, quick-log, Sync %, Mark Capped, and rollover archiving) plus data-driven 4-tab Settings and full JSON config backup/restore.
- **[gemini-usage-dashboard]** Background-task CLI (`gemini-usage-dashboard`) that launches Flask detached with PID tracking (`instance/dashboard.pid`) and logs (`instance/dashboard.log`), auto-opens the browser once healthy, and supports `--stop`, `--status`, `--foreground`, and root `make run-gemini-usage-dashboard` / `make stop-gemini-usage-dashboard` targets.

## [music-video-gen-v0.2.0-baile-átha-cliath] - 2026-12-30 (Baile Átha Cliath)

### Added
- **[music-video-gen]** Added SQLite-backed project creation and selection (`ProjectRepository` in `apps/music-video-gen/projects.db`, enforcing unique names and one audio track per project).
- **[music-video-gen]** Added two-pane main screen with searchable **Projects** list and **Project Overview** (project name, track name, length in minutes and seconds, audio metadata, track swap, and project deletion).
- **[music-video-gen]** Added tabbed **Help** dialog (`Overview`, `Projects`, `Supported Audio`), populated **Help** menu, and clickable **Changelog** link in the CompanyB-branded **About** dialog.

### Changed
- **[music-video-gen]** Included the release version name (`0.2.0 (Baile Átha Cliath)`) in the **About** and **Help** dialogs.

## [local-itunes-tools-v0.2.0-baby-mammoth] - 2026-12-29 (Baby Mammoth)

### Added
- **[local-itunes-tools]** Added a dedicated **Deduplicate Library** tab alongside **Grouping Playlists** to scan Apple Music / iTunes in 500-track chunks for duplicate tracks (configurable match criteria & keep strategies, Grouping column, per-track checkboxes, safety warnings, and batched removal).
- **[local-itunes-tools]** Added a tabbed **Help** dialog (`Overview`, `Grouping Playlists`, `Deduplicate Library`), populated **Help** menu bar actions, and contextual **Help** buttons.

### Changed
- **[local-itunes-tools]** Expanded the **Playlist Settings** and **Selected Grouping** views (`QScrollArea`, increased spacing, non-wrapping selection readout, and larger minimum heights) so controls and text never compress.
- **[local-itunes-tools]** Included the release version name (`0.2.0 (Baby Mammoth)`) in the **About** and **Help** dialogs.

## [music-video-gen-v0.1.0-αθήνα] - 2026-12-29 (Αθήνα)

### Added
- **[music-video-gen]** Initial `music-video-gen` desktop application built with Python and PySide6 in `apps/music-video-gen/` (with CompanyB logo, About dialog, independent versioning, `CHANGELOG.md`, and `version-names.txt`).
- **[music-video-gen]** Local audio track selection via native file picker dialog or drag-and-drop, displaying track length in minutes and seconds (`M:SS` and human-readable `X minutes, Y seconds`) along with file metadata (format, data format, file size, and path).
- **[music-video-gen]** Audio duration inspection backed by macOS `afinfo` with `ffprobe` and standard-library `wave` fallbacks.

## [local-itunes-tools-v0.1.0-animal-logic] - 2026-12-29 (Animal Logic)

### Changed
- **[local-itunes-tools]** Renamed application, directory, package, and Python module from `grouping-playlists` (`agy_playlist_gen`) to `local-itunes-tools` (`local_itunes_tools`) in `apps/local-itunes-tools/`, updating all internal and workspace root references (`Makefile`, `README.md`, `CHANGELOG.md`, `AGENTS.md`).

### Added
- **[local-itunes-tools]** Integrated the **CompanyB** logo and **About** page (app details, version, developer, and license) and added dedicated [apps/local-itunes-tools/CHANGELOG.md](apps/local-itunes-tools/CHANGELOG.md).
- **[local-itunes-tools]** Initial desktop application built with Python and PySide6 to fetch groupings from macOS Apple Music / iTunes.
- **[local-itunes-tools]** Even track distribution across `n` temporary playlists named `{prefix}-{number}` inside a configurable playlist folder.
- **[local-itunes-tools]** Configurable shuffle/library-order distribution, zero-padding, and existing folder behavior.
- **[local-itunes-tools]** Persistent per-grouping track history (`Only use newly added songs` option and `Reset History` control) so updated groupings can generate playlists solely from newly added tracks.
- **[local-itunes-tools]** Past playlist run history associated with each grouping (tracking folder, prefix, playlists, tracks, date/time generated, and date/time updated) with the ability to append new playlists directly to a previously generated playlist folder using continued `{prefix}-{number}` numbering.
- **[local-itunes-tools]** Live playlist preview, background AppleScript execution, and progress tracking.
