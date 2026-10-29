"""The Session sidebar: the source kind, the file and Open…, and what the source provides."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QLineEdit,
    QRadioButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from fnirs_analyses.app.tabs.base import sidebar_layout
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.session import SourceView
from fnirs_analyses.app.views.session.streams import MARKER_NOTE, MarkerMode
from fnirs_analyses.app.widgets.definitions import Definitions
from fnirs_analyses.app.widgets.labels import font, label, section_label
from fnirs_analyses.app.widgets.outlined import PushButton as QPushButton
from fnirs_analyses.app.widgets.segmented import Segmented


class SourceSidebar(QFrame):
    """The sidebar, rendering a ``SourceView``; the tab connects ``open_button``."""

    kind_chosen = Signal(int)
    marker_chosen = Signal(object)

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
        """Return the Open… button."""
        return self._open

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
        self._provides.update_view(view.provides)
        live = view.kind == "LSL stream"
        self.kinds.set_selected(1 if live else 0)
        self._open.setVisible(not live)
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
        self._open = QPushButton("Open…")
        section.addWidget(self._open)
        self._note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        section.addWidget(self._note)
        return section

    def _build_provides(self) -> QVBoxLayout:
        section = QVBoxLayout()
        section.setSpacing(8)
        section.addWidget(section_label("What the source provides"))
        self._provides = Definitions()
        section.addWidget(self._provides)
        return section
