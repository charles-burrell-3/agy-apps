"""Shared PySide6 widgets for CompanyB logo display and standardized About dialogs."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPlainTextEdit,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from cb3_common.assets import get_logo_path, load_license_text
from cb3_common.metadata import AppMetadata


def load_company_logo_pixmap(
    size: int | None = None,
    *,
    logo_path: Path | None = None,
) -> QPixmap:
    """Load the CompanyB logo as a QPixmap, optionally scaled cleanly to `size` px."""
    resolved = logo_path if logo_path is not None else get_logo_path()
    if resolved is None or not resolved.is_file():
        return QPixmap()

    pixmap = QPixmap(str(resolved))
    if pixmap.isNull():
        return QPixmap()

    if size is not None and size > 0:
        return pixmap.scaled(
            size,
            size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    return pixmap


def load_company_logo_icon(*, logo_path: Path | None = None) -> QIcon:
    """Load the CompanyB logo as a QIcon for application and window icons."""
    pixmap = load_company_logo_pixmap(logo_path=logo_path)
    return QIcon(pixmap) if not pixmap.isNull() else QIcon()


def apply_company_icon(
    target: QApplication | QWidget,
    *,
    logo_path: Path | None = None,
) -> bool:
    """Apply the CompanyB logo icon to a QApplication or QWidget."""
    icon = load_company_logo_icon(logo_path=logo_path)
    if icon.isNull():
        return False
    target.setWindowIcon(icon)
    return True


class CompanyBLogoLabel(QLabel):
    """Reusable QLabel displaying the scaled CompanyB logo."""

    def __init__(
        self,
        size: int = 44,
        *,
        logo_path: Path | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._logo_size = size
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFixedSize(size, size)
        self.setToolTip("CompanyB")

        pixmap = load_company_logo_pixmap(size=size, logo_path=logo_path)
        if not pixmap.isNull():
            self.setPixmap(pixmap)
        else:
            self.setText("CB")


class ChangelogDialog(QDialog):
    """Modal dialog rendering an application's Markdown CHANGELOG.md."""

    def __init__(
        self,
        metadata: AppMetadata,
        *,
        changelog_text: str | None = None,
        logo_path: Path | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.metadata = metadata
        self.setWindowTitle(f"{metadata.name} Changelog")
        self.setMinimumSize(560, 420)
        self.resize(640, 500)
        apply_company_icon(self, logo_path=logo_path)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(10)
        self.logo_label = CompanyBLogoLabel(size=36, logo_path=logo_path, parent=self)
        title_label = QLabel(f"{metadata.name} — Changelog ({metadata.version_display})")
        title_font = title_label.font()
        title_font.setPointSize(14)
        title_font.setBold(True)
        title_label.setFont(title_font)
        header.addWidget(self.logo_label, alignment=Qt.AlignmentFlag.AlignVCenter)
        header.addWidget(title_label, stretch=1)
        layout.addLayout(header)

        resolved_text = changelog_text
        if (
            resolved_text is None
            and metadata.changelog_path is not None
            and metadata.changelog_path.is_file()
        ):
            resolved_text = metadata.changelog_path.read_text(encoding="utf-8")
        if not resolved_text:
            resolved_text = "Changelog is unavailable."

        self.changelog_browser = QTextBrowser(self)
        self.changelog_browser.setOpenExternalLinks(True)
        self.changelog_browser.setMarkdown(resolved_text)
        layout.addWidget(self.changelog_browser, stretch=1)

        footer = QHBoxLayout()
        self.external_link_label: QLabel | None = None
        if metadata.changelog_url:
            self.external_link_label = QLabel(
                f'<a href="{metadata.changelog_url}">View Changelog on GitHub</a>'
            )
            self.external_link_label.setTextFormat(Qt.TextFormat.RichText)
            self.external_link_label.setOpenExternalLinks(True)
            footer.addWidget(self.external_link_label)
        footer.addStretch(1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        footer.addWidget(buttons)
        layout.addLayout(footer)


class AboutDialog(QDialog):
    """Standardized CompanyB About dialog displaying app details, version, dev, and license."""

    def __init__(
        self,
        metadata: AppMetadata,
        *,
        logo_path: Path | None = None,
        license_text: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.metadata = metadata
        self.setWindowTitle(f"About {metadata.name}")
        self.setMinimumWidth(460)
        self.resize(500, 460)
        apply_company_icon(self, logo_path=logo_path)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        # Top branding header with CompanyB logo
        header = QHBoxLayout()
        header.setSpacing(14)

        self.logo_label = CompanyBLogoLabel(size=64, logo_path=logo_path, parent=self)
        header.addWidget(self.logo_label, alignment=Qt.AlignmentFlag.AlignTop)

        title_col = QVBoxLayout()
        title_col.setSpacing(3)

        self.app_name_label = QLabel(metadata.name)
        name_font = self.app_name_label.font()
        name_font.setPointSize(17)
        name_font.setBold(True)
        self.app_name_label.setFont(name_font)

        self.company_label = QLabel(metadata.company)
        company_font = self.company_label.font()
        company_font.setBold(True)
        self.company_label.setFont(company_font)

        self.description_label = QLabel(metadata.description)
        self.description_label.setWordWrap(True)

        title_col.addWidget(self.app_name_label)
        title_col.addWidget(self.company_label)
        title_col.addWidget(self.description_label)
        header.addLayout(title_col, stretch=1)
        layout.addLayout(header)

        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.HLine)
        separator.setFrameShadow(QFrame.Shadow.Sunken)
        layout.addWidget(separator)

        # Structured metadata fields
        details_form = QFormLayout()
        details_form.setSpacing(8)
        self.version_value_label = QLabel(metadata.version_display)
        self.developer_value_label = QLabel(metadata.developer_display)
        self.license_value_label = QLabel(metadata.license_type)

        details_form.addRow("Version:", self.version_value_label)
        details_form.addRow("Developer:", self.developer_value_label)
        details_form.addRow("License:", self.license_value_label)

        self.changelog_link_label: QLabel | None = None
        if metadata.changelog_path is not None or metadata.changelog_url:
            href = metadata.changelog_url or "changelog"
            self.changelog_link_label = QLabel(f'<a href="{href}">View Changelog</a>')
            self.changelog_link_label.setTextFormat(Qt.TextFormat.RichText)
            self.changelog_link_label.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextBrowserInteraction
            )
            self.changelog_link_label.setOpenExternalLinks(False)
            self.changelog_link_label.linkActivated.connect(self._on_changelog_link_activated)
            details_form.addRow("Changelog:", self.changelog_link_label)

        layout.addLayout(details_form)

        # Full license text
        license_heading = QLabel("License Details:")
        heading_font = license_heading.font()
        heading_font.setBold(True)
        license_heading.setFont(heading_font)
        layout.addWidget(license_heading)

        resolved_license = license_text if license_text is not None else load_license_text()
        self.license_text_edit = QPlainTextEdit()
        self.license_text_edit.setReadOnly(True)
        self.license_text_edit.setPlainText(resolved_license)
        self.license_text_edit.setMinimumHeight(140)
        layout.addWidget(self.license_text_edit, stretch=1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)

    def create_changelog_dialog(self) -> ChangelogDialog:
        """Build the Changelog viewer dialog for this application."""
        return ChangelogDialog(self.metadata, parent=self)

    def open_changelog(self) -> bool:
        """Open the local Markdown changelog dialog or external changelog URL."""
        if self.metadata.changelog_path is not None and self.metadata.changelog_path.is_file():
            dialog = self.create_changelog_dialog()
            dialog.exec()
            return True
        if self.metadata.changelog_url:
            return QDesktopServices.openUrl(QUrl(self.metadata.changelog_url))
        return False

    def _on_changelog_link_activated(self, _href: str) -> None:
        self.open_changelog()


def install_about_menu(
    window: QMainWindow,
    metadata: AppMetadata,
    *,
    on_open: Callable[[], None] | None = None,
) -> QAction:
    """Install a standard Help -> About menu action (with macOS AboutRole)."""
    help_menu = window.menuBar().addMenu("&Help")
    about_action = QAction(f"About {metadata.name}", window)
    about_action.setMenuRole(QAction.MenuRole.AboutRole)

    if on_open is not None:
        about_action.triggered.connect(on_open)
    else:
        about_action.triggered.connect(lambda: AboutDialog(metadata, parent=window).exec())

    help_menu.addAction(about_action)
    return about_action
