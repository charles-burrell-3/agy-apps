# Changelog — Music Video Generator (`music-video-gen`)

All notable changes specific to the **Music Video Generator** (`apps/music-video-gen/`) application are documented in this file.
All changes are also recorded in the master workspace changelog: [CHANGELOG.md](../../CHANGELOG.md).

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this application is versioned independently following [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [v0.2.0] - 2026-12-30 (Baile Átha Cliath)

### Added
- Project creation workflow (`NewProjectDialog`) allowing users to create projects with **one audio track per project** and save them under unique (case-insensitive) names in a local SQLite database (`apps/music-video-gen/projects.db`).
- Two-pane main screen with a searchable **Projects** list for selecting saved projects and a **Project Overview** showing **Project Name**, **Track Name**, **Track Length** (in minutes and seconds), audio format, file size, track file path (with **Change Track…**), and last-updated timestamp, plus project deletion.
- Tabbed **Help** dialog (`Overview`, `Projects`, `Supported Audio`) and populated **Help** menu bar actions alongside a header **Help** button.
- Clickable **Changelog** link inside the CompanyB-branded **About** dialog opening the rendered `CHANGELOG.md` (with GitHub link fallback).

### Changed
- Included the release version name (`0.2.0 (Baile Átha Cliath)`) in the **About** and **Help** dialogs.

## [v0.1.0] - 2026-12-29 (Αθήνα)

### Added
- Initial `music-video-gen` desktop application built with Python and PySide6 in `apps/music-video-gen/`.
- Local audio track selection via native file picker dialog or drag-and-drop, displaying track length in minutes and seconds (`M:SS` and human-readable `X minutes, Y seconds`) along with file metadata (format, data format, file size, and path).
- Audio duration inspection backed by macOS `afinfo` with `ffprobe` and standard-library `wave` fallbacks.
- Integrated the shared **CompanyB** logo and **About** page (`cb3-common`) displaying application details, version, developer, and MIT license.
- Independent application versioning, dedicated `apps/music-video-gen/CHANGELOG.md`, and `apps/music-video-gen/version-names.txt` release name pool.
- Comprehensive `pytest` unit test suite with >= 80% coverage enforcement.
