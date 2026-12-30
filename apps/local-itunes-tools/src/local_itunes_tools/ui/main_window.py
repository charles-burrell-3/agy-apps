"""Main desktop window for Local iTunes Tools."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from cb3_common import (
    COMPANY_NAME,
    AboutDialog,
    AppMetadata,
    CompanyBLogoLabel,
    apply_company_icon,
    install_about_menu,
)
from local_itunes_tools import __version__, __version_name__
from local_itunes_tools.history import format_local_timestamp
from local_itunes_tools.models import (
    ExistingFolderBehavior,
    GenerationProgress,
    GenerationRequest,
    GenerationResult,
    GroupingSummary,
    PlaylistRun,
)
from local_itunes_tools.music_client import MusicClient
from local_itunes_tools.planner import next_playlist_index, preview_distribution, validate_request
from local_itunes_tools.ui.dedupe_tab import DeduplicateTab
from local_itunes_tools.ui.help_dialog import HelpDialog, HelpSection
from local_itunes_tools.ui.workers import CreatePlaylistsWorker, FetchGroupingsWorker

MAX_PREVIEW_ROWS = 15

DEFAULT_APP_METADATA = AppMetadata(
    name="Local iTunes Tools",
    version=__version__,
    version_name=__version_name__,
    description=(
        "macOS desktop utilities for iTunes / Apple Music: split track groupings into "
        "n temporary playlists inside a playlist folder (with newly-added-only and "
        "append-to-run history) and deduplicate library tracks."
    ),
    developer="Charles Burrell",
    email="deltafront@gmail.com",
    license_type="MIT License",
    company=COMPANY_NAME,
)


class MainWindow(QMainWindow):
    """Primary application window for selecting a grouping and generating playlists."""

    def __init__(
        self,
        client: MusicClient | None = None,
        *,
        metadata: AppMetadata | None = None,
        auto_load: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._client = client if client is not None else MusicClient()
        self.app_metadata = metadata if metadata is not None else DEFAULT_APP_METADATA
        self._all_groupings: list[GroupingSummary] = []
        self._selected_grouping: GroupingSummary | None = None
        self._append_target_run: PlaylistRun | None = None
        self._prefix_edited_manually = False
        self._fetch_worker: FetchGroupingsWorker | None = None
        self._create_worker: CreatePlaylistsWorker | None = None

        self.setWindowTitle(self.app_metadata.name)
        self.setMinimumSize(1020, 740)
        self.resize(1200, 860)
        apply_company_icon(self)

        self._build_ui()
        self._about_action = install_about_menu(
            self,
            self.app_metadata,
            on_open=self.show_about_dialog,
        )
        self._install_help_menu_items()
        self._connect_signals()
        self._update_preview_and_state()

        if auto_load:
            self.refresh_groupings()

    def _build_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)

        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(16, 16, 16, 16)
        root_layout.setSpacing(12)

        # Header row with CompanyB logo and actions
        header_layout = QHBoxLayout()
        header_layout.setSpacing(12)

        self.logo_label = CompanyBLogoLabel(size=44, parent=self)

        title_block = QVBoxLayout()
        title_block.setSpacing(2)

        self.title_label = QLabel(self.app_metadata.name)
        title_font = self.title_label.font()
        title_font.setPointSize(18)
        title_font.setBold(True)
        self.title_label.setFont(title_font)

        self.subtitle_label = QLabel(
            f"{self.app_metadata.company} • Connected library target: {self._client.app_name}.app"
        )
        title_block.addWidget(self.title_label)
        title_block.addWidget(self.subtitle_label)

        self.refresh_button = QPushButton("Refresh Groupings")
        self.refresh_button.setToolTip("Reload track groupings from your library (Cmd+R)")

        self.help_button = QPushButton("Help")
        self.help_button.setToolTip(f"Open {self.app_metadata.name} Help (F1)")

        self.about_button = QPushButton("About")
        self.about_button.setToolTip(f"About {self.app_metadata.name}")

        header_layout.addWidget(self.logo_label, alignment=Qt.AlignmentFlag.AlignVCenter)
        header_layout.addLayout(title_block, stretch=1)
        header_layout.addWidget(self.refresh_button, alignment=Qt.AlignmentFlag.AlignVCenter)
        header_layout.addWidget(self.help_button, alignment=Qt.AlignmentFlag.AlignVCenter)
        header_layout.addWidget(self.about_button, alignment=Qt.AlignmentFlag.AlignVCenter)
        root_layout.addLayout(header_layout)

        # Tab container housing Grouping Playlists and Deduplicate Library
        self.tabs = QTabWidget(self)

        # Tab 1: Grouping Playlists
        playlists_tab = QWidget(self.tabs)
        playlists_tab_layout = QVBoxLayout(playlists_tab)
        playlists_tab_layout.setContentsMargins(12, 12, 12, 12)
        playlists_tab_layout.setSpacing(10)

        # Main two-pane splitter
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        # Left pane: Groupings selector
        left_group = QGroupBox("Library Groupings")
        left_layout = QVBoxLayout(left_group)
        left_layout.setSpacing(8)

        self.filter_input = QLineEdit()
        self.filter_input.setPlaceholderText("Filter groupings...")
        self.filter_input.setClearButtonEnabled(True)

        self.groupings_list = QListWidget()
        self.groupings_list.setAlternatingRowColors(True)

        self.groupings_summary_label = QLabel("No groupings loaded yet.")

        left_layout.addWidget(self.filter_input)
        left_layout.addWidget(self.groupings_list, stretch=1)
        left_layout.addWidget(self.groupings_summary_label)

        # Right pane: Past Runs, Settings & Live Preview
        right_container = QWidget()
        right_layout = QVBoxLayout(right_container)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(10)

        self.runs_group = QGroupBox("Past Runs")
        runs_layout = QVBoxLayout(self.runs_group)
        runs_layout.setSpacing(6)

        self.runs_table = QTableWidget(0, 6)
        self.runs_table.setHorizontalHeaderLabels(
            ["Folder", "Prefix", "Playlists", "Tracks", "Generated", "Updated"]
        )
        self.runs_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.runs_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.runs_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.runs_table.setAlternatingRowColors(True)
        self.runs_table.verticalHeader().setVisible(False)
        self.runs_table.setMinimumHeight(100)
        self.runs_table.setMaximumHeight(150)
        header = self.runs_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)

        runs_action_row = QHBoxLayout()
        runs_action_row.setSpacing(8)
        self.run_mode_label = QLabel("Mode: Creating new playlist folder")
        self.run_mode_label.setWordWrap(True)
        self.append_run_button = QPushButton("Append to Selected Run")
        self.append_run_button.setToolTip(
            "Append newly generated playlists to the selected past run's folder"
        )
        self.append_run_button.setEnabled(False)
        self.new_run_button = QPushButton("New Run")
        self.new_run_button.setToolTip("Switch back to creating a new playlist run")
        self.new_run_button.setEnabled(False)
        runs_action_row.addWidget(self.run_mode_label, stretch=1)
        runs_action_row.addWidget(self.append_run_button)
        runs_action_row.addWidget(self.new_run_button)

        runs_layout.addWidget(self.runs_table)
        runs_layout.addLayout(runs_action_row)

        self.settings_group = QGroupBox("Playlist Settings")
        self.settings_group.setMinimumHeight(330)
        self.settings_group.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.MinimumExpanding,
        )
        form = QFormLayout(self.settings_group)
        form.setContentsMargins(14, 16, 14, 14)
        form.setVerticalSpacing(12)
        form.setHorizontalSpacing(14)
        form.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)

        self.selected_grouping_label = QLabel("None selected")
        self.selected_grouping_label.setWordWrap(False)
        self.selected_grouping_label.setMinimumHeight(24)
        self.selected_grouping_label.setSizePolicy(
            QSizePolicy.Policy.MinimumExpanding,
            QSizePolicy.Policy.Preferred,
        )
        self.selected_grouping_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        selected_font = self.selected_grouping_label.font()
        selected_font.setBold(True)
        self.selected_grouping_label.setFont(selected_font)

        self.playlist_count_spin = QSpinBox()
        self.playlist_count_spin.setRange(1, 999)
        self.playlist_count_spin.setValue(3)
        self.playlist_count_spin.setMinimumHeight(28)

        self.folder_name_input = QLineEdit("Temp Playlists")
        self.folder_name_input.setPlaceholderText("e.g. Temp Playlists")
        self.folder_name_input.setClearButtonEnabled(True)
        self.folder_name_input.setMinimumHeight(28)

        self.prefix_input = QLineEdit()
        self.prefix_input.setPlaceholderText("e.g. Workout (produces Workout-1, Workout-2...)")
        self.prefix_input.setClearButtonEnabled(True)
        self.prefix_input.setMinimumHeight(28)

        self.shuffle_checkbox = QCheckBox("Shuffle tracks randomly before splitting")
        self.shuffle_checkbox.setChecked(True)
        self.shuffle_checkbox.setMinimumHeight(24)

        self.zero_pad_checkbox = QCheckBox("Zero-pad playlist numbers (e.g. prefix-01)")
        self.zero_pad_checkbox.setChecked(False)
        self.zero_pad_checkbox.setMinimumHeight(24)

        new_tracks_row = QHBoxLayout()
        new_tracks_row.setContentsMargins(0, 0, 0, 0)
        new_tracks_row.setSpacing(8)
        self.only_new_tracks_checkbox = QCheckBox(
            "Only use newly added songs (skip previously generated)"
        )
        self.only_new_tracks_checkbox.setChecked(False)
        self.only_new_tracks_checkbox.setMinimumHeight(24)
        self.reset_history_button = QPushButton("Reset History")
        self.reset_history_button.setToolTip(
            "Forget previously generated tracks for the selected grouping"
        )
        self.reset_history_button.setEnabled(False)
        new_tracks_row.addWidget(self.only_new_tracks_checkbox, stretch=1)
        new_tracks_row.addWidget(self.reset_history_button)

        self.folder_behavior_combo = QComboBox()
        self.folder_behavior_combo.setMinimumHeight(28)
        for behavior in ExistingFolderBehavior:
            self.folder_behavior_combo.addItem(behavior.label, behavior)

        form.addRow("Selected Grouping:", self.selected_grouping_label)
        form.addRow("Number of Playlists:", self.playlist_count_spin)
        form.addRow("Temporary Folder:", self.folder_name_input)
        form.addRow("Playlist Prefix:", self.prefix_input)
        form.addRow("", self.shuffle_checkbox)
        form.addRow("", self.zero_pad_checkbox)
        form.addRow("", new_tracks_row)
        form.addRow("If Folder Exists:", self.folder_behavior_combo)

        preview_group = QGroupBox("Preview")
        preview_layout = QVBoxLayout(preview_group)
        preview_layout.setSpacing(6)

        self.preview_text = QPlainTextEdit()
        self.preview_text.setReadOnly(True)
        self.preview_text.setMinimumHeight(120)
        preview_layout.addWidget(self.preview_text)

        self.validation_label = QLabel("")
        self.validation_label.setWordWrap(True)
        preview_layout.addWidget(self.validation_label)

        right_layout.addWidget(self.runs_group)
        right_layout.addWidget(self.settings_group)
        right_layout.addWidget(preview_group, stretch=1)

        right_scroll = QScrollArea()
        right_scroll.setWidgetResizable(True)
        right_scroll.setFrameShape(QFrame.Shape.NoFrame)
        right_scroll.setWidget(right_container)

        splitter.addWidget(left_group)
        splitter.addWidget(right_scroll)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 5)
        splitter.setSizes([320, 840])
        playlists_tab_layout.addWidget(splitter, stretch=1)

        # Bottom progress & action row
        footer_layout = QHBoxLayout()
        footer_layout.setSpacing(12)

        progress_col = QVBoxLayout()
        progress_col.setSpacing(4)
        self.status_label = QLabel("Ready.")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(10)
        progress_col.addWidget(self.status_label)
        progress_col.addWidget(self.progress_bar)

        self.create_button = QPushButton("Create Playlists")
        self.create_button.setMinimumWidth(160)
        self.create_button.setMinimumHeight(36)
        self.create_button.setDefault(True)

        footer_layout.addLayout(progress_col, stretch=1)
        footer_layout.addWidget(self.create_button, alignment=Qt.AlignmentFlag.AlignVCenter)
        playlists_tab_layout.addLayout(footer_layout)

        self.tabs.addTab(playlists_tab, "Grouping Playlists")

        # Tab 2: Deduplicate Library
        self.dedupe_tab = DeduplicateTab(self._client, parent=self.tabs)
        self.tabs.addTab(self.dedupe_tab, "Deduplicate Library")

        root_layout.addWidget(self.tabs, stretch=1)

        self._refresh_shortcut = QShortcut(QKeySequence("Ctrl+R"), self)
        self._refresh_shortcut.activated.connect(self.refresh_groupings)

    def _install_help_menu_items(self) -> None:
        """Populate the Help menu with contextual and per-feature help guide actions."""
        help_menu = None
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu.title().replace("&", "") == "Help":
                help_menu = menu
                break
        if help_menu is None:
            help_menu = self.menuBar().addMenu("&Help")

        self.help_menu = help_menu

        self._help_action = QAction(f"{self.app_metadata.name} Help", self)
        self._help_action.setShortcut(QKeySequence.StandardKey.HelpContents)
        self._help_action.triggered.connect(lambda: self.show_help_dialog())

        self._overview_help_action = QAction("Overview & Quick Start", self)
        self._overview_help_action.triggered.connect(
            lambda: self.show_help_dialog(HelpSection.OVERVIEW)
        )

        self._grouping_help_action = QAction("Grouping Playlists Guide", self)
        self._grouping_help_action.triggered.connect(
            lambda: self.show_help_dialog(HelpSection.GROUPING_PLAYLISTS)
        )

        self._dedupe_help_action = QAction("Deduplicate Library Guide", self)
        self._dedupe_help_action.triggered.connect(
            lambda: self.show_help_dialog(HelpSection.DEDUPLICATE_LIBRARY)
        )

        help_menu.insertAction(self._about_action, self._help_action)
        help_menu.insertSeparator(self._about_action)
        help_menu.insertAction(self._about_action, self._overview_help_action)
        help_menu.insertAction(self._about_action, self._grouping_help_action)
        help_menu.insertAction(self._about_action, self._dedupe_help_action)
        help_menu.insertSeparator(self._about_action)

    def _connect_signals(self) -> None:
        self.refresh_button.clicked.connect(self.refresh_groupings)
        self.help_button.clicked.connect(lambda: self.show_help_dialog())
        self.about_button.clicked.connect(self.show_about_dialog)
        self.dedupe_tab.help_requested.connect(
            lambda: self.show_help_dialog(HelpSection.DEDUPLICATE_LIBRARY)
        )
        self.filter_input.textChanged.connect(self._populate_groupings_list)
        self.groupings_list.currentItemChanged.connect(self._on_grouping_selected)
        self.runs_table.itemSelectionChanged.connect(self._update_run_buttons)
        self.runs_table.cellDoubleClicked.connect(self._on_run_double_clicked)
        self.append_run_button.clicked.connect(self.activate_selected_run_for_append)
        self.new_run_button.clicked.connect(self.clear_append_target)
        self.playlist_count_spin.valueChanged.connect(self._update_preview_and_state)
        self.folder_name_input.textChanged.connect(self._update_preview_and_state)
        self.prefix_input.textEdited.connect(self._on_prefix_edited)
        self.prefix_input.textChanged.connect(self._update_preview_and_state)
        self.shuffle_checkbox.toggled.connect(self._update_preview_and_state)
        self.zero_pad_checkbox.toggled.connect(self._update_preview_and_state)
        self.only_new_tracks_checkbox.toggled.connect(self._update_preview_and_state)
        self.reset_history_button.clicked.connect(self.reset_selected_grouping_history)
        self.folder_behavior_combo.currentIndexChanged.connect(self._update_preview_and_state)
        self.create_button.clicked.connect(self.start_playlist_generation)

    def create_about_dialog(self) -> AboutDialog:
        """Build the standardized CompanyB About dialog for this application."""
        return AboutDialog(self.app_metadata, parent=self)

    def show_about_dialog(self) -> None:
        """Display the modal CompanyB About dialog."""
        dialog = self.create_about_dialog()
        dialog.exec()

    def _active_help_section(self) -> HelpSection:
        """Return the HelpSection matching the currently selected main tab."""
        if self.tabs.currentWidget() is self.dedupe_tab:
            return HelpSection.DEDUPLICATE_LIBRARY
        return HelpSection.GROUPING_PLAYLISTS

    def create_help_dialog(self, section: HelpSection | None = None) -> HelpDialog:
        """Build the tabbed Help dialog opened to `section` (or the active tab's guide)."""
        target_section = self._active_help_section() if section is None else section
        return HelpDialog(self.app_metadata, initial_section=target_section, parent=self)

    def show_help_dialog(self, section: HelpSection | None = None) -> None:
        """Display the modal Help dialog."""
        dialog = self.create_help_dialog(section)
        dialog.exec()

    def _is_busy(self) -> bool:
        fetch_running = self._fetch_worker is not None and self._fetch_worker.isRunning()
        create_running = self._create_worker is not None and self._create_worker.isRunning()
        return fetch_running or create_running

    def _set_controls_enabled(self, enabled: bool) -> None:
        self.refresh_button.setEnabled(enabled)
        self.filter_input.setEnabled(enabled)
        self.groupings_list.setEnabled(enabled)
        self.runs_table.setEnabled(enabled)
        self.playlist_count_spin.setEnabled(enabled)
        self.folder_name_input.setEnabled(enabled and self._append_target_run is None)
        self.prefix_input.setEnabled(enabled)
        self.shuffle_checkbox.setEnabled(enabled)
        self.zero_pad_checkbox.setEnabled(enabled)
        self.only_new_tracks_checkbox.setEnabled(enabled)
        self.folder_behavior_combo.setEnabled(enabled and self._append_target_run is None)
        if not enabled:
            self.create_button.setEnabled(False)
            self.reset_history_button.setEnabled(False)
            self.append_run_button.setEnabled(False)
            self.new_run_button.setEnabled(False)
        else:
            self._update_run_buttons()
            self._update_preview_and_state()

    def set_groupings(self, groupings: list[GroupingSummary]) -> None:
        """Populate the groupings list from fetched GroupingSummary items."""
        previously_selected = (
            self._selected_grouping.name if self._selected_grouping is not None else None
        )
        self._all_groupings = list(groupings)
        self._populate_groupings_list(select_name=previously_selected)

        total_tracks = sum(item.track_count for item in self._all_groupings)
        if not self._all_groupings:
            self.groupings_summary_label.setText(
                f"No non-empty groupings found in {self._client.app_name}."
            )
        else:
            self.groupings_summary_label.setText(
                f"{len(self._all_groupings)} groupings ({total_tracks} tagged tracks)"
            )

    def _used_ids_for(self, grouping_name: str) -> frozenset[str]:
        return self._client.history.get_used_track_ids(grouping_name)

    def _format_grouping_row(self, summary: GroupingSummary) -> str:
        track_word = "track" if summary.track_count == 1 else "tracks"
        used_ids = self._used_ids_for(summary.name)
        if used_ids:
            new_count = summary.count_new_tracks(used_ids)
            return f"{summary.name}  ({summary.track_count} {track_word}, {new_count} new)"
        return f"{summary.name}  ({summary.track_count} {track_word})"

    def _update_selected_grouping_label(self) -> None:
        if self._selected_grouping is None:
            self.selected_grouping_label.setText("None selected")
            self.selected_grouping_label.setToolTip("")
            return
        summary = self._selected_grouping
        track_word = "track" if summary.track_count == 1 else "tracks"
        used_ids = self._used_ids_for(summary.name)
        if used_ids:
            new_count = summary.count_new_tracks(used_ids)
            used_count = summary.count_used_tracks(used_ids)
            text = (
                f"{summary.name} ({summary.track_count} {track_word} — "
                f"{new_count} new, {used_count} previously used)"
            )
        else:
            text = f"{summary.name} ({summary.track_count} {track_word})"
        self.selected_grouping_label.setText(text)
        self.selected_grouping_label.setToolTip(text)

    def _populate_groupings_list(self, _text: str = "", *, select_name: str | None = None) -> None:
        query = self.filter_input.text().strip().casefold()
        current_name = (
            select_name
            if select_name is not None
            else (self._selected_grouping.name if self._selected_grouping is not None else None)
        )

        self.groupings_list.blockSignals(True)
        self.groupings_list.clear()
        matched_row = -1
        for summary in self._all_groupings:
            if query and query not in summary.name.casefold():
                continue
            item = QListWidgetItem(self._format_grouping_row(summary))
            item.setData(Qt.ItemDataRole.UserRole, summary)
            self.groupings_list.addItem(item)
            if current_name is not None and summary.name == current_name:
                matched_row = self.groupings_list.count() - 1
        self.groupings_list.blockSignals(False)

        if matched_row >= 0:
            self.groupings_list.setCurrentRow(matched_row)
            self._on_grouping_selected(self.groupings_list.currentItem(), None)
        elif self.groupings_list.count() > 0:
            self.groupings_list.setCurrentRow(0)
            self._on_grouping_selected(self.groupings_list.currentItem(), None)
        else:
            self._on_grouping_selected(None, None)

    def _populate_runs_table(self) -> None:
        self.runs_table.setRowCount(0)
        if self._selected_grouping is None:
            self.runs_group.setTitle("Past Runs")
            self._update_run_buttons()
            return

        grouping_name = self._selected_grouping.name
        runs = self._client.history.get_runs_for_grouping(grouping_name)
        self.runs_group.setTitle(f"Past Runs for '{grouping_name}' ({len(runs)})")

        selected_row = -1
        for row_idx, run in enumerate(runs):
            self.runs_table.insertRow(row_idx)
            folder_item = QTableWidgetItem(run.folder_name)
            folder_item.setData(Qt.ItemDataRole.UserRole, run)
            prefix_item = QTableWidgetItem(run.prefix)
            playlists_item = QTableWidgetItem(str(run.playlist_count))
            tracks_item = QTableWidgetItem(str(run.track_count))
            created_item = QTableWidgetItem(format_local_timestamp(run.created_at))
            updated_item = QTableWidgetItem(format_local_timestamp(run.updated_at))

            playlists_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            tracks_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            self.runs_table.setItem(row_idx, 0, folder_item)
            self.runs_table.setItem(row_idx, 1, prefix_item)
            self.runs_table.setItem(row_idx, 2, playlists_item)
            self.runs_table.setItem(row_idx, 3, tracks_item)
            self.runs_table.setItem(row_idx, 4, created_item)
            self.runs_table.setItem(row_idx, 5, updated_item)

            if self._append_target_run is not None and run.run_id == self._append_target_run.run_id:
                selected_row = row_idx

        if selected_row >= 0:
            self.runs_table.selectRow(selected_row)
        self._update_run_buttons()

    def _selected_table_run(self) -> PlaylistRun | None:
        row = self.runs_table.currentRow()
        if row < 0:
            return None
        item = self.runs_table.item(row, 0)
        if item is None:
            return None
        run = item.data(Qt.ItemDataRole.UserRole)
        return run if isinstance(run, PlaylistRun) else None

    def _update_run_buttons(self) -> None:
        busy = self._is_busy()
        has_selection = self._selected_table_run() is not None
        self.append_run_button.setEnabled(has_selection and not busy)
        self.new_run_button.setEnabled(self._append_target_run is not None and not busy)

        if self._append_target_run is not None:
            created = format_local_timestamp(self._append_target_run.created_at)
            updated = format_local_timestamp(self._append_target_run.updated_at)
            self.run_mode_label.setText(
                f"Mode: Appending to '{self._append_target_run.folder_name}' "
                f"(Generated {created}, Updated {updated})"
            )
            self.create_button.setText("Append Playlists")
        else:
            self.run_mode_label.setText("Mode: Creating new playlist folder")
            self.create_button.setText("Create Playlists")

    def _on_run_double_clicked(self, _row: int, _column: int) -> None:
        self.activate_selected_run_for_append()

    def activate_selected_run_for_append(self) -> None:
        """Select the highlighted past run as the target folder to append to."""
        run = self._selected_table_run()
        if run is None or self._is_busy():
            return
        self.select_run_for_append(run)

    def select_run_for_append(self, run: PlaylistRun) -> None:
        """Configure the form to append new playlists to an existing past run."""
        self._append_target_run = run
        self.folder_name_input.setText(run.folder_name)
        self.folder_name_input.setEnabled(False)

        append_idx = self.folder_behavior_combo.findData(ExistingFolderBehavior.REUSE_AND_APPEND)
        if append_idx >= 0:
            self.folder_behavior_combo.setCurrentIndex(append_idx)
        self.folder_behavior_combo.setEnabled(False)

        self.prefix_input.setText(run.prefix)
        self._prefix_edited_manually = False
        self.zero_pad_checkbox.setChecked(run.zero_pad)
        self.only_new_tracks_checkbox.setChecked(True)

        self._update_run_buttons()
        self._update_preview_and_state()

    def clear_append_target(self) -> None:
        """Exit append mode and return to creating a new playlist run."""
        self._append_target_run = None
        if not self._is_busy():
            self.folder_name_input.setEnabled(True)
            self.folder_behavior_combo.setEnabled(True)
        self._update_run_buttons()
        self._update_preview_and_state()

    def _on_grouping_selected(
        self,
        current: QListWidgetItem | None,
        _previous: QListWidgetItem | None,
    ) -> None:
        previous_name = (
            self._selected_grouping.name if self._selected_grouping is not None else None
        )
        if current is None:
            self._selected_grouping = None
        else:
            summary: GroupingSummary = current.data(Qt.ItemDataRole.UserRole)
            self._selected_grouping = summary
            if not self._prefix_edited_manually or not self.prefix_input.text().strip():
                self.prefix_input.setText(summary.name)
                self._prefix_edited_manually = False

        new_name = self._selected_grouping.name if self._selected_grouping is not None else None
        if self._append_target_run is not None and (
            new_name is None or self._append_target_run.grouping != new_name
        ):
            self._append_target_run = None
            if not self._is_busy():
                self.folder_name_input.setEnabled(True)
                self.folder_behavior_combo.setEnabled(True)
        elif previous_name != new_name:
            self._update_run_buttons()

        self._update_selected_grouping_label()
        self._populate_runs_table()
        self._update_preview_and_state()

    def _on_prefix_edited(self, text: str) -> None:
        self._prefix_edited_manually = bool(text.strip())

    def build_request(self) -> GenerationRequest:
        """Assemble a GenerationRequest from the current UI field values."""
        grouping_name = self._selected_grouping.name if self._selected_grouping is not None else ""
        behavior = self.folder_behavior_combo.currentData()
        if not isinstance(behavior, ExistingFolderBehavior):
            behavior = ExistingFolderBehavior.REUSE_AND_CLEAR

        append_run = self._append_target_run
        if append_run is not None and append_run.grouping == grouping_name:
            folder_name = append_run.folder_name
            behavior = ExistingFolderBehavior.REUSE_AND_APPEND
            append_id: str | None = append_run.run_id
        else:
            folder_name = self.folder_name_input.text().strip()
            append_id = None

        return GenerationRequest(
            grouping=grouping_name,
            playlist_count=self.playlist_count_spin.value(),
            folder_name=folder_name,
            prefix=self.prefix_input.text().strip(),
            shuffle=self.shuffle_checkbox.isChecked(),
            zero_pad=self.zero_pad_checkbox.isChecked(),
            only_new_tracks=self.only_new_tracks_checkbox.isChecked(),
            existing_folder_behavior=behavior,
            append_to_run_id=append_id,
        )

    def _available_tracks_for_request(self, request: GenerationRequest) -> int | None:
        if self._selected_grouping is None:
            return None
        if request.only_new_tracks:
            used_ids = self._used_ids_for(self._selected_grouping.name)
            return self._selected_grouping.count_new_tracks(used_ids)
        return self._selected_grouping.track_count

    def _update_preview_and_state(self) -> None:
        request = self.build_request()
        available_tracks = self._available_tracks_for_request(request)
        has_history = self._selected_grouping is not None and bool(
            self._used_ids_for(self._selected_grouping.name)
        )
        self.reset_history_button.setEnabled(has_history and not self._is_busy())

        errors = validate_request(request, available_tracks=available_tracks)

        if errors:
            self.validation_label.setText(" • ".join(errors))
            self.preview_text.setPlainText(
                "Select a grouping and enter a folder name and playlist prefix "
                "to preview playlists."
            )
            self.create_button.setEnabled(False)
            return

        assert available_tracks is not None
        assert self._selected_grouping is not None
        start_index = (
            next_playlist_index(self._append_target_run.playlist_names, request.prefix)
            if self._append_target_run is not None
            else 1
        )
        planned = preview_distribution(
            available_tracks,
            request.playlist_count,
            request.prefix,
            zero_pad=request.zero_pad,
            start_index=start_index,
        )

        order_desc = "shuffled randomly" if request.shuffle else "in library order"
        if request.only_new_tracks:
            track_desc = (
                f"{available_tracks} newly added of {self._selected_grouping.track_count} total, "
                f"{order_desc}"
            )
        else:
            track_desc = f"{available_tracks} tracks, {order_desc}"

        if self._append_target_run is not None:
            lines = [
                f"Mode: Append to past run folder '{request.folder_name}' "
                f"({self._append_target_run.playlist_count} existing playlists, "
                f"starting at #{start_index})",
                f"Grouping: {request.grouping} ({track_desc})",
                "",
            ]
        else:
            lines = [
                f"Folder: {request.folder_name}",
                f"Grouping: {request.grouping} ({track_desc})",
                "",
            ]
        for name, count in planned[:MAX_PREVIEW_ROWS]:
            track_word = "track" if count == 1 else "tracks"
            lines.append(f"  - {name} ({count} {track_word})")
        if len(planned) > MAX_PREVIEW_ROWS:
            remaining = len(planned) - MAX_PREVIEW_ROWS
            lines.append(f"  ... and {remaining} more playlists")

        self.preview_text.setPlainText("\n".join(lines))

        if request.playlist_count > available_tracks:
            empty_count = request.playlist_count - available_tracks
            self.validation_label.setText(
                f"Note: {request.playlist_count} playlists requested for {available_tracks} tracks "
                f"({empty_count} playlist(s) will be empty)."
            )
        else:
            self.validation_label.setText("")

        self.create_button.setEnabled(not self._is_busy())

    def refresh_groupings(self) -> None:
        """Start loading groupings asynchronously from Apple Music / iTunes."""
        if self._is_busy():
            return

        self._set_controls_enabled(False)
        self.status_label.setText(f"Loading groupings from {self._client.app_name}...")
        self.progress_bar.setRange(0, 0)

        worker = FetchGroupingsWorker(self._client, parent=self)
        worker.groupings_loaded.connect(self._on_groupings_loaded)
        worker.error_occurred.connect(self._on_fetch_error)
        worker.finished.connect(self._on_fetch_finished)
        self._fetch_worker = worker
        worker.start()

    def _on_groupings_loaded(self, groupings: list[GroupingSummary]) -> None:
        self.set_groupings(groupings)
        self.status_label.setText(
            f"Loaded {len(groupings)} groupings from {self._client.app_name}."
        )

    def _on_fetch_error(self, message: str) -> None:
        self.status_label.setText("Failed to load groupings.")
        QMessageBox.critical(self, "Could Not Load Groupings", message)

    def _on_fetch_finished(self) -> None:
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        if self._fetch_worker is not None:
            self._fetch_worker.deleteLater()
            self._fetch_worker = None
        self._set_controls_enabled(True)

    def reset_selected_grouping_history(self) -> None:
        """Clear saved generation history for the currently selected grouping."""
        if self._selected_grouping is None or self._is_busy():
            return

        grouping_name = self._selected_grouping.name
        reply = QMessageBox.question(
            self,
            "Reset Grouping History",
            f"Forget previously generated tracks for '{grouping_name}' so all tracks "
            "are treated as new on the next run?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self._client.history.clear_grouping(grouping_name)
        self.clear_append_target()
        self._populate_groupings_list(select_name=grouping_name)
        self.status_label.setText(f"Cleared generation history for '{grouping_name}'.")

    def start_playlist_generation(self) -> None:
        """Validate inputs and start creating temporary playlists in a background thread."""
        if self._is_busy():
            return

        request = self.build_request()
        available_tracks = self._available_tracks_for_request(request)
        errors = validate_request(request, available_tracks=available_tracks)
        if errors:
            QMessageBox.warning(self, "Invalid Settings", "\n".join(errors))
            return

        self._set_controls_enabled(False)
        self.progress_bar.setRange(0, request.playlist_count + 2)
        self.progress_bar.setValue(0)
        self.status_label.setText("Starting playlist creation...")

        worker = CreatePlaylistsWorker(self._client, request, parent=self)
        worker.progress_updated.connect(self._on_generation_progress)
        worker.generation_succeeded.connect(self._on_generation_succeeded)
        worker.error_occurred.connect(self._on_generation_error)
        worker.finished.connect(self._on_generation_finished)
        self._create_worker = worker
        worker.start()

    def _on_generation_progress(self, progress: GenerationProgress) -> None:
        self.progress_bar.setRange(0, max(1, progress.total_steps))
        self.progress_bar.setValue(progress.current_step)
        self.status_label.setText(progress.message)

    def _on_generation_succeeded(self, result: GenerationResult) -> None:
        if result.run is not None and result.appended:
            self._append_target_run = result.run

        verb = "Appended" if result.appended else "Created"
        skipped_note = (
            f", {result.skipped_previous_tracks} previously used skipped"
            if result.skipped_previous_tracks > 0
            else ""
        )
        summary = (
            f"{verb} {len(result.created_playlists)} playlists "
            f"({result.total_tracks_added} tracks added{skipped_note}) "
            f"in folder '{result.folder_name}'."
        )
        self.status_label.setText(summary)
        selected_name = (
            self._selected_grouping.name if self._selected_grouping is not None else None
        )
        self._populate_groupings_list(select_name=selected_name)
        QMessageBox.information(
            self,
            "Playlists Appended" if result.appended else "Playlists Created",
            summary,
        )

    def _on_generation_error(self, message: str) -> None:
        self.status_label.setText("Playlist creation failed.")
        QMessageBox.critical(self, "Playlist Creation Failed", message)

    def _on_generation_finished(self) -> None:
        if self._create_worker is not None:
            self._create_worker.deleteLater()
            self._create_worker = None
        self._set_controls_enabled(True)
