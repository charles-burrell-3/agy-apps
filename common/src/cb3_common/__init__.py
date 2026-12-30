"""Shared CompanyB branding, assets, and About dialog for agy-cb3 applications."""

from cb3_common.assets import get_license_path, get_logo_path, load_license_text
from cb3_common.metadata import COMPANY_NAME, DEFAULT_DEVELOPER, DEFAULT_EMAIL, AppMetadata
from cb3_common.ui import (
    AboutDialog,
    ChangelogDialog,
    CompanyBLogoLabel,
    apply_company_icon,
    install_about_menu,
    load_company_logo_icon,
    load_company_logo_pixmap,
)

__all__ = [
    "COMPANY_NAME",
    "DEFAULT_DEVELOPER",
    "DEFAULT_EMAIL",
    "AboutDialog",
    "AppMetadata",
    "ChangelogDialog",
    "CompanyBLogoLabel",
    "apply_company_icon",
    "get_license_path",
    "get_logo_path",
    "install_about_menu",
    "load_company_logo_icon",
    "load_company_logo_pixmap",
    "load_license_text",
]
__version__ = "0.1.0"
