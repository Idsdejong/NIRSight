"""The Pipeline tab's sidebar: the built-in presets to start from and a note. It renders a
``SidebarView`` and sends the preset chosen as a signal."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QFrame, QSizePolicy, QVBoxLayout, QWidget

from fnirs_analyses.app.tabs.base import sidebar_layout
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.pipeline.sidebar import PresetEntry, SidebarView
from fnirs_analyses.app.widgets.labels import MEDIUM, label, section_label
from fnirs_analyses.app.widgets.outlined import ToolButton

ENTRY_LINE_PX = 17  # a line of the detail
ENTRY_BASE_PX = 40  # the margins and the name


class PresetButton(ToolButton):
    """A built-in preset: its name over a muted detail; outlined while the draft is it."""

    def __init__(self, entry: PresetEntry, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.entry = entry
        self.setCheckable(True)
        self.setChecked(entry.selected)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._height = ENTRY_BASE_PX + ENTRY_LINE_PX * (entry.detail.count("\n") + 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(2)
        for text, tone, weight in ((entry.name, "", MEDIUM), (entry.detail, "secondary", None)):
            line = label(text, tone=tone, px=None if weight else TOKENS.small_px, weight=weight)
            line.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            layout.addWidget(line)

    def sizeHint(self) -> QSize:
        # The stylesheet's min-height and the button's own hint ignore the two lines inside.
        return QSize(super().sizeHint().width(), self._height)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()


class PresetSidebar(QFrame):
    """The sidebar, rendering a ``SidebarView``. Signal: ``chosen(str)``, a built-in's name."""

    chosen = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._view: SidebarView | None = None
        layout = sidebar_layout(self)
        layout.addWidget(section_label("Start from"))
        self._entries = QVBoxLayout()
        self._entries.setSpacing(6)
        layout.addLayout(self._entries)
        self._note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        layout.addWidget(self._note)
        layout.addStretch(1)

    @property
    def view(self) -> SidebarView | None:
        """Return the view shown."""
        return self._view

    def buttons(self) -> list[PresetButton]:
        """Return the preset buttons."""
        return [self._entries.itemAt(index).widget() for index in range(self._entries.count())]

    def update_view(self, view: SidebarView) -> None:
        """Show ``view``."""
        if view == self._view:
            return
        previous, self._view = self._view, view
        if previous is None or previous.start_from != view.start_from:
            self._fill(view.start_from)
        self._note.setText(view.note)

    def _fill(self, entries: tuple[PresetEntry, ...]) -> None:
        while self._entries.count():
            widget = self._entries.takeAt(0).widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()
        for entry in entries:
            button = PresetButton(entry)
            button.clicked.connect(lambda checked=False, name=entry.name: self._clicked(name))
            self._entries.addWidget(button)

    def _clicked(self, name: str) -> None:
        # The view decides which entry is the draft: undo Qt's own toggle until it says so.
        for button in self.buttons():
            button.setChecked(button.entry.selected)
        self.chosen.emit(name)
