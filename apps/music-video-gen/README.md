# Music Video Generator

[![Version](https://img.shields.io/badge/version-0.2.0-blue)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](../../LICENSE)
[![Platform](https://img.shields.io/badge/platform-macOS-000000?logo=apple&logoColor=white)](https://www.apple.com/macos/)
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
`v0.2.0 (Baile Átha Cliath)` — versioned independently of the workspace and sibling apps. Upcoming release names are stored in [version-names.txt](version-names.txt) (created empty and removed as used during release). Release tags follow `music-video-gen-{version}-{name}` (kebab-case name). See [apps/music-video-gen/CHANGELOG.md](CHANGELOG.md) for changes specific to this application (all changes and releases are also recorded in the master [CHANGELOG.md](../../CHANGELOG.md)).

## Purpose
A macOS desktop application built with Python and PySide6 for creating music videos from generated audio tracks.

Current capabilities:
- **Project Management (SQLite):** Create and save music video projects under unique names (case-insensitive) in a local SQLite database (`apps/music-video-gen/projects.db`), with **one audio track per project**.
- **Main Screen Project Selector & Overview:** Browse, filter, select, update, and delete saved projects from the main screen. The **Project Overview** displays the project name, track name, and track length in minutes and seconds (both `M:SS` clock readout and human-readable `X minutes, Y seconds`), alongside audio format, file size, file path, and last-updated timestamp.
- Supports selecting local audio tracks via the native file dialog or drag-and-drop, using macOS `afinfo` natively (`.mp3`, `.wav`, `.m4a`, `.aac`, `.flac`, `.aiff`, `.caf`, `.mp4`, etc.) with `ffprobe` and Python `wave` fallbacks.
- Includes a tabbed **Help** dialog (`Overview`, `Projects`, `Supported Audio`) and populated **Help** menu, plus the shared **CompanyB** logo (`common/logo.png`) and **About** dialog with version name and clickable **Changelog** link.

> Part of [agy-cb3](../../README.md).

# Development

## Prerequisites
- macOS (uses built-in `afinfo` for audio inspection; optional `ffprobe` supported as fallback for additional formats)
- [uv](https://docs.astral.sh/uv/) (`>= 0.5`)
- Python `>= 3.12` (managed automatically by `uv` from the workspace root)

## Setup and Installation
From the repository root:
```bash
make update
```
Or from this app directory (`apps/music-video-gen`):
```bash
make update
```

## Running locally
From the **repository root** (recommended):
```bash
make run-music-video-gen
# or
make run APP=music-video-gen
```
Or from inside `apps/music-video-gen`:
```bash
make run
```

## Make Targets

| Target | Description |
| :--- | :--- |
| `update` | Sync workspace dependencies for this app via `uv` |
| `run` | Launch the Music Video Generator desktop app |
| `test` | Run this app's `pytest` unit test suite with a minimum 80% code coverage requirement |
| `lint` | Run `ruff` static analysis and formatting checks for this app |
| `format` | Auto-fix lint issues and format code for this app using `ruff` |
| `build` | Build source and wheel distributions for `music-video-gen` |
| `clean` | Remove build artifacts, caches, and coverage files for this app |
