# cb3-common

[![Version](https://img.shields.io/badge/version-0.1.0-blue)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![PySide6](https://img.shields.io/badge/UI-PySide6%20(Qt6)-41CD52?logo=qt&logoColor=white)](https://doc.qt.io/qtforpython-6/)

# Details

## Developer
Charles Burrell

## Email
deltafront@gmail.com

## Version
`0.1.0` — versioned independently of the workspace and sibling apps. Upcoming release names are stored in [version-names.txt](version-names.txt) (and removed as used during release). Release tags follow `cb3-common-{version}-{name}` (kebab-case name, e.g., `cb3-common-v0.1.0-aurora`). See [common/CHANGELOG.md](CHANGELOG.md) for `cb3-common`-specific changes (all changes and releases are also recorded in the master [CHANGELOG.md](../CHANGELOG.md)).

## Purpose
Shared `CompanyB` branding library for every application in the [agy-cb3](../README.md) workspace. Provides:
- The shared **CompanyB** logo (`common/logo.png`) and helper loaders (`CompanyBLogoLabel`, `load_company_logo_pixmap`, `load_company_logo_icon`, `apply_company_icon`).
- The shared MIT license (`common/LICENSE`) and loader (`load_license_text`).
- `AppMetadata` and the standardized **`AboutDialog`** + `install_about_menu()` helper so every app displays the CompanyB logo and an **About** page detailing the application, version, developer, and license.

# Development

## Prerequisites
- Managed via the root `uv` workspace (`../pyproject.toml`).

## Setup and Installation
From the repository root:
```bash
make update
```

## Usage in an App
1. Add `"cb3-common"` to `dependencies` and `[tool.uv.sources]` (`cb3-common = { workspace = true }`) in your app's `pyproject.toml`.
2. Define an `AppMetadata` instance with the app's name, version, description, developer, email, and license type.
3. Place `CompanyBLogoLabel` in your window header, call `apply_company_icon(...)`, and wire `AboutDialog` + `install_about_menu(...)`.

## Make Targets

All targets are run from the repository root (`make update`, `make test`, `make lint`, `make build`).
