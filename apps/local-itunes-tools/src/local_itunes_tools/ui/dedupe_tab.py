"""Deduplicate Library tab widget for finding and removing duplicate tracks."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from local_itunes_tools.dedupe import (
    count_groups_with_all_selected,
    find_duplicate_groups,
    format_bit_rate,
    format_file_size,
    format_track_duration,
)
from local_itunes_tools.models import (
    DeduplicationResult,
    DuplicateGroup,
    DuplicateMatchMode,
    GenerationProgress,
    KeepStrategy,
    Track,
)
from local_itunes_tools.music_client import MusicClient
from local_itunes_tools.ui.workers import RemoveDuplicatesWorker, ScanLibraryWorker


class DeduplicateTab(QWidget):
    """Tab widget for scanning Apple Music / iTunes for duplicates and removing them."""

    tracks_removed = Signal(object)
    help_requested = Signal()

    def __init__(self, client: MusicClient, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._client = client
        self._all_tracks: list[Track] = []
        self._has_scanned = False
        self._duplicate_groups: list[DuplicateGroup] = []
        self._selected_remove_ids: set[str] = set()
        self._scan_worker: ScanLibraryWorker | None = None
        self._remove_worker: RemoveDuplicatesWorker | None = None

        self._build_ui()
        self._connect_signals()
        self._update_action_state()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        # Controls group
        options_group = QGroupBox("Duplicate Detection Settings")
        options_layout = QVBoxLayout(options_group)
        options_layout.setSpacing(8)

        form = QFormLayout()
        form.setSpacing(8)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)

        self.match_mode_combo = QComboBox()
        for mode in DuplicateMatchMode:
            self.match_mode_combo.addItem(mode.label, mode)

        self.keep_strategy_combo = QComboBox()
        for strategy in KeepStrategy:
            self.keep_strategy_combo.addItem(strategy.label, strategy)

        filter_row = QHBoxLayout()
        filter_row.setContentsMargins(0, 0, 0, 0)
        filter_row.setSpacing(8)

        self.filter_input = QLineEdit()
        self.filter_input.setPlaceholderText(
            "Filter duplicates by track, artist, album, or grouping..."
        )
        self.filter_input.setClearButtonEnabled(True)

        self.scan_button = QPushButton("Scan Library for Duplicates")
        self.scan_button.setToolTip(
            f"Scan all tracks in {self._client.app_name} to identify duplicates"
        )

        filter_row.addWidget(self.filter_input, stretch=1)
        filter_row.addWidget(self.scan_button)

        form.addRow("Match Criteria:", self.match_mode_combo)
        form.addRow("Keep Strategy:", self.keep_strategy_combo)
        form.addRow("Search / Scan:", filter_row)
        options_layout.addLayout(form)

        layout.addWidget(options_group)

        # Duplicate groups tree
        results_group = QGroupBox("Duplicate Tracks")
        results_layout = QVBoxLayout(results_group)
        results_layout.setSpacing(8)

        self.summary_label = QLabel(
            f"Click 'Scan Library for Duplicates' to inspect your {self._client.app_name} library."
        )
        self.summary_label.setWordWrap(True)
        results_layout.addWidget(self.summary_label)

        self.duplicates_tree = QTreeWidget()
        self.duplicates_tree.setColumnCount(9)
        self.duplicates_tree.setHeaderLabels(
            [
                "Action",
                "Track",
                "Artist",
                "Album",
                "Grouping",
                "Length",
                "Bit Rate",
                "Size",
                "Plays",
            ]
        )
        self.duplicates_tree.setAlternatingRowColors(True)
        self.duplicates_tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.duplicates_tree.setRootIsDecorated(True)
        header = self.duplicates_tree.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(7, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(8, QHeaderView.ResizeMode.ResizeToContents)
        results_layout.addWidget(self.duplicates_tree, stretch=1)

        selection_row = QHBoxLayout()
        selection_row.setSpacing(8)

        self.selection_label = QLabel("0 tracks selected for removal.")
        self.selection_label.setWordWrap(True)

        self.apply_strategy_button = QPushButton("Auto-Select Duplicates")
        self.apply_strategy_button.setToolTip(
            "Reset selections using the active Keep Strategy for every duplicate group"
        )
        self.deselect_all_button = QPushButton("Deselect All")
        self.deselect_all_button.setToolTip("Uncheck all tracks marked for removal")

        self.help_button = QPushButton("Help")
        self.help_button.setToolTip("Open the Deduplicate Library help guide")

        selection_row.addWidget(self.selection_label, stretch=1)
        selection_row.addWidget(self.apply_strategy_button)
        selection_row.addWidget(self.deselect_all_button)
        selection_row.addWidget(self.help_button)
        results_layout.addLayout(selection_row)

        layout.addWidget(results_group, stretch=1)

        # Footer progress & remove button
        footer_layout = QHBoxLayout()
        footer_layout.setSpacing(12)

        progress_col = QVBoxLayout()
        progress_col.setSpacing(4)
        self.status_label = QLabel("Ready to scan library.")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(10)
        progress_col.addWidget(self.status_label)
        progress_col.addWidget(self.progress_bar)

        self.remove_button = QPushButton("Remove Selected Duplicates")
        self.remove_button.setMinimumWidth(200)
        self.remove_button.setMinimumHeight(36)

        footer_layout.addLayout(progress_col, stretch=1)
        footer_layout.addWidget(self.remove_button, alignment=Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(footer_layout)

    def _connect_signals(self) -> None:
        self.scan_button.clicked.connect(self.scan_library)
        self.match_mode_combo.currentIndexChanged.connect(self._recompute_duplicates)
        self.keep_strategy_combo.currentIndexChanged.connect(self._recompute_duplicates)
        self.filter_input.textChanged.connect(self._populate_tree)
        self.duplicates_tree.itemChanged.connect(self._on_tree_item_changed)
        self.apply_strategy_button.clicked.connect(self.apply_keep_strategy)
        self.deselect_all_button.clicked.connect(self.deselect_all)
        self.help_button.clicked.connect(self.help_requested.emit)
        self.remove_button.clicked.connect(self.remove_selected_duplicates)

    def is_busy(self) -> bool:
        """Return True while a library scan or duplicate removal worker is running."""
        scan_running = self._scan_worker is not None and self._scan_worker.isRunning()
        remove_running = self._remove_worker is not None and self._remove_worker.isRunning()
        return scan_running or remove_running

    def current_match_mode(self) -> DuplicateMatchMode:
        """Return the active DuplicateMatchMode from the UI."""
        data = self.match_mode_combo.currentData()
        return (
            data if isinstance(data, DuplicateMatchMode) else DuplicateMatchMode.NAME_ARTIST_ALBUM
        )

    def current_keep_strategy(self) -> KeepStrategy:
        """Return the active KeepStrategy from the UI."""
        data = self.keep_strategy_combo.currentData()
        return data if isinstance(data, KeepStrategy) else KeepStrategy.HIGHEST_QUALITY

    @property
    def duplicate_groups(self) -> list[DuplicateGroup]:
        """Current list of identified duplicate groups."""
        return list(self._duplicate_groups)

    def selected_track_ids(self) -> list[str]:
        """Return persistent IDs of all tracks currently checked for removal in display order."""
        ordered: list[str] = []
        for group in self._duplicate_groups:
            for track in group.tracks:
                if track.persistent_id in self._selected_remove_ids:
                    ordered.append(track.persistent_id)
        return ordered

    def _set_controls_enabled(self, enabled: bool) -> None:
        self.match_mode_combo.setEnabled(enabled)
        self.keep_strategy_combo.setEnabled(enabled)
        self.filter_input.setEnabled(enabled)
        self.scan_button.setEnabled(enabled)
        self.duplicates_tree.setEnabled(enabled)
        if not enabled:
            self.apply_strategy_button.setEnabled(False)
            self.deselect_all_button.setEnabled(False)
            self.remove_button.setEnabled(False)
        else:
            self._update_action_state()

    def set_library_tracks(self, tracks: list[Track]) -> None:
        """Load scanned library tracks and compute duplicate groups."""
        self._all_tracks = list(tracks)
        self._has_scanned = True
        self._recompute_duplicates()

    def _recompute_duplicates(self) -> None:
        if not self._has_scanned:
            self._update_action_state()
            return

        self._duplicate_groups = find_duplicate_groups(
            self._all_tracks,
            match_mode=self.current_match_mode(),
            keep_strategy=self.current_keep_strategy(),
        )
        self._selected_remove_ids = {
            tid for group in self._duplicate_groups for tid in group.removable_track_ids
        }
        self._update_summary_label()
        self._populate_tree()
        self._update_action_state()

    def _update_summary_label(self) -> None:
        if not self._has_scanned:
            self.summary_label.setText(
                f"Click 'Scan Library for Duplicates' to inspect your "
                f"{self._client.app_name} library."
            )
            return

        total_scanned = len(self._all_tracks)
        if not self._duplicate_groups:
            self.summary_label.setText(
                f"No duplicates found across {total_scanned} library track(s)."
            )
            return

        removable_total = sum(len(group.removable_track_ids) for group in self._duplicate_groups)
        group_word = "group" if len(self._duplicate_groups) == 1 else "groups"
        copy_word = "copy" if removable_total == 1 else "copies"
        self.summary_label.setText(
            f"Found {len(self._duplicate_groups)} duplicate {group_word} "
            f"({removable_total} removable {copy_word} across {total_scanned} library tracks)."
        )

    def _group_matches_filter(self, group: DuplicateGroup, query: str) -> bool:
        if not query:
            return True
        if query in group.label.casefold():
            return True
        return any(
            query in track.name.casefold()
            or query in track.artist.casefold()
            or query in track.album.casefold()
            or query in track.grouping.casefold()
            for track in group.tracks
        )

    def _format_group_header(self, group: DuplicateGroup) -> str:
        selected_in_group = sum(
            1 for track in group.tracks if track.persistent_id in self._selected_remove_ids
        )
        return (
            f"{group.label}  [{len(group.tracks)} copies — {selected_in_group} marked for removal]"
        )

    def _populate_tree(self, _text: str = "") -> None:
        query = self.filter_input.text().strip().casefold()
        self.duplicates_tree.blockSignals(True)
        self.duplicates_tree.clear()

        for group in self._duplicate_groups:
            if not self._group_matches_filter(group, query):
                continue

            parent_item = QTreeWidgetItem(self.duplicates_tree)
            parent_item.setText(0, f"{len(group.tracks)} copies")
            parent_item.setText(1, self._format_group_header(group))
            distinct_groupings = list(
                dict.fromkeys(
                    track.grouping.strip() for track in group.tracks if track.grouping.strip()
                )
            )
            parent_item.setText(4, ", ".join(distinct_groupings) if distinct_groupings else "—")
            parent_item.setData(0, Qt.ItemDataRole.UserRole, group)
            parent_font = parent_item.font(1)
            parent_font.setBold(True)
            parent_item.setFont(1, parent_font)
            parent_item.setFirstColumnSpanned(False)

            for track in group.tracks:
                is_selected = track.persistent_id in self._selected_remove_ids
                child = QTreeWidgetItem(parent_item)
                child.setFlags(child.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                child.setCheckState(
                    0,
                    Qt.CheckState.Checked if is_selected else Qt.CheckState.Unchecked,
                )
                child.setText(0, "Remove" if is_selected else "Keep")
                child.setData(0, Qt.ItemDataRole.UserRole, track.persistent_id)
                child.setText(1, track.name or "(Untitled)")
                child.setText(2, track.artist or "—")
                child.setText(3, track.album or "—")
                child.setText(4, track.grouping.strip() or "—")
                child.setText(5, format_track_duration(track.duration_seconds))
                child.setText(6, format_bit_rate(track.bit_rate_kbps))
                child.setText(7, format_file_size(track.size_bytes))
                child.setText(8, str(track.played_count))

            parent_item.setExpanded(True)

        self.duplicates_tree.blockSignals(False)

    def _on_tree_item_changed(self, item: QTreeWidgetItem, column: int) -> None:
        if column != 0:
            return
        track_id = item.data(0, Qt.ItemDataRole.UserRole)
        if not isinstance(track_id, str) or not track_id:
            return

        checked = item.checkState(0) == Qt.CheckState.Checked
        if checked:
            self._selected_remove_ids.add(track_id)
        else:
            self._selected_remove_ids.discard(track_id)

        self.duplicates_tree.blockSignals(True)
        item.setText(0, "Remove" if checked else "Keep")
        parent_item = item.parent()
        if parent_item is not None:
            group = parent_item.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(group, DuplicateGroup):
                parent_item.setText(1, self._format_group_header(group))
        self.duplicates_tree.blockSignals(False)
        self._update_action_state()

    def apply_keep_strategy(self) -> None:
        """Reset all checkmarks to remove every duplicate except the recommended kept copy."""
        if not self._duplicate_groups or self.is_busy():
            return
        self._selected_remove_ids = {
            tid for group in self._duplicate_groups for tid in group.removable_track_ids
        }
        self._populate_tree()
        self._update_action_state()

    def deselect_all(self) -> None:
        """Uncheck all tracks marked for removal."""
        if self.is_busy():
            return
        self._selected_remove_ids.clear()
        self._populate_tree()
        self._update_action_state()

    def _update_action_state(self) -> None:
        busy = self.is_busy()
        selected_count = len(self._selected_remove_ids)
        has_groups = bool(self._duplicate_groups)
        all_selected_groups = count_groups_with_all_selected(
            self._duplicate_groups,
            self._selected_remove_ids,
        )

        track_word = "track" if selected_count == 1 else "tracks"
        if all_selected_groups > 0:
            group_word = "group" if all_selected_groups == 1 else "groups"
            self.selection_label.setText(
                f"{selected_count} {track_word} selected for removal — "
                f"Warning: all copies selected in {all_selected_groups} {group_word}!"
            )
        else:
            self.selection_label.setText(f"{selected_count} {track_word} selected for removal.")

        self.apply_strategy_button.setEnabled(has_groups and not busy)
        self.deselect_all_button.setEnabled(selected_count > 0 and not busy)
        self.remove_button.setEnabled(selected_count > 0 and not busy)

    def scan_library(self) -> None:
        """Scan all tracks in Apple Music / iTunes in a background thread."""
        if self.is_busy():
            return

        self._set_controls_enabled(False)
        self.status_label.setText(f"Scanning tracks in {self._client.app_name}...")
        self.progress_bar.setRange(0, 0)

        worker = ScanLibraryWorker(self._client, parent=self)
        worker.progress_updated.connect(self._on_scan_progress)
        worker.tracks_loaded.connect(self._on_scan_loaded)
        worker.error_occurred.connect(self._on_scan_error)
        worker.finished.connect(self._on_scan_finished)
        self._scan_worker = worker
        worker.start()

    def _on_scan_progress(self, progress: GenerationProgress) -> None:
        self.progress_bar.setRange(0, max(1, progress.total_steps))
        self.progress_bar.setValue(progress.current_step)
        self.status_label.setText(progress.message)

    def _on_scan_loaded(self, tracks: list[Track]) -> None:
        self.set_library_tracks(tracks)
        group_count = len(self._duplicate_groups)
        self.status_label.setText(
            f"Scanned {len(tracks)} tracks from {self._client.app_name} "
            f"({group_count} duplicate group(s) found)."
        )

    def _on_scan_error(self, message: str) -> None:
        self.status_label.setText("Library scan failed.")
        QMessageBox.critical(self, "Could Not Scan Library", message)

    def _on_scan_finished(self) -> None:
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        if self._scan_worker is not None:
            self._scan_worker.deleteLater()
            self._scan_worker = None
        self._set_controls_enabled(True)

    def remove_selected_duplicates(self) -> None:
        """Confirm with the user and remove all checked duplicate tracks."""
        if self.is_busy():
            return

        track_ids = self.selected_track_ids()
        if not track_ids:
            QMessageBox.warning(
                self,
                "No Tracks Selected",
                "Select at least one duplicate track to remove.",
            )
            return

        all_selected_groups = count_groups_with_all_selected(
            self._duplicate_groups,
            self._selected_remove_ids,
        )
        track_word = "track" if len(track_ids) == 1 else "tracks"
        prompt = (
            f"Remove {len(track_ids)} selected duplicate {track_word} from your "
            f"{self._client.app_name} library?"
        )
        if all_selected_groups > 0:
            group_word = "group" if all_selected_groups == 1 else "groups"
            prompt += (
                f"\n\nWarning: In {all_selected_groups} duplicate {group_word}, ALL copies "
                "of the track are selected for removal and no copy will remain."
            )

        reply = QMessageBox.question(
            self,
            "Confirm Duplicate Removal",
            prompt,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self._set_controls_enabled(False)
        self.progress_bar.setRange(0, 1)
        self.progress_bar.setValue(0)
        self.status_label.setText(f"Removing {len(track_ids)} duplicate {track_word}...")

        worker = RemoveDuplicatesWorker(self._client, track_ids, parent=self)
        worker.progress_updated.connect(self._on_removal_progress)
        worker.removal_succeeded.connect(self._on_removal_succeeded)
        worker.error_occurred.connect(self._on_removal_error)
        worker.finished.connect(self._on_removal_finished)
        self._remove_worker = worker
        worker.start()

    def _on_removal_progress(self, progress: GenerationProgress) -> None:
        self.progress_bar.setRange(0, max(1, progress.total_steps))
        self.progress_bar.setValue(progress.current_step)
        self.status_label.setText(progress.message)

    def _on_removal_succeeded(self, result: DeduplicationResult) -> None:
        removed_set = set(result.removed_track_ids)
        if removed_set:
            self._all_tracks = [
                track for track in self._all_tracks if track.persistent_id not in removed_set
            ]
        self._recompute_duplicates()

        summary = (
            f"Removed {result.removed_count} of {result.requested_count} duplicate track(s) "
            f"from {self._client.app_name}."
        )
        if result.failed_count > 0:
            summary += f" ({result.failed_count} track(s) could not be removed.)"
        self.status_label.setText(summary)
        self.tracks_removed.emit(result)
        QMessageBox.information(self, "Duplicates Removed", summary)

    def _on_removal_error(self, message: str) -> None:
        self.status_label.setText("Duplicate removal failed.")
        QMessageBox.critical(self, "Duplicate Removal Failed", message)

    def _on_removal_finished(self) -> None:
        if self._remove_worker is not None:
            self._remove_worker.deleteLater()
            self._remove_worker = None
        self._set_controls_enabled(True)
