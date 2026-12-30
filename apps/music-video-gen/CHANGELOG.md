# Changelog — Music Video Generator (`music-video-gen`)

All notable changes specific to the **Music Video Generator** (`apps/music-video-gen/`) application are documented in this file.
All changes are also recorded in the master workspace changelog: [CHANGELOG.md](../../CHANGELOG.md).

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this application is versioned independently following [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed
- Included the release version name (`0.1.0 (Αθήνα)`) in the **About** dialog.

## [v0.1.0] - 2026-12-29 (Αθήνα)

### Added
- Initial `music-video-gen` desktop application built with Python and PySide6 in `apps/music-video-gen/`.
- Local audio track selection via native file picker dialog or drag-and-drop, displaying track length in minutes and seconds (`M:SS` and human-readable `X minutes, Y seconds`) along with file metadata (format, data format, file size, and path).
- Audio duration inspection backed by macOS `afinfo` with `ffprobe` and standard-library `wave` fallbacks.
- Integrated the shared **CompanyB** logo and **About** page (`cb3-common`) displaying application details, version, developer, and MIT license.
- Independent application versioning, dedicated `apps/music-video-gen/CHANGELOG.md`, and `apps/music-video-gen/version-names.txt` release name pool.
- Comprehensive `pytest` unit test suite with >= 80% coverage enforcement.
