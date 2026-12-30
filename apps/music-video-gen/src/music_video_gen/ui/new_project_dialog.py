"""Dialog for creating a new Music Video Generator project with one audio track."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from cb3_common import apply_company_icon
from music_video_gen.audio import (
    AUDIO_FILE_DIALOG_FILTER,
    AudioInspectionError,
    inspect_audio_file,
)
from music_video_gen.database import DuplicateProjectNameError, ProjectRepository
from music_video_gen.models import Project, TrackInfo

TrackInspector = Callable[[str | Path], TrackInfo]


class NewProjectDialog(QDialog):
    """Modal dialog to create and persist a new project with a unique name and one track."""

    def __init__(
        self,
        repository: ProjectRepository,
        *,
        inspector: TrackInspector | None = None,
        initial_track: TrackInfo | None = None,
        initial_directory: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._repository = repository
        self._inspector: TrackInspector = inspector if inspector is not None else inspect_audio_file
        self._selected_track: TrackInfo | None = None
        self._created_project: Project | None = None
        self._last_directory = initial_directory or str(Path.home())

        self.setWindowTitle("New Project")
        self.setMinimumWidth(520)
        self.setAcceptDrops(True)
        apply_company_icon(self)

        self._build_ui()
        self._connect_signals()

        if initial_track is not None:
            self._apply_track(initial_track)
            if not self.project_name_input.text().strip():
                self.project_name_input.setText(initial_track.path.stem)

        self._update_validation()

    @property
    def selected_track(self) -> TrackInfo | None:
        """Audio track currently selected in the dialog."""
        return self._selected_track

    @property
    def created_project(self) -> Project | None:
        """Saved Project produced when the dialog was accepted."""
        return self._created_project

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        intro = QLabel(
            "Create a new music video project. Each project has a unique name and one audio track."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        form = QFormLayout()
        form.setSpacing(10)
        form.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)

        self.project_name_input = QLineEdit()
        self.project_name_input.setPlaceholderText("Enter a unique project name...")
        self.project_name_input.setClearButtonEnabled(True)
        self.project_name_input.setMinimumHeight(28)

        track_row = QHBoxLayout()
        track_row.setContentsMargins(0, 0, 0, 0)
        track_row.setSpacing(8)

        self.track_path_input = QLineEdit()
        self.track_path_input.setReadOnly(True)
        self.track_path_input.setPlaceholderText("Select an audio track (or drag & drop here)...")
        self.track_path_input.setMinimumHeight(28)

        self.select_track_button = QPushButton("Select Track…")
        track_row.addWidget(self.track_path_input, stretch=1)
        track_row.addWidget(self.select_track_button)

        self.track_summary_label = QLabel("No audio track selected.")
        self.track_summary_label.setWordWrap(True)

        form.addRow("Project Name:", self.project_name_input)
        form.addRow("Audio Track:", track_row)
        form.addRow("Track Length:", self.track_summary_label)
        layout.addLayout(form)

        self.validation_label = QLabel("")
        self.validation_label.setWordWrap(True)
        layout.addWidget(self.validation_label)

        self.button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok
        )
        self.create_button = self.button_box.button(QDialogButtonBox.StandardButton.Ok)
        self.create_button.setText("Create Project")
        layout.addWidget(self.button_box)

    def _connect_signals(self) -> None:
        self.project_name_input.textChanged.connect(self._update_validation)
        self.select_track_button.clicked.connect(self.choose_track)
        self.button_box.rejected.connect(self.reject)
        self.button_box.accepted.connect(self.submit_project)

    def _apply_track(self, track: TrackInfo) -> None:
        self._selected_track = track
        self._last_directory = str(track.path.parent)
        self.track_path_input.setText(str(track.path))
        self.track_summary_label.setText(
            f"{track.filename} — {track.duration_clock} ({track.duration_words})"
        )
        if not self.project_name_input.text().strip():
            self.project_name_input.setText(track.path.stem)
        self._update_validation()

    def choose_track(self) -> bool:
        """Open a file picker to select the project's single audio track."""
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
        """Inspect and attach an audio track to this new project."""
        try:
            track = self._inspector(file_path)
        except AudioInspectionError as exc:
            QMessageBox.warning(self, "Unable to Load Track", str(exc))
            return False

        self._apply_track(track)
        return True

    def _validate(self) -> list[str]:
        errors: list[str] = []
        name = self.project_name_input.text().strip()
        if not name:
            errors.append("Enter a unique project name.")
        elif self._repository.project_name_exists(name):
            errors.append(f"A project named '{name}' already exists. Choose a unique name.")
        if self._selected_track is None:
            errors.append("Select one audio track for this project.")
        return errors

    def _update_validation(self) -> None:
        errors = self._validate()
        self.validation_label.setText(" • ".join(errors))
        self.create_button.setEnabled(not errors)

    def submit_project(self) -> bool:
        """Validate inputs, persist the new project to SQLite, and accept the dialog."""
        errors = self._validate()
        if errors:
            QMessageBox.warning(self, "Cannot Create Project", "\n".join(errors))
            return False

        assert self._selected_track is not None
        name = self.project_name_input.text().strip()
        try:
            self._created_project = self._repository.create_project(name, self._selected_track)
        except (DuplicateProjectNameError, ValueError) as exc:
            self._update_validation()
            QMessageBox.warning(self, "Cannot Create Project", str(exc))
            return False

        self.accept()
        return True

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        """Accept local audio file drops."""
        mime_data = event.mimeData()
        if mime_data is not None and mime_data.hasUrls():
            local_files = [url.toLocalFile() for url in mime_data.urls() if url.isLocalFile()]
            if local_files:
                event.acceptProposedAction()
                return
        event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        """Load the dropped audio track."""
        mime_data = event.mimeData()
        if mime_data is not None and mime_data.hasUrls():
            local_files = [url.toLocalFile() for url in mime_data.urls() if url.isLocalFile()]
            if local_files:
                event.acceptProposedAction()
                self.load_track(local_files[0])
                return
        event.ignore()
