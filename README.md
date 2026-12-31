# agy-cb3

[![Version](https://img.shields.io/badge/version-0.1.0-blue)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-macOS-000000?logo=apple&logoColor=white)](https://www.apple.com/macos/)
[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![uv](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json)](https://github.com/astral-sh/uv)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![pytest](https://img.shields.io/badge/tests-pytest-0A9EDC?logo=pytest&logoColor=white)](https://docs.pytest.org/)
[![Coverage](https://img.shields.io/badge/coverage-%E2%89%A580%25-brightgreen)](#make-targets)

# Details

## Developer
Charles Burrell

## Email
deltafront@gmail.com

## Purpose
A multi-app repository (`uv` workspace) housing desktop utilities for managing and generating iTunes / Apple Music (`Music.app`) playlists on macOS. Each application lives in its own directory under `apps/` with its own `README.md`, source package, and unit test suite, while sharing a single root virtual environment and being directly runnable from the repository root.

## Applications

| Application | Version | Description | Run from Root | Documentation | Changelog |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Local iTunes Tools** (`local-itunes-tools`) | `0.2.0` (`Baby Mammoth`) | Reads track groupings from Apple Music / iTunes, splits tracks into `n` temporary playlists (`{prefix}-{number}`) inside a playlist folder (with incremental newly-added-only and append-to-run history), includes a dedicated **Deduplicate Library** tab to find and remove duplicate tracks, and displays the CompanyB logo and About page. | `make run-local-itunes-tools` (or `make run APP=local-itunes-tools`) | [README](apps/local-itunes-tools/README.md) | [CHANGELOG](apps/local-itunes-tools/CHANGELOG.md) |
| **Music Video Generator** (`music-video-gen`) | `0.2.0` (`Baile Átha Cliath`) | Desktop application for creating music videos from generated audio tracks; creates and persists uniquely named projects (one audio track per project) in SQLite, displays a selectable project list and **Project Overview** (project name, track name, and length in minutes and seconds), and includes Help dialogs, CompanyB branding, and an About dialog with Changelog link. | `make run-music-video-gen` (or `make run APP=music-video-gen`) | [README](apps/music-video-gen/README.md) | [CHANGELOG](apps/music-video-gen/CHANGELOG.md) |
| **Gemini Usage & Limits Dashboard** (`gemini-usage-dashboard`) | `0.1.0` (`The Patriarch`) | Local-first Flask + SQLAlchemy + Bootstrap 5 web dashboard tracking Gemini API usage, rate limits (RPM/TPM/RPD/10-min spend cap), and Gemini Web App subscription quotas with light/dark themes, Chart.js visualizations, and CompanyB branding. | `make run-gemini-usage-dashboard` (or `make run APP=gemini-usage-dashboard`) | [README](apps/gemini-usage-dashboard/README.md) | [CHANGELOG](apps/gemini-usage-dashboard/CHANGELOG.md) |

## Shared Packages & Branding

- **[common](common/README.md)** (`cb3-common`, version `0.1.0` — [CHANGELOG](common/CHANGELOG.md)): Houses the shared **CompanyB** logo (`common/logo.png`), MIT license (`common/LICENSE`), and reusable PySide6 branding components (`CompanyBLogoLabel`, `apply_company_icon`, `AppMetadata`, `AboutDialog`, `install_about_menu`). Every app developed in `agy-cb3` must incorporate the CompanyB logo and include an **About** page detailing the application, version, developer, and license.

## Versioning & Changelogs

Each package in this workspace — `common` (`cb3-common`) and every application under `apps/<app>/` — is **versioned independently** using Semantic Versioning (`pyproject.toml`, `__version__`, and its `README.md` version badge), keeps its pool of upcoming release names in its own `version-names.txt`, and maintains its own package-specific `CHANGELOG.md`:
- Workspace master changelog (records **all** changes across every package and workspace-level files): [CHANGELOG.md](CHANGELOG.md)
- `cb3-common` changelog: [common/CHANGELOG.md](common/CHANGELOG.md) (version names: [common/version-names.txt](common/version-names.txt))
- `local-itunes-tools` changelog: [apps/local-itunes-tools/CHANGELOG.md](apps/local-itunes-tools/CHANGELOG.md) (version names: [apps/local-itunes-tools/version-names.txt](apps/local-itunes-tools/version-names.txt))
- `music-video-gen` changelog: [apps/music-video-gen/CHANGELOG.md](apps/music-video-gen/CHANGELOG.md) (version names: [apps/music-video-gen/version-names.txt](apps/music-video-gen/version-names.txt))
- `gemini-usage-dashboard` changelog: [apps/gemini-usage-dashboard/CHANGELOG.md](apps/gemini-usage-dashboard/CHANGELOG.md) (version names: [apps/gemini-usage-dashboard/version-names.txt](apps/gemini-usage-dashboard/version-names.txt))

### Release & Tagging Convention
When tagging and releasing an app (or `common`):
1. Select the next version name from that package's `version-names.txt` and **remove** it from `version-names.txt`.
2. Record both the **version** and **version name** in that package's `CHANGELOG.md` **and** in the master [CHANGELOG.md](CHANGELOG.md).
3. Tag the release using `{app-name}-{version}-{name}` with `{name}` formatted in lowercase **kebab-case** (for example, `Animal Logic` → `local-itunes-tools-v0.1.0-animal-logic`).

# Development

## Prerequisites
- macOS with **Apple Music** (`Music.app`) or **iTunes** (`iTunes.app`)
- [uv](https://docs.astral.sh/uv/) (`>= 0.5`)
- Python `>= 3.12` (managed automatically by `uv`, pinned to `3.14` in `.python-version`)
- macOS Automation permission granted to your terminal / Python to control `Music.app` (macOS prompts automatically on first run)

## Setup and Installation
1. Clone the repository from GitHub:
   ```bash
   git clone <repository-url>
   cd agy-cb3
   ```
2. Install dependencies for all workspace apps into the shared virtual environment:
   ```bash
   make update
   ```

## Running locally
Every app in `apps/` can be launched directly from the repository root:

```bash
# Run the default app (local-itunes-tools)
make run

# Run a specific app by target
make run-local-itunes-tools
make run-music-video-gen
make run-gemini-usage-dashboard

# Or pass any app name via APP=<app-name>
make run APP=local-itunes-tools
make run APP=music-video-gen
make run APP=gemini-usage-dashboard
```

### Adding a New App
1. Create a new directory `apps/<app-name>/` with `pyproject.toml`, `README.md`, `CHANGELOG.md`, an **empty** `version-names.txt`, `Makefile`, `src/<package_name>/`, and `tests/`.
2. Give the app its own independent semantic version in `apps/<app-name>/pyproject.toml` and `src/<package_name>/__init__.py`, link its `README.md` version badge to its own `CHANGELOG.md`, store its upcoming release names in `apps/<app-name>/version-names.txt`, and record all changes and releases (version + name) in both `apps/<app-name>/CHANGELOG.md` and the master `CHANGELOG.md` using tags formatted as `{app-name}-{version}-{name}` (kebab-case name).
3. Depend on the shared `cb3-common` workspace package (`dependencies = [..., "cb3-common"]` and `[tool.uv.sources] cb3-common = { workspace = true }`).
4. Incorporate the **CompanyB** logo (`CompanyBLogoLabel` and `apply_company_icon`) and wire the standard **About** page (`AppMetadata`, `AboutDialog`, and `install_about_menu`) showing the app description, version, developer, and license.
5. Define a console script matching `<app-name>` in `[project.scripts]` inside `apps/<app-name>/pyproject.toml`.
6. Run `make update` to register the new workspace member.
7. Add a `run-<app-name>` target in the root `Makefile` and list the new app (with its version and links to its `README.md` and `CHANGELOG.md`) in the **Applications** table above and in the master `CHANGELOG.md`.

## Make Targets

| Target | Description |
| :--- | :--- |
| `update` | Install or update dependencies for all apps in the `uv` workspace and configure `.githooks` |
| `run` | Launch an app from the root directory (defaults to `APP=local-itunes-tools`; override with `make run APP=<app>`) |
| `run-local-itunes-tools` | Launch the Local iTunes Tools desktop app from the root directory |
| `run-music-video-gen` | Launch the Music Video Generator desktop app from the root directory |
| `run-gemini-usage-dashboard` | Start the Gemini Usage & Limits Dashboard Flask web app on `127.0.0.1:5000` in the background and open it in the browser |
| `stop-gemini-usage-dashboard` | Stop the running background Gemini Usage & Limits Dashboard server |
| `test` | Run every app's `pytest` unit test suite with a minimum 80% code coverage requirement per app |
| `lint` | Run `ruff` static analysis and formatting checks across all apps |
| `format` | Auto-fix lint issues and format code across all apps using `ruff` |
| `build` | Build source and wheel distributions for all workspace apps via `uv build --all-packages` |
| `clean` | Remove build artifacts, caches, and coverage files across root and all apps |
