# Changelog — cb3-common

All notable changes specific to the `cb3-common` (`common/`) shared package are documented in this file.
All changes are also recorded in the master workspace changelog: [CHANGELOG.md](../CHANGELOG.md).

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this package is versioned independently following [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed
- Updated shared CompanyB logo assets (`common/logo.png` and `common/CompanyBlogoFinal.jpg`) to the new CompanyB logo.

### Added
- Support for `changelog_path` / `changelog_url` on `AppMetadata`, a clickable **Changelog** link in `AboutDialog`, and a reusable `ChangelogDialog` viewer.
- Support for optional `version_name` in `AppMetadata` (`version_display`) so `AboutDialog` displays `<version> (<version_name>)`.
- Independent package versioning, dedicated `common/CHANGELOG.md`, and `common/version-names.txt` release name convention (removed on release, tagged as `cb3-common-{version}-{name}` in kebab-case, and recorded in both this changelog and the master `CHANGELOG.md`).
- Shared `cb3-common` workspace package providing the **CompanyB** logo (`common/logo.png`) and PySide6 helpers (`CompanyBLogoLabel`, `load_company_logo_pixmap`, `load_company_logo_icon`, `apply_company_icon`).
- Shared MIT license asset (`common/LICENSE`) and helper functions (`get_license_path`, `load_license_text`).
- Standardized `AppMetadata` model, `AboutDialog`, and `install_about_menu()` helper for all `agy-cb3` applications.
- Unit test suite (`common/tests/test_common.py`) enforcing >= 80% code coverage.
