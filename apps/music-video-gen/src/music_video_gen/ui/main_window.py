"""Main desktop window for the Music Video Generator."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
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
from music_video_gen import __version__, __version_name__
from music_video_gen.audio import (
    AUDIO_FILE_DIALOG_FILTER,
    AudioInspectionError,
    inspect_audio_file,
)
from music_video_gen.models import TrackInfo

DEFAULT_APP_METADATA = AppMetadata(
    name="Music Video Generator",
    version=__version__,
    version_name=__version_name__,
    description=(
        "macOS desktop application for creating music videos from generated audio tracks. "
        "Select a local audio track to inspect its length in minutes and seconds and prepare "
        "video generation workflows."
    ),
    developer="Charles Burrell",
    email="deltafront@gmail.com",
    license_type="MIT License",
    company=COMPANY_NAME,
)

TrackInspector = Callable[[str | Path], TrackInfo]


class MainWindow(QMainWindow):
    """Primary desktop window for selecting a track and viewing its duration."""

    def __init__(
        self,
        *,
        inspector: TrackInspector | None = None,
        metadata: AppMetadata | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._inspector: TrackInspector = inspector if inspector is not None else inspect_audio_file
        self.app_metadata = metadata if metadata is not None else DEFAULT_APP_METADATA
        self._current_track: TrackInfo | None = None
        self._last_directory: str = str(Path.home())

        self.setWindowTitle(self.app_metadata.name)
        self.setMinimumSize(680, 440)
        self.resize(760, 500)
        self.setAcceptDrops(True)
        apply_company_icon(self)

        self._build_ui()
        self._about_action = install_about_menu(
            self,
            self.app_metadata,
            on_open=self.show_about_dialog,
        )
        self._connect_signals()
        self._render_empty_state()

    @property
    def current_track(self) -> TrackInfo | None:
        """Currently loaded audio track, if any."""
        return self._current_track

    def _build_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)

        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(20, 20, 20, 20)
        root_layout.setSpacing(16)

        # Header row with CompanyB logo and About button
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
            f"{self.app_metadata.company} • Create music videos from your generated audio tracks"
        )
        title_block.addWidget(self.title_label)
        title_block.addWidget(self.subtitle_label)

        self.about_button = QPushButton("About")
        self.about_button.setToolTip(f"About {self.app_metadata.name}")

        header_layout.addWidget(self.logo_label, alignment=Qt.AlignmentFlag.AlignVCenter)
        header_layout.addLayout(title_block, stretch=1)
        header_layout.addWidget(self.about_button, alignment=Qt.AlignmentFlag.AlignVCenter)
        root_layout.addLayout(header_layout)

        # Track selection group
        track_group = QGroupBox("Audio Track")
        track_layout = QVBoxLayout(track_group)
        track_layout.setSpacing(10)

        picker_row = QHBoxLayout()
        picker_row.setSpacing(8)

        self.track_path_input = QLineEdit()
        self.track_path_input.setReadOnly(True)
        self.track_path_input.setPlaceholderText(
            "Select an audio track from your computer (or drag & drop a file here)..."
        )

        self.select_track_button = QPushButton("Select Track…")
        self.select_track_button.setToolTip("Choose an audio file from your computer (Cmd+O)")

        self.clear_track_button = QPushButton("Clear")
        self.clear_track_button.setToolTip("Clear the selected audio track")

        picker_row.addWidget(self.track_path_input, stretch=1)
        picker_row.addWidget(self.select_track_button)
        picker_row.addWidget(self.clear_track_button)
        track_layout.addLayout(picker_row)

        root_layout.addWidget(track_group)

        # Prominent track duration & details card
        details_group = QGroupBox("Track Details")
        details_layout = QVBoxLayout(details_group)
        details_layout.setSpacing(14)

        duration_card = QFrame()
        duration_card.setFrameShape(QFrame.Shape.StyledPanel)
        duration_card.setFrameShadow(QFrame.Shadow.Sunken)
        duration_card_layout = QVBoxLayout(duration_card)
        duration_card_layout.setContentsMargins(16, 16, 16, 16)
        duration_card_layout.setSpacing(4)

        duration_caption = QLabel("Track Length")
        caption_font = duration_caption.font()
        caption_font.setPointSize(11)
        duration_caption.setFont(caption_font)
        duration_caption.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.duration_clock_label = QLabel("--:--")
        clock_font = self.duration_clock_label.font()
        clock_font.setPointSize(34)
        clock_font.setBold(True)
        self.duration_clock_label.setFont(clock_font)
        self.duration_clock_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.duration_words_label = QLabel("No track selected")
        words_font = self.duration_words_label.font()
        words_font.setPointSize(13)
        self.duration_words_label.setFont(words_font)
        self.duration_words_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        duration_card_layout.addWidget(duration_caption)
        duration_card_layout.addWidget(self.duration_clock_label)
        duration_card_layout.addWidget(self.duration_words_label)
        details_layout.addWidget(duration_card)

        metadata_form = QFormLayout()
        metadata_form.setSpacing(8)

        self.track_name_value = QLabel("—")
        self.track_format_value = QLabel("—")
        self.track_size_value = QLabel("—")

        metadata_form.addRow("File Name:", self.track_name_value)
        metadata_form.addRow("Audio Format:", self.track_format_value)
        metadata_form.addRow("File Size:", self.track_size_value)
        details_layout.addLayout(metadata_form)

        root_layout.addWidget(details_group, stretch=1)

        self.status_label = QLabel("Ready. Select an audio track to view its length.")
        root_layout.addWidget(self.status_label)

    def _connect_signals(self) -> None:
        self.select_track_button.clicked.connect(self.choose_track)
        self.clear_track_button.clicked.connect(self.clear_track)
        self.about_button.clicked.connect(self.show_about_dialog)

        self._open_shortcut = QShortcut(QKeySequence.StandardKey.Open, self)
        self._open_shortcut.activated.connect(self.choose_track)

    def _render_empty_state(self) -> None:
        self._current_track = None
        self.track_path_input.clear()
        self.duration_clock_label.setText("--:--")
        self.duration_words_label.setText("No track selected")
        self.track_name_value.setText("—")
        self.track_format_value.setText("—")
        self.track_size_value.setText("—")
        self.clear_track_button.setEnabled(False)
        self.status_label.setText("Ready. Select an audio track to view its length.")

    def _render_track(self, track: TrackInfo) -> None:
        self._current_track = track
        self._last_directory = str(track.path.parent)
        self.track_path_input.setText(str(track.path))
        self.duration_clock_label.setText(track.duration_clock)
        self.duration_words_label.setText(track.duration_words)
        self.track_name_value.setText(track.filename)

        format_parts = [part for part in (track.file_type, track.data_format) if part]
        self.track_format_value.setText(" — ".join(format_parts) if format_parts else "—")
        self.track_size_value.setText(track.file_size_display)
        self.clear_track_button.setEnabled(True)
        self.status_label.setText(
            f"Loaded {track.filename} ({track.duration_clock} — {track.duration_words})."
        )

    def choose_track(self) -> bool:
        """Open a native file picker to select a local audio track."""
        selected_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Audio Track",
            self._last_directory,
            AUDIO_FILE_DIALOG_FILTER,
        )
        if not selected_path:
            return False
        return self.load_track(selected_path)

    def load_track(self, file_path: str | Path) -> bool:
        """Inspect and display the given audio file; show an error dialog on failure."""
        try:
            track = self._inspector(file_path)
        except AudioInspectionError as exc:
            self.status_label.setText(f"Could not read audio track: {exc}")
            QMessageBox.warning(self, "Unable to Load Track", str(exc))
            return False

        self._render_track(track)
        return True

    def clear_track(self) -> None:
        """Clear the currently selected track."""
        self._render_empty_state()

    def create_about_dialog(self) -> AboutDialog:
        """Create the standardized CompanyB About dialog for this app."""
        return AboutDialog(self.app_metadata, parent=self)

    def show_about_dialog(self) -> None:
        """Open the About dialog."""
        dialog = self.create_about_dialog()
        dialog.exec()

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        """Accept local file drops onto the window."""
        mime_data = event.mimeData()
        if mime_data is not None and mime_data.hasUrls():
            local_files = [url.toLocalFile() for url in mime_data.urls() if url.isLocalFile()]
            if local_files:
                event.acceptProposedAction()
                return
        event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        """Load the first dropped local audio file."""
        mime_data = event.mimeData()
        if mime_data is not None and mime_data.hasUrls():
            local_files = [url.toLocalFile() for url in mime_data.urls() if url.isLocalFile()]
            if local_files:
                event.acceptProposedAction()
                self.load_track(local_files[0])
                return
        event.ignore()
