"""Help dialog with dedicated guides for Music Video Generator."""

from __future__ import annotations

from enum import IntEnum

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from cb3_common import AppMetadata, CompanyBLogoLabel, apply_company_icon


class HelpSection(IntEnum):
    """Tab indices inside `HelpDialog`."""

    OVERVIEW = 0
    PROJECTS = 1
    SUPPORTED_AUDIO = 2


_OVERVIEW_HTML = """\
<h3>Welcome to Music Video Generator</h3>
<p><b>Music Video Generator</b> is a macOS desktop application for creating and organizing music
video projects from your generated audio tracks.</p>

<h4>Quick Start</h4>
<ol>
  <li>Click <b>New Project…</b> (or press <code>Cmd+N</code>) to create a project.</li>
  <li>Enter a unique <b>Project Name</b> and select one local audio track from your computer.</li>
  <li>Select any saved project from the <b>Projects</b> list on the main screen to view its
  <b>Project Overview</b> — including project name, track name, and length in minutes and
  seconds.</li>
</ol>

<h4>Keyboard Shortcuts</h4>
<ul>
  <li><b>Cmd+N</b>: Create a new project</li>
  <li><b>Help Menu / F1</b>: Open this Help dialog</li>
</ul>
"""

_PROJECTS_HTML = """\
<h3>Projects Guide</h3>
<p>Every music video project is stored locally in a SQLite database
(<code>apps/music-video-gen/projects.db</code>) under a
<b>unique project name</b> (case-insensitive) and is paired with <b>one audio track</b>.</p>

<h4>Managing Projects</h4>
<ul>
  <li><b>Create a Project</b> — Click <b>New Project…</b>, enter a unique name, and select an
  audio track (or drag and drop an audio file onto the window when no project is selected).</li>
  <li><b>Select a Project</b> — Click any project in the left-hand <b>Projects</b> list (use the
  filter box to search by project or track name) to display its <b>Project Overview</b>.</li>
  <li><b>Replace Track</b> — With a project selected, click <b>Change Track…</b> (or drag and drop
  a new audio file onto the window) to swap its single audio track and update its length in the
  database.</li>
  <li><b>Delete a Project</b> — Select a project and click <b>Delete</b> to remove it from the
  database (your original audio file on disk is never modified or deleted).</li>
</ul>
"""

_SUPPORTED_AUDIO_HTML = """\
<h3>Supported Audio Formats</h3>
<p>Track durations and metadata are inspected automatically using macOS's built-in
<code>afinfo</code> tool, with <code>ffprobe</code> and Python's standard <code>wave</code>
module as fallbacks.</p>

<h4>Supported Extensions</h4>
<p><code>.mp3</code>, <code>.wav</code>, <code>.m4a</code>, <code>.aac</code>,
<code>.flac</code>, <code>.aiff</code>, <code>.aif</code>, <code>.aifc</code>,
<code>.ogg</code>, <code>.opus</code>, <code>.caf</code>, <code>.mp4</code>,
<code>.wma</code>.</p>

<h4>Track Length Display</h4>
<p>Track length is displayed in minutes and seconds in both clock notation (e.g., <code>3:45</code>)
and full words (e.g., <code>3 minutes, 45 seconds</code>).</p>
"""


class HelpDialog(QDialog):
    """Tabbed Help dialog documenting Music Video Generator features."""

    def __init__(
        self,
        metadata: AppMetadata,
        *,
        initial_section: HelpSection = HelpSection.OVERVIEW,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.metadata = metadata
        self.setWindowTitle(f"{metadata.name} Help")
        self.setMinimumSize(580, 440)
        self.resize(640, 500)
        apply_company_icon(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(12)

        self.logo_label = CompanyBLogoLabel(size=40, parent=self)
        title_col = QVBoxLayout()
        title_col.setSpacing(2)

        self.heading_label = QLabel(f"{metadata.name} Help")
        heading_font = self.heading_label.font()
        heading_font.setPointSize(16)
        heading_font.setBold(True)
        self.heading_label.setFont(heading_font)

        self.subheading_label = QLabel(f"{metadata.company} • Version {metadata.version_display}")
        title_col.addWidget(self.heading_label)
        title_col.addWidget(self.subheading_label)

        header.addWidget(self.logo_label, alignment=Qt.AlignmentFlag.AlignVCenter)
        header.addLayout(title_col, stretch=1)
        layout.addLayout(header)

        self.tabs = QTabWidget(self)
        self.overview_browser = self._make_browser(_OVERVIEW_HTML)
        self.projects_browser = self._make_browser(_PROJECTS_HTML)
        self.audio_browser = self._make_browser(_SUPPORTED_AUDIO_HTML)

        self.tabs.addTab(self.overview_browser, "Overview")
        self.tabs.addTab(self.projects_browser, "Projects")
        self.tabs.addTab(self.audio_browser, "Supported Audio")
        self.tabs.setCurrentIndex(int(initial_section))
        layout.addWidget(self.tabs, stretch=1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)

    def _make_browser(self, html: str) -> QTextBrowser:
        browser = QTextBrowser(self)
        browser.setOpenExternalLinks(False)
        browser.setHtml(html)
        return browser
