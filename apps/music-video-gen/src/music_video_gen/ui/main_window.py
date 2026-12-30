"""Main desktop window for the Music Video Generator."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QDragEnterEvent, QDropEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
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
from music_video_gen.database import ProjectRepository, format_local_timestamp
from music_video_gen.models import Project, TrackInfo
from music_video_gen.ui.help_dialog import HelpDialog, HelpSection
from music_video_gen.ui.new_project_dialog import NewProjectDialog

CHANGELOG_URL = (
    "https://github.com/charles-burrell-3/agy-apps/blob/main/apps/music-video-gen/CHANGELOG.md"
)


def _resolve_changelog_path() -> Path | None:
    package_root = Path(__file__).resolve().parents[3]
    candidate = package_root / "CHANGELOG.md"
    return candidate if candidate.is_file() else None


DEFAULT_APP_METADATA = AppMetadata(
    name="Music Video Generator",
    version=__version__,
    version_name=__version_name__,
    description=(
        "macOS desktop application for creating music videos from generated audio tracks. "
        "Create and manage saved music video projects (one audio track per project) stored "
        "under unique names in a local database and inspect each track's length in minutes "
        "and seconds."
    ),
    developer="Charles Burrell",
    email="deltafront@gmail.com",
    license_type="MIT License",
    company=COMPANY_NAME,
    changelog_url=CHANGELOG_URL,
    changelog_path=_resolve_changelog_path(),
)

TrackInspector = Callable[[str | Path], TrackInfo]


class MainWindow(QMainWindow):
    """Primary desktop window for managing saved projects and viewing project overviews."""

    def __init__(
        self,
        *,
        repository: ProjectRepository | None = None,
        inspector: TrackInspector | None = None,
        metadata: AppMetadata | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._repository = repository if repository is not None else ProjectRepository()
        self._inspector: TrackInspector = inspector if inspector is not None else inspect_audio_file
        self.app_metadata = metadata if metadata is not None else DEFAULT_APP_METADATA
        self._all_projects: list[Project] = []
        self._current_project: Project | None = None
        self._last_directory: str = str(Path.home())

        self.setWindowTitle(self.app_metadata.name)
        self.setMinimumSize(860, 560)
        self.resize(960, 620)
        self.setAcceptDrops(True)
        apply_company_icon(self)

        self._build_ui()
        self._about_action = install_about_menu(
            self,
            self.app_metadata,
            on_open=self.show_about_dialog,
        )
        self._install_help_menu_items()
        self._connect_signals()
        self.refresh_projects()

    @property
    def repository(self) -> ProjectRepository:
        """SQLite project repository backing this window."""
        return self._repository

    @property
    def current_project(self) -> Project | None:
        """Currently selected Project, if any."""
        return self._current_project

    @property
    def current_track(self) -> TrackInfo | None:
        """Audio track of the currently selected project, if any."""
        return self._current_project.track if self._current_project is not None else None

    def _build_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)

        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(18, 18, 18, 18)
        root_layout.setSpacing(14)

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
            f"{self.app_metadata.company} • Create music videos from your generated audio tracks"
        )
        title_block.addWidget(self.title_label)
        title_block.addWidget(self.subtitle_label)

        self.new_project_button = QPushButton("New Project…")
        self.new_project_button.setToolTip("Create a new music video project (Cmd+N)")

        self.help_button = QPushButton("Help")
        self.help_button.setToolTip(f"Open {self.app_metadata.name} Help (F1)")

        self.about_button = QPushButton("About")
        self.about_button.setToolTip(f"About {self.app_metadata.name}")

        header_layout.addWidget(self.logo_label, alignment=Qt.AlignmentFlag.AlignVCenter)
        header_layout.addLayout(title_block, stretch=1)
        header_layout.addWidget(self.new_project_button, alignment=Qt.AlignmentFlag.AlignVCenter)
        header_layout.addWidget(self.help_button, alignment=Qt.AlignmentFlag.AlignVCenter)
        header_layout.addWidget(self.about_button, alignment=Qt.AlignmentFlag.AlignVCenter)
        root_layout.addLayout(header_layout)

        # Main two-pane splitter: saved projects list (left) and Project Overview (right)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        # Left pane: Projects selector
        projects_group = QGroupBox("Projects")
        projects_layout = QVBoxLayout(projects_group)
        projects_layout.setSpacing(8)

        self.project_filter_input = QLineEdit()
        self.project_filter_input.setPlaceholderText("Filter projects...")
        self.project_filter_input.setClearButtonEnabled(True)

        self.projects_list = QListWidget()
        self.projects_list.setAlternatingRowColors(True)

        projects_actions = QHBoxLayout()
        projects_actions.setSpacing(8)
        self.projects_summary_label = QLabel("0 saved projects")
        self.delete_project_button = QPushButton("Delete")
        self.delete_project_button.setToolTip("Delete the selected project from the database")
        self.delete_project_button.setEnabled(False)
        projects_actions.addWidget(self.projects_summary_label, stretch=1)
        projects_actions.addWidget(self.delete_project_button)

        projects_layout.addWidget(self.project_filter_input)
        projects_layout.addWidget(self.projects_list, stretch=1)
        projects_layout.addLayout(projects_actions)

        # Right pane: Project Overview
        overview_group = QGroupBox("Project Overview")
        overview_layout = QVBoxLayout(overview_group)
        overview_layout.setContentsMargins(16, 16, 16, 16)
        overview_layout.setSpacing(14)

        self.project_name_heading = QLabel("No project selected")
        heading_font = self.project_name_heading.font()
        heading_font.setPointSize(16)
        heading_font.setBold(True)
        self.project_name_heading.setFont(heading_font)
        self.project_name_heading.setWordWrap(False)
        overview_layout.addWidget(self.project_name_heading)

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

        self.duration_words_label = QLabel("Create or select a project to view its track length")
        words_font = self.duration_words_label.font()
        words_font.setPointSize(13)
        self.duration_words_label.setFont(words_font)
        self.duration_words_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        duration_card_layout.addWidget(duration_caption)
        duration_card_layout.addWidget(self.duration_clock_label)
        duration_card_layout.addWidget(self.duration_words_label)
        overview_layout.addWidget(duration_card)

        overview_form = QFormLayout()
        overview_form.setSpacing(10)
        overview_form.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        overview_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)

        self.project_name_value = QLabel("—")
        self.track_name_value = QLabel("—")
        self.track_length_value = QLabel("—")
        self.track_format_value = QLabel("—")
        self.track_size_value = QLabel("—")
        self.project_updated_value = QLabel("—")

        track_path_row = QHBoxLayout()
        track_path_row.setContentsMargins(0, 0, 0, 0)
        track_path_row.setSpacing(8)
        self.track_path_input = QLineEdit()
        self.track_path_input.setReadOnly(True)
        self.track_path_input.setPlaceholderText("No track associated yet...")
        self.change_track_button = QPushButton("Change Track…")
        self.change_track_button.setToolTip("Replace the audio track for the selected project")
        self.change_track_button.setEnabled(False)
        track_path_row.addWidget(self.track_path_input, stretch=1)
        track_path_row.addWidget(self.change_track_button)

        overview_form.addRow("Project Name:", self.project_name_value)
        overview_form.addRow("Track Name:", self.track_name_value)
        overview_form.addRow("Track Length:", self.track_length_value)
        overview_form.addRow("Audio Format:", self.track_format_value)
        overview_form.addRow("File Size:", self.track_size_value)
        overview_form.addRow("Track File:", track_path_row)
        overview_form.addRow("Last Updated:", self.project_updated_value)
        overview_layout.addLayout(overview_form)
        overview_layout.addStretch(1)

        splitter.addWidget(projects_group)
        splitter.addWidget(overview_group)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 4)
        splitter.setSizes([300, 620])
        root_layout.addWidget(splitter, stretch=1)

        self.status_label = QLabel("Ready. Create a new project or select one from the list.")
        root_layout.addWidget(self.status_label)

    def _install_help_menu_items(self) -> None:
        """Populate the Help menu with guide actions alongside About."""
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
        self._help_action.triggered.connect(lambda: self.show_help_dialog(HelpSection.OVERVIEW))

        self._overview_help_action = QAction("Overview & Quick Start", self)
        self._overview_help_action.triggered.connect(
            lambda: self.show_help_dialog(HelpSection.OVERVIEW)
        )

        self._projects_help_action = QAction("Projects Guide", self)
        self._projects_help_action.triggered.connect(
            lambda: self.show_help_dialog(HelpSection.PROJECTS)
        )

        self._audio_help_action = QAction("Supported Audio Guide", self)
        self._audio_help_action.triggered.connect(
            lambda: self.show_help_dialog(HelpSection.SUPPORTED_AUDIO)
        )

        help_menu.insertAction(self._about_action, self._help_action)
        help_menu.insertSeparator(self._about_action)
        help_menu.insertAction(self._about_action, self._overview_help_action)
        help_menu.insertAction(self._about_action, self._projects_help_action)
        help_menu.insertAction(self._about_action, self._audio_help_action)
        help_menu.insertSeparator(self._about_action)

    def _connect_signals(self) -> None:
        self.new_project_button.clicked.connect(lambda: self.open_new_project_dialog())
        self.delete_project_button.clicked.connect(self.delete_selected_project)
        self.change_track_button.clicked.connect(self.change_selected_project_track)
        self.help_button.clicked.connect(lambda: self.show_help_dialog(HelpSection.OVERVIEW))
        self.about_button.clicked.connect(self.show_about_dialog)
        self.project_filter_input.textChanged.connect(self._populate_projects_list)
        self.projects_list.currentItemChanged.connect(self._on_project_selected)

        self._new_shortcut = QShortcut(QKeySequence.StandardKey.New, self)
        self._new_shortcut.activated.connect(lambda: self.open_new_project_dialog())

    def refresh_projects(self, *, select_project_id: int | None = None) -> None:
        """Reload all saved projects from the database and update the list."""
        target_id = (
            select_project_id
            if select_project_id is not None
            else (self._current_project.id if self._current_project is not None else None)
        )
        self._all_projects = self._repository.list_projects()
        count = len(self._all_projects)
        word = "project" if count == 1 else "projects"
        self.projects_summary_label.setText(f"{count} saved {word}")
        self._populate_projects_list(select_project_id=target_id)

    def _format_project_row(self, project: Project) -> str:
        return f"{project.name}  —  {project.track_name} ({project.duration_clock})"

    def _populate_projects_list(
        self,
        _text: str = "",
        *,
        select_project_id: int | None = None,
    ) -> None:
        query = self.project_filter_input.text().strip().casefold()
        target_id = (
            select_project_id
            if select_project_id is not None
            else (self._current_project.id if self._current_project is not None else None)
        )

        self.projects_list.blockSignals(True)
        self.projects_list.clear()
        matched_row = -1
        for project in self._all_projects:
            if (
                query
                and query not in project.name.casefold()
                and query not in project.track_name.casefold()
            ):
                continue
            item = QListWidgetItem(self._format_project_row(project))
            item.setData(Qt.ItemDataRole.UserRole, project)
            self.projects_list.addItem(item)
            if target_id is not None and project.id == target_id:
                matched_row = self.projects_list.count() - 1
        self.projects_list.blockSignals(False)

        if matched_row >= 0:
            self.projects_list.setCurrentRow(matched_row)
            self._on_project_selected(self.projects_list.currentItem(), None)
        elif self.projects_list.count() > 0:
            self.projects_list.setCurrentRow(0)
            self._on_project_selected(self.projects_list.currentItem(), None)
        else:
            self._on_project_selected(None, None)

    def _on_project_selected(
        self,
        current: QListWidgetItem | None,
        _previous: QListWidgetItem | None,
    ) -> None:
        if current is None:
            self._render_empty_state()
            return
        project = current.data(Qt.ItemDataRole.UserRole)
        if not isinstance(project, Project):
            self._render_empty_state()
            return
        self._render_project(project)

    def _render_empty_state(self) -> None:
        self._current_project = None
        self.project_name_heading.setText("No project selected")
        self.duration_clock_label.setText("--:--")
        self.duration_words_label.setText("Create or select a project to view its track length")
        self.project_name_value.setText("—")
        self.track_name_value.setText("—")
        self.track_length_value.setText("—")
        self.track_format_value.setText("—")
        self.track_size_value.setText("—")
        self.track_path_input.clear()
        self.project_updated_value.setText("—")
        self.delete_project_button.setEnabled(False)
        self.change_track_button.setEnabled(False)
        self.status_label.setText("Ready. Click 'New Project…' to create a project.")

    def _render_project(self, project: Project) -> None:
        self._current_project = project
        track = project.track
        self._last_directory = str(track.path.parent)

        self.project_name_heading.setText(project.name)
        self.duration_clock_label.setText(project.duration_clock)
        self.duration_words_label.setText(project.duration_words)
        self.project_name_value.setText(project.name)
        self.track_name_value.setText(project.track_name)
        self.track_length_value.setText(f"{project.duration_clock} ({project.duration_words})")

        format_parts = [part for part in (track.file_type, track.data_format) if part]
        self.track_format_value.setText(" — ".join(format_parts) if format_parts else "—")
        self.track_size_value.setText(track.file_size_display)
        self.track_path_input.setText(str(track.path))
        self.project_updated_value.setText(format_local_timestamp(project.updated_at))
        self.delete_project_button.setEnabled(True)
        self.change_track_button.setEnabled(True)
        self.status_label.setText(
            f"Project '{project.name}' — {project.track_name} "
            f"({project.duration_clock}, {project.duration_words})."
        )

    def create_new_project_dialog(
        self,
        *,
        initial_track: TrackInfo | None = None,
    ) -> NewProjectDialog:
        """Build the modal dialog for creating a new project."""
        return NewProjectDialog(
            self._repository,
            inspector=self._inspector,
            initial_track=initial_track,
            initial_directory=self._last_directory,
            parent=self,
        )

    def open_new_project_dialog(self, *, initial_track: TrackInfo | None = None) -> Project | None:
        """Open the New Project dialog and select the created project on success."""
        dialog = self.create_new_project_dialog(initial_track=initial_track)
        if dialog.exec() == int(QDialog.DialogCode.Accepted) and dialog.created_project is not None:
            created = dialog.created_project
            self.refresh_projects(select_project_id=created.id)
            self.status_label.setText(
                f"Created project '{created.name}' ({created.track_name}, "
                f"{created.duration_clock})."
            )
            return created
        return None

    def change_selected_project_track(self) -> bool:
        """Choose a new audio track for the currently selected project."""
        if self._current_project is None:
            return False
        selected_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Audio Track",
            self._last_directory,
            AUDIO_FILE_DIALOG_FILTER,
        )
        if not selected_path:
            return False
        return self.update_selected_project_track(selected_path)

    def update_selected_project_track(self, file_path: str | Path) -> bool:
        """Inspect a track file and update the currently selected project in the DB."""
        if self._current_project is None:
            return False
        try:
            track = self._inspector(file_path)
        except AudioInspectionError as exc:
            self.status_label.setText(f"Could not read audio track: {exc}")
            QMessageBox.warning(self, "Unable to Load Track", str(exc))
            return False

        updated = self._repository.update_project_track(self._current_project.id, track)
        self.refresh_projects(select_project_id=updated.id)
        self.status_label.setText(
            f"Updated track for '{updated.name}' to {updated.track_name} "
            f"({updated.duration_clock})."
        )
        return True

    def delete_selected_project(self) -> bool:
        """Confirm and delete the currently selected project from the database."""
        if self._current_project is None:
            return False
        project = self._current_project
        reply = QMessageBox.question(
            self,
            "Delete Project",
            f"Delete project '{project.name}' from the database?\n\n"
            "Your audio file on disk will not be deleted.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return False

        self._repository.delete_project(project.id)
        self.refresh_projects()
        self.status_label.setText(f"Deleted project '{project.name}'.")
        return True

    def create_about_dialog(self) -> AboutDialog:
        """Create the standardized CompanyB About dialog (with Changelog link)."""
        return AboutDialog(self.app_metadata, parent=self)

    def show_about_dialog(self) -> None:
        """Open the About dialog."""
        dialog = self.create_about_dialog()
        dialog.exec()

    def create_help_dialog(self, section: HelpSection = HelpSection.OVERVIEW) -> HelpDialog:
        """Create the tabbed Help dialog opened to `section`."""
        return HelpDialog(self.app_metadata, initial_section=section, parent=self)

    def show_help_dialog(self, section: HelpSection = HelpSection.OVERVIEW) -> None:
        """Open the Help dialog."""
        dialog = self.create_help_dialog(section)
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
        """Update the selected project's track, or start a new project if none is selected."""
        mime_data = event.mimeData()
        if mime_data is not None and mime_data.hasUrls():
            local_files = [url.toLocalFile() for url in mime_data.urls() if url.isLocalFile()]
            if local_files:
                event.acceptProposedAction()
                if self._current_project is not None:
                    self.update_selected_project_track(local_files[0])
                else:
                    try:
                        track = self._inspector(local_files[0])
                    except AudioInspectionError as exc:
                        self.status_label.setText(f"Could not read audio track: {exc}")
                        QMessageBox.warning(self, "Unable to Load Track", str(exc))
                        return
                    self.open_new_project_dialog(initial_track=track)
                return
        event.ignore()
