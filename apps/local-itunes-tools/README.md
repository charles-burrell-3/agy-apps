# Local iTunes Tools

[![Version](https://img.shields.io/badge/version-0.1.0-blue)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](../../LICENSE)
[![Platform](https://img.shields.io/badge/platform-macOS-000000?logo=apple&logoColor=white)](https://www.apple.com/macos/)
[![Apple Music](https://img.shields.io/badge/Apple%20Music-Music.app%20%2F%20iTunes-FA243C?logo=applemusic&logoColor=white)](https://www.apple.com/apple-music/)
[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![PySide6](https://img.shields.io/badge/UI-PySide6%20(Qt6)-41CD52?logo=qt&logoColor=white)](https://doc.qt.io/qtforpython-6/)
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
`v0.1.0 (Animal Logic)` — versioned independently of the workspace and sibling apps. Upcoming release names are stored in [version-names.txt](version-names.txt) (and removed as used during release). Release tags follow `local-itunes-tools-{version}-{name}` (kebab-case name, e.g., `local-itunes-tools-v0.1.0-animal-logic`). See [apps/local-itunes-tools/CHANGELOG.md](CHANGELOG.md) for changes specific to this application (all changes and releases are also recorded in the master [CHANGELOG.md](../../CHANGELOG.md)).

## Purpose
A macOS desktop application built with Python and PySide6 that reads track groupings from your iTunes / Apple Music (`Music.app`) library, lets you choose a specific grouping, and automatically generates `n` temporary playlists inside a specified playlist folder. Each generated playlist is named `{prefix}-{number}` (for example, `Workout-1`, `Workout-2`, `Workout-3`), with tracks shuffled (or kept in library order) and distributed evenly across all playlists.

Key capabilities:
- Automatically gathers all non-empty groupings and track counts from Apple Music (`Music.app`) or legacy `iTunes.app`.
- Interactive search and filtering over your groupings.
- Configurable number of temporary playlists (`n`), destination playlist folder name, and playlist prefix (`{prefix}-{number}`).
- Optional random shuffle (enabled by default) or sequential library-order splitting, plus optional zero-padded numbering.
- Incremental generation mode (**Only use newly added songs**) that tracks previously used track persistent IDs per grouping so subsequent runs only include newly added songs, with a **Reset History** action to start fresh.
- **Past Playlist Runs** history associated with each grouping — displaying folder name, prefix, playlist/track counts, **date/time generated**, and **date/time updated** — with one-click support to **append** new playlists (continuing `{prefix}-{number}` numbering) directly into a previously generated playlist folder.
- Configurable handling when the destination playlist folder already exists (reuse & clear existing playlists, reuse & append, or replace folder).
- Live preview of the playlists and track distribution before creating anything in your library.
- **Deduplicate Library** tab: scan your Apple Music / iTunes library in 500-track chunks with live progress to detect duplicate tracks (matching by Name/Artist/Album, Name/Artist/Album + Duration ±2s, or Name/Artist across albums), display each copy's **Grouping** and metadata, automatically mark duplicates using a configurable Keep Strategy (highest quality, most played, first/last in library), manually toggle individual copies, warn before deleting all copies of a song, and remove selected duplicate tracks in batches.
- Built-in **Help** menu and contextual **Help** dialogs (**Overview & Quick Start**, **Grouping Playlists Guide**, and **Deduplicate Library Guide**) accessible from the menu bar, header **Help** button, or tab **Help** button.
- Incorporates the shared **CompanyB** logo (`common/logo.png`) in the window header and app icon, plus an **About** page (accessible via the header **About** button or **Help → About**) detailing the app, version, developer, and MIT license.

> Part of [agy-cb3](../../README.md).

# Development

## Prerequisites
- macOS with **Apple Music** (`Music.app`) or **iTunes** (`iTunes.app`)
- [uv](https://docs.astral.sh/uv/) (`>= 0.5`)
- Python `>= 3.12` (managed automatically by `uv` from the workspace root)
- macOS Automation permission granted to your terminal / Python to control `Music.app` (macOS prompts automatically on first run)

## Setup and Installation
From the repository root:
```bash
make update
```
Or from this app directory (`apps/local-itunes-tools`):
```bash
make update
```

## Running locally
From the **repository root** (recommended):
```bash
make run-local-itunes-tools
# or
make run APP=local-itunes-tools
```
Or from inside `apps/local-itunes-tools`:
```bash
make run
```
On first run, macOS may prompt you to allow Automation access to **Music**. Approve the prompt so the app can read track groupings and create playlist folders and playlists.

## Make Targets

| Target | Description |
| :--- | :--- |
| `update` | Sync workspace dependencies for this app via `uv` |
| `run` | Launch the Local iTunes Tools desktop app |
| `test` | Run this app's `pytest` unit test suite with a minimum 80% code coverage requirement |
| `lint` | Run `ruff` static analysis and formatting checks for this app |
| `format` | Auto-fix lint issues and format code for this app using `ruff` |
| `build` | Build source and wheel distributions for `local-itunes-tools` |
| `clean` | Remove build artifacts, caches, and coverage files for this app |
