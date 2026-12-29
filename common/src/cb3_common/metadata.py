"""Standardized metadata model for CompanyB desktop applications."""

from __future__ import annotations

from dataclasses import dataclass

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
    developer: str = DEFAULT_DEVELOPER
    email: str = DEFAULT_EMAIL
    license_type: str = DEFAULT_LICENSE
    company: str = COMPANY_NAME

    @property
    def developer_display(self) -> str:
        """Formatted developer name with optional email address."""
        if self.email:
            return f"{self.developer} ({self.email})"
        return self.developer
