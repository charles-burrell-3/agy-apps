"""Standardized metadata model for CompanyB desktop applications."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

COMPANY_NAME = "CompanyB"
DEFAULT_DEVELOPER = "Charles Burrell"
DEFAULT_EMAIL = "deltafront@gmail.com"
DEFAULT_LICENSE = "MIT License"


@dataclass(frozen=True)
class AppMetadata:
    """Descriptive metadata displayed in an application's About page."""

    name: str
    version: str
    description: str
    version_name: str = ""
    developer: str = DEFAULT_DEVELOPER
    email: str = DEFAULT_EMAIL
    license_type: str = DEFAULT_LICENSE
    company: str = COMPANY_NAME
    changelog_url: str = ""
    changelog_path: Path | None = None

    @property
    def version_display(self) -> str:
        """Formatted version string with optional release version name."""
        clean_name = self.version_name.strip()
        if clean_name:
            return f"{self.version} ({clean_name})"
        return self.version

    @property
    def developer_display(self) -> str:
        """Formatted developer name with optional email address."""
        if self.email:
            return f"{self.developer} ({self.email})"
        return self.developer
