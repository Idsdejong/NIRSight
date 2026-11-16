"""The Session sidebar: the source kind; the dataset (a file's, or the one a stream is captured
into); for files its recordings, Open and Open file…; the marker stream for LSL; and what the
source provides."""

from __future__ import annotations

from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QLineEdit,
    QListWidget,
    QRadioButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from fnirs_analyses.app.tabs.base import sidebar_layout
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.session import SourceView
from fnirs_analyses.app.views.session.streams import MARKER_NOTE, MarkerMode
from fnirs_analyses.app.widgets.combo import ComboBox
from fnirs_analyses.app.widgets.definitions import Definitions
from fnirs_analyses.app.widgets.labels import font, label, section_label
from fnirs_analyses.app.widgets.outlined import PushButton as QPushButton
from fnirs_analyses.app.widgets.segmented import Segmented

RECORDINGS_PX = 180  # the recording list's height


class SourceSidebar(QFrame):
    """The sidebar, rendering a ``SourceView``; the tab connects the buttons."""

    kind_chosen = Signal(int)
    marker_chosen = Signal(object)
    dataset_chosen = Signal(int)
    recording_chosen = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._view: SourceView | None = None
        layout = sidebar_layout(self)
        layout.addLayout(self._build_source())
        self.markers = QWidget()
        marker_layout = QVBoxLayout(self.markers)
        marker_layout.setContentsMargins(0, 0, 0, 0)
        marker_layout.addWidget(section_label("Marker stream"))
        self.marker_buttons: dict[MarkerMode, QRadioButton] = {}
        group = QButtonGroup(self)
        for mode, text in (
            (MarkerMode.EXPERIMENT, "Experiment tab's triggers"),
            (MarkerMode.SAME_HOST, "Same host (automatic)"),
            (MarkerMode.PICK, "Pick from the table"),
            (MarkerMode.NONE, "None"),
        ):
            button = QRadioButton(text)
            group.addButton(button)
            self.marker_buttons[mode] = button
            button.clicked.connect(lambda checked=False, mode=mode: self.marker_chosen.emit(mode))
            marker_layout.addWidget(button)
        marker_layout.addWidget(label(MARKER_NOTE, tone="muted", px=TOKENS.small_px, wrap=True))
        layout.addWidget(self.markers)
        layout.addLayout(self._build_provides())
        layout.addStretch(1)

    @property
    def open_button(self) -> QPushButton:
        """Return the Open button, which opens the chosen recording."""
        return self._open

    @property
    def open_file_button(self) -> QPushButton:
        """Return the Open file… button."""
        return self._open_file

    @property
    def new_dataset_button(self) -> QPushButton:
        """Return the New dataset… button."""
        return self._new_dataset

    @property
    def datasets(self) -> ComboBox:
        """Return the dataset combo, for tests."""
        return self._datasets

    @property
    def recordings(self) -> QListWidget:
        """Return the recording list, for tests."""
        return self._recordings

    @property
    def path(self) -> str:
        """Return the path shown, for tests."""
        return self._path.text()

    def update_view(self, view: SourceView) -> None:
        """Show ``view``."""
        if view == self._view:
            return
        self._view = view
        self._file_label.setText(view.kind)
        self._path.setText(view.path)
        self._path.setCursorPosition(len(view.path))  # the file name, not the start of the path
        self._path.setToolTip(view.path)
        self._note.setText(view.note)
        self._note.setVisible(bool(view.note))
        self._provides.update_view(view.provides)
        live = view.kind == "LSL stream"
        self.kinds.set_selected(1 if live else 0)
        self.files.setVisible(not live)
        self._show_choices(view)
        self.markers.setVisible(live)
        self.marker_buttons[view.marker_mode].setChecked(True)

    def _build_source(self) -> QVBoxLayout:
        section = QVBoxLayout()
        section.setSpacing(10)
        section.addWidget(section_label("Source"))
        self.kinds = kinds = Segmented(["File", "LSL stream"])
        kinds.set_selected(0)
        for index in range(2):
            kinds.button(index).setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
            )
        kinds.selected.connect(self.kind_chosen)
        section.addWidget(kinds)
        field = QVBoxLayout()
        field.setSpacing(4)
        self._file_label = label(tone="secondary", px=TOKENS.small_px)
        self._path = QLineEdit()
        self._path.setReadOnly(True)
        self._path.setFont(font(TOKENS.small_px, mono=True))
        field.addWidget(self._file_label)
        field.addWidget(self._path)
        section.addLayout(field)
        section.addWidget(self._build_datasets())
        section.addWidget(self._build_files())
        self._note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        section.addWidget(self._note)
        return section

    def _build_datasets(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(label("Dataset", tone="secondary", px=TOKENS.small_px))
        self._datasets = ComboBox()
        self._datasets.setPlaceholderText("Choose a dataset")
        self._datasets.currentIndexChanged.connect(self.dataset_chosen)
        layout.addWidget(self._datasets)
        self._new_dataset = QPushButton("New dataset…")
        layout.addWidget(self._new_dataset)
        return widget

    def _build_files(self) -> QWidget:
        self.files = QWidget()
        layout = QVBoxLayout(self.files)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(label("Recordings", tone="secondary", px=TOKENS.small_px))
        self._recordings = QListWidget()
        self._recordings.setFixedHeight(RECORDINGS_PX)
        self._recordings.setFont(font(TOKENS.small_px, mono=True))
        self._recordings.currentRowChanged.connect(self.recording_chosen)
        self._recordings.itemDoubleClicked.connect(lambda item: self._open.click())
        layout.addWidget(self._recordings)
        self._open = QPushButton("Open")
        layout.addWidget(self._open)
        self._open_file = QPushButton("Open file…")
        layout.addWidget(self._open_file)
        return self.files

    def _show_choices(self, view: SourceView) -> None:
        """Show the datasets and recordings without sending the choice signals."""
        with QSignalBlocker(self._datasets):
            if [self._datasets.itemText(i) for i in range(self._datasets.count())] != list(
                view.datasets
            ):
                self._datasets.clear()
                self._datasets.addItems(view.datasets)
            self._datasets.setCurrentIndex(view.dataset)
        with QSignalBlocker(self._recordings):
            shown = [self._recordings.item(i).text() for i in range(self._recordings.count())]
            if shown != list(view.recordings):
                self._recordings.clear()
                self._recordings.addItems(view.recordings)
            self._recordings.setCurrentRow(view.recording)
        self._open.setEnabled(view.can_open)

    def _build_provides(self) -> QVBoxLayout:
        section = QVBoxLayout()
        section.setSpacing(8)
        section.addWidget(section_label("What the source provides"))
        self._provides = Definitions()
        section.addWidget(self._provides)
        return section
