# Changelog — Local iTunes Tools (`local-itunes-tools`)

All notable changes specific to the **Local iTunes Tools** (`apps/local-itunes-tools/`) application are documented in this file.
All changes are also recorded in the master workspace changelog: [CHANGELOG.md](../../CHANGELOG.md).

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this application is versioned independently following [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [v0.1.0] - 2026-12-29 (Animal Logic)

### Changed
- Renamed application, directory, package, and module from `grouping-playlists` (`agy_playlist_gen`) to `local-itunes-tools` (`local_itunes_tools`) in `apps/local-itunes-tools/`.
- Moved into `apps/local-itunes-tools/` (originally `apps/grouping-playlists/`) as an independently versioned workspace package with its own `README.md`, `CHANGELOG.md`, `pyproject.toml`, and `Makefile`.

### Added
- Independent application versioning, dedicated `apps/local-itunes-tools/CHANGELOG.md`, and `apps/local-itunes-tools/version-names.txt` for release codenames (removed on release, tagged as `local-itunes-tools-{version}-{name}` in kebab-case, and recorded in both this changelog and the master `CHANGELOG.md`).
- Integrated the shared **CompanyB** logo and **About** page (`cb3-common`) displaying application details, version, developer, and MIT license.
- Initial desktop application built with Python and PySide6 to fetch groupings from macOS Apple Music (`Music.app`) / `iTunes.app`.
- Even track distribution across `n` temporary playlists named `{prefix}-{number}` inside a configurable playlist folder.
- Configurable shuffle/library-order distribution, zero-padding, and existing folder behavior.
- Persistent per-grouping track history (**Only use newly added songs** option and **Reset History** control) so updated groupings can generate playlists solely from newly added tracks.
- **Past Playlist Runs** history associated with each grouping (tracking folder, prefix, playlists, tracks, date/time generated, and date/time updated) with one-click support to append new playlists directly to a previously generated playlist folder using continued `{prefix}-{number}` numbering.
- Live playlist preview, background AppleScript execution, and progress tracking.
- Comprehensive `pytest` unit test suite with >= 80% coverage enforcement.
