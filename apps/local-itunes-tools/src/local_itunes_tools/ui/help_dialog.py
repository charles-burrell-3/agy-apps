"""Help dialog with dedicated guides for Local iTunes Tools features."""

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
    GROUPING_PLAYLISTS = 1
    DEDUPLICATE_LIBRARY = 2


_OVERVIEW_HTML = """\
<h3>Welcome to Local iTunes Tools</h3>
<p><b>Local iTunes Tools</b> connects to Apple Music (<code>Music.app</code>) or legacy
<code>iTunes.app</code> on macOS via AppleScript to help you organize and maintain your local
music library.</p>

<h4>Included Tools</h4>
<ul>
  <li><b>Grouping Playlists</b> — Split all tracks matching a library <i>Grouping</i> tag into
  <code>n</code> evenly balanced temporary playlists inside a playlist folder, with incremental
  newly-added-only runs and past-run append history.</li>
  <li><b>Deduplicate Library</b> — Scan your entire library to detect duplicate tracks, compare
  metadata (including <i>Grouping</i>, duration, bit rate, file size, and play count), and safely
  remove unwanted duplicate copies.</li>
</ul>

<h4>macOS Permissions</h4>
<p>On first use, macOS prompts you to allow Automation access to <b>Music</b>. If access was
previously denied, enable it in <i>System Settings → Privacy &amp; Security → Automation</i>.</p>

<h4>Keyboard Shortcuts</h4>
<ul>
  <li><b>Cmd+R</b> (<code>Ctrl+R</code>): Refresh library groupings</li>
  <li><b>Help Menu / F1</b>: Open this Help dialog</li>
</ul>
"""

_GROUPING_PLAYLISTS_HTML = """\
<h3>Grouping Playlists Guide</h3>
<p>Use the <b>Grouping Playlists</b> tab to turn any non-empty track <i>Grouping</i> in your
library into a set of evenly sized temporary playlists inside a playlist folder.</p>

<h4>Step-by-Step</h4>
<ol>
  <li>Click <b>Refresh Groupings</b> (or press <code>Cmd+R</code>) to load all groupings and track
  counts from your library.</li>
  <li>Select a grouping from the left pane (use the filter box to search).</li>
  <li>Configure the <b>Number of Playlists</b>, destination <b>Temporary Folder</b>, and
  <b>Playlist Prefix</b> (playlists are named <code>{prefix}-{number}</code>).</li>
  <li>Review the <b>Preview</b> pane, then click <b>Create Playlists</b>.</li>
</ol>

<h4>Options</h4>
<ul>
  <li><b>Shuffle tracks randomly before splitting</b> — Randomizes track order before dealing
  tracks evenly across playlists. Uncheck to keep library order.</li>
  <li><b>Zero-pad playlist numbers</b> — Formats playlist names like <code>Workout-01</code>
  instead of <code>Workout-1</code>.</li>
  <li><b>Only use newly added songs</b> — Tracks previously used track IDs per grouping so future
  runs include only songs added since your last generation. Click <b>Reset History</b> to forget
  prior tracks for the selected grouping.</li>
  <li><b>If Folder Exists</b> — Choose whether to reuse the folder and clear old playlists,
  reuse and keep existing playlists, or replace the folder completely.</li>
</ul>

<h4>Past Runs &amp; Appending</h4>
<p>The <b>Past Runs</b> table lists prior playlist runs for the selected grouping along with
playlist/track counts and Generated/Updated timestamps. Select a past run and click
<b>Append to Selected Run</b> (or double-click a row) to add new playlists directly into that
folder using continued <code>{prefix}-{number}</code> numbering.</p>
"""

_DEDUPLICATE_LIBRARY_HTML = """\
<h3>Deduplicate Library Guide</h3>
<p>Use the <b>Deduplicate Library</b> tab to scan your library for duplicate tracks, inspect each
copy side-by-side, and remove unwanted duplicates.</p>

<h4>Step-by-Step</h4>
<ol>
  <li>Click <b>Scan Library for Duplicates</b>. Tracks are fetched in 500-track chunks with live
  progress updates.</li>
  <li>Choose your <b>Match Criteria</b> and <b>Keep Strategy</b> (results update immediately
  without needing to rescan).</li>
  <li>Inspect each duplicate group in the tree, including each copy's <b>Grouping</b>,
  <b>Length</b>, <b>Bit Rate</b>, <b>Size</b>, and <b>Plays</b>.</li>
  <li>Check or uncheck any copy in the <b>Action</b> column (<b>Keep</b> vs <b>Remove</b>).</li>
  <li>Click <b>Remove Selected Duplicates</b> and confirm in the dialog.</li>
</ol>

<h4>Match Criteria</h4>
<ul>
  <li><b>Name, Artist &amp; Album (Exact)</b> — Matches tracks with the same normalized title,
  artist, and album (best default to avoid flagging live or greatest-hits versions).</li>
  <li><b>Name, Artist, Album &amp; Duration (±2s)</b> — Strictest mode; also requires track
  durations to be within 2 seconds so radio edits and extended mixes stay separate.</li>
  <li><b>Name &amp; Artist (Any Album)</b> — Broadest match; finds duplicate songs across
  different albums and compilations.</li>
</ul>

<h4>Keep Strategies &amp; Safety</h4>
<ul>
  <li><b>Keep highest quality</b> — Keeps the copy with the highest bit rate (breaking ties by
  file size, then play count).</li>
  <li><b>Keep most played</b> — Keeps the copy with the highest play count.</li>
  <li><b>Keep first / last in library</b> — Keeps the earliest or latest library entry.</li>
  <li>Use <b>Auto-Select Duplicates</b> to reapply the active strategy or <b>Deselect All</b> to
  clear all checkmarks.</li>
  <li>If you manually check <i>every</i> copy in any duplicate group, a prominent warning is shown
  both in the summary bar and in the removal confirmation dialog so you do not accidentally remove
  the last remaining copy of a song.</li>
</ul>
"""


class HelpDialog(QDialog):
    """Tabbed Help dialog documenting Local iTunes Tools features and workflows."""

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
        self.setMinimumSize(620, 480)
        self.resize(680, 540)
        apply_company_icon(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        # Header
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

        # Tabbed guide pages
        self.tabs = QTabWidget(self)
        self.overview_browser = self._make_browser(_OVERVIEW_HTML)
        self.grouping_browser = self._make_browser(_GROUPING_PLAYLISTS_HTML)
        self.dedupe_browser = self._make_browser(_DEDUPLICATE_LIBRARY_HTML)

        self.tabs.addTab(self.overview_browser, "Overview")
        self.tabs.addTab(self.grouping_browser, "Grouping Playlists")
        self.tabs.addTab(self.dedupe_browser, "Deduplicate Library")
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
