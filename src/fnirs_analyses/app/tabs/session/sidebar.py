"""The Session sidebar: the source kind, the file and Open…, and what the source provides."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QFrame,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from fnirs_analyses.app.tabs.base import sidebar_layout
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.session import SourceView
from fnirs_analyses.app.widgets.definitions import Definitions
from fnirs_analyses.app.widgets.labels import font, label, section_label
from fnirs_analyses.app.widgets.segmented import Segmented

LSL_MILESTONE = "LSL streams come in M8.2"


class SourceSidebar(QFrame):
    """The sidebar, rendering a ``SourceView``; the tab connects ``open_button``."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._view: SourceView | None = None
        layout = sidebar_layout(self)
        layout.addLayout(self._build_source())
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

    def _build_source(self) -> QVBoxLayout:
        section = QVBoxLayout()
        section.setSpacing(10)
        section.addWidget(section_label("Source"))
        kinds = Segmented(["File", "LSL stream"])
        kinds.set_selected(0)
        for index in range(2):
            kinds.button(index).setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
            )
        kinds.button(1).setEnabled(False)
        kinds.button(1).setToolTip(LSL_MILESTONE)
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
