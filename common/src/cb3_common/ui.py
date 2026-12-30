"""Shared PySide6 widgets for CompanyB logo display and standardized About dialogs."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QIcon, QPixmap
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
