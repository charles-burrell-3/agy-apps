"""Unit tests for shared CompanyB branding, assets, and About dialog."""

from __future__ import annotations

import os
import tomllib
from pathlib import Path
from unittest.mock import MagicMock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication, QMainWindow

import cb3_common
import cb3_common.assets
from cb3_common import (
    COMPANY_NAME,
    AboutDialog,
    AppMetadata,
    ChangelogDialog,
    CompanyBLogoLabel,
    apply_company_icon,
    get_license_path,
    get_logo_path,
    install_about_menu,
    load_company_logo_icon,
    load_company_logo_pixmap,
    load_license_text,
)


@pytest.fixture(scope="session")
def qapp() -> QApplication:
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    return QApplication([])


def test_app_metadata_developer_display() -> None:
    with_email = AppMetadata(
        name="Demo App",
        version="1.2.3",
        version_name="Aurora",
        description="A demo utility.",
        developer="Charles Burrell",
        email="deltafront@gmail.com",
        license_type="MIT License",
    )
    assert with_email.company == COMPANY_NAME
    assert with_email.version_display == "1.2.3 (Aurora)"
    assert with_email.developer_display == "Charles Burrell (deltafront@gmail.com)"

    without_email = AppMetadata(
        name="Demo App",
        version="1.2.3",
        description="A demo utility.",
        developer="Charles Burrell",
        email="",
    )
    assert without_email.version_display == "1.2.3"
    assert without_email.developer_display == "Charles Burrell"


def test_shared_logo_and_license_assets_resolve() -> None:
    logo = get_logo_path()
    assert logo is not None
    assert logo.name == "logo.png"
    assert logo.is_file()

    license_path = get_license_path()
    assert license_path is not None
    assert license_path.is_file()

    license_text = load_license_text()
    assert "MIT License" in license_text
    assert "Charles Burrell" in license_text


def test_asset_helpers_handle_missing_files(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    missing = tmp_path / "does_not_exist"
    monkeypatch.setattr(cb3_common.assets, "_candidate_logo_paths", lambda: (missing,))
    monkeypatch.setattr(cb3_common.assets, "_candidate_license_paths", lambda: (missing,))

    assert get_logo_path() is None
    assert get_license_path() is None
    assert load_license_text() == "License text unavailable."


def test_logo_loaders_and_label(qapp: QApplication, tmp_path: Path) -> None:
    pixmap = load_company_logo_pixmap(size=48)
    assert not pixmap.isNull()
    assert pixmap.width() <= 48
    assert pixmap.height() <= 48

    icon = load_company_logo_icon()
    assert not icon.isNull()

    label = CompanyBLogoLabel(size=40)
    assert not label.pixmap().isNull()
    assert label.width() == 40
    assert label.height() == 40

    window = QMainWindow()
    assert apply_company_icon(window) is True
    assert not window.windowIcon().isNull()

    # Fallback paths when logo is missing or corrupt
    missing = tmp_path / "missing.png"
    assert load_company_logo_pixmap(logo_path=missing).isNull()
    assert load_company_logo_icon(logo_path=missing).isNull()
    assert apply_company_icon(window, logo_path=missing) is False

    bad_file = tmp_path / "corrupt.png"
    bad_file.write_bytes(b"not a png")
    assert load_company_logo_pixmap(logo_path=bad_file).isNull()

    fallback_label = CompanyBLogoLabel(size=32, logo_path=missing)
    assert fallback_label.text() == "CB"
    window.close()


def test_about_dialog_and_menu_installation(
    qapp: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    meta = AppMetadata(
        name="Sample Tool",
        version="2.0.0",
        version_name="Aurora",
        description="Helpful CompanyB desktop app.",
        developer="Charles Burrell",
        email="deltafront@gmail.com",
        license_type="MIT License",
    )
    dialog = AboutDialog(meta)
    assert dialog.windowTitle() == "About Sample Tool"
    assert dialog.app_name_label.text() == "Sample Tool"
    assert dialog.company_label.text() == "CompanyB"
    assert dialog.description_label.text() == "Helpful CompanyB desktop app."
    assert dialog.version_value_label.text() == "2.0.0 (Aurora)"
    assert dialog.developer_value_label.text() == "Charles Burrell (deltafront@gmail.com)"
    assert dialog.license_value_label.text() == "MIT License"
    assert "MIT License" in dialog.license_text_edit.toPlainText()
    assert dialog.changelog_link_label is None
    assert dialog.open_changelog() is False
    assert not dialog.logo_label.pixmap().isNull()
    dialog.close()

    # Custom on_open callback
    window = QMainWindow()
    opened = MagicMock()
    action = install_about_menu(window, meta, on_open=opened)
    assert action.text() == "About Sample Tool"
    action.trigger()
    opened.assert_called_once()

    # Default modal handler
    exec_mock = MagicMock(return_value=0)
    monkeypatch.setattr(AboutDialog, "exec", exec_mock)
    default_action = install_about_menu(window, meta)
    default_action.trigger()
    exec_mock.assert_called_once()
    window.close()


def test_about_dialog_changelog_link_local_and_external(
    qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    changelog_file = tmp_path / "CHANGELOG.md"
    changelog_file.write_text("# Changelog\n\n## [v1.0.0]\n- Initial release\n", encoding="utf-8")

    local_meta = AppMetadata(
        name="Sample Tool",
        version="1.0.0",
        version_name="Aurora",
        description="App with local changelog.",
        changelog_path=changelog_file,
        changelog_url="https://example.com/CHANGELOG.md",
    )
    about = AboutDialog(local_meta)
    assert about.changelog_link_label is not None
    assert "View Changelog" in about.changelog_link_label.text()

    changelog_dialog = about.create_changelog_dialog()
    assert "Initial release" in changelog_dialog.changelog_browser.toPlainText()
    assert changelog_dialog.external_link_label is not None
    changelog_dialog.close()

    exec_mock = MagicMock(return_value=0)
    monkeypatch.setattr(ChangelogDialog, "exec", exec_mock)
    about.changelog_link_label.linkActivated.emit("changelog")
    exec_mock.assert_called_once()
    about.close()

    # Fallback when changelog_path is absent or missing -> opens URL via QDesktopServices
    url_only_meta = AppMetadata(
        name="URL Only",
        version="1.0.0",
        description="App with remote changelog.",
        changelog_url="https://example.com/CHANGELOG.md",
    )
    url_about = AboutDialog(url_only_meta)
    open_url_mock = MagicMock(return_value=True)
    monkeypatch.setattr("cb3_common.ui.QDesktopServices.openUrl", open_url_mock)
    assert url_about.open_changelog() is True
    open_url_mock.assert_called_once()
    url_about.close()

    # Fallback dialog text when file missing
    missing_dialog = ChangelogDialog(url_only_meta)
    assert "unavailable" in missing_dialog.changelog_browser.toPlainText()
    missing_dialog.close()


def test_package_version_and_changelog_exist() -> None:
    package_root = Path(__file__).resolve().parents[1]
    pyproject = tomllib.loads((package_root / "pyproject.toml").read_text(encoding="utf-8"))
    assert cb3_common.__version__ == pyproject["project"]["version"]
    assert (package_root / "CHANGELOG.md").is_file()
    assert (package_root / "version-names.txt").is_file()
    assert (package_root.parent / "CHANGELOG.md").is_file()
