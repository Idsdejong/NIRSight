"""The Pipeline tab's sidebar: the preset list in two groups, "+ New preset", Rename, Delete,
"Use as view preset" and a note. It renders a ``SidebarView`` and sends what the user does as
signals."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from fnirs_analyses.app.tabs.base import sidebar_layout
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.pipeline.sidebar import BUILT_IN_GROUP, PresetEntry, SidebarView
from fnirs_analyses.app.widgets.labels import MEDIUM, label, section_label
from fnirs_analyses.app.widgets.outlined import PushButton as QPushButton
from fnirs_analyses.app.widgets.outlined import ToolButton

ENTRY_LINE_PX = 17  # a line of the detail
ENTRY_BASE_PX = 40  # the margins and the name
GROUP_GAP_PX = 8


class PresetButton(ToolButton):
    """A preset in the list: its name over a muted detail; outlined while it is the draft."""

    def __init__(self, entry: PresetEntry, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.entry = entry
        self.setCheckable(True)
        self.setChecked(entry.selected)
        self.setToolTip(entry.tooltip)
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
    """The sidebar, rendering a ``SidebarView``.

    Signals: ``chosen(str)`` (an entry's key), ``new``, ``rename``, ``delete`` and ``use``.
    """

    chosen = Signal(str)
    new = Signal()
    rename = Signal()
    delete = Signal()
    use = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._view: SidebarView | None = None
        layout = sidebar_layout(self)
        top = QHBoxLayout()
        top.addWidget(section_label("Presets"))
        top.addStretch(1)
        self.new_button = QPushButton("+ New preset")
        self.new_button.setProperty("compact", True)
        self.new_button.clicked.connect(self.new)
        top.addWidget(self.new_button)
        layout.addLayout(top)
        self._built_in = QVBoxLayout()
        self._saved = QVBoxLayout()
        self._saved_label = label(tone="muted", px=TOKENS.small_px)
        groups = QVBoxLayout()
        groups.setSpacing(6)
        groups.addWidget(label(BUILT_IN_GROUP, tone="muted", px=TOKENS.small_px))
        groups.addLayout(self._built_in)
        groups.addSpacing(GROUP_GAP_PX)
        groups.addWidget(self._saved_label)
        groups.addLayout(self._saved)
        for group in (self._built_in, self._saved):
            group.setSpacing(6)
        layout.addLayout(groups)
        actions = QHBoxLayout()
        actions.setSpacing(6)
        self.rename_button = QPushButton("Rename")
        self.delete_button = QPushButton("Delete")
        actions.addWidget(self.rename_button)
        actions.addWidget(self.delete_button)
        self.use_button = QPushButton("Use as view preset")
        self.rename_button.clicked.connect(self.rename)
        self.delete_button.clicked.connect(self.delete)
        self.use_button.clicked.connect(self.use)
        buttons = QVBoxLayout()
        buttons.setSpacing(6)
        buttons.addLayout(actions)
        buttons.addWidget(self.use_button)
        layout.addLayout(buttons)
        self._note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        layout.addWidget(self._note)
        layout.addStretch(1)

    @property
    def view(self) -> SidebarView | None:
        """Return the view shown."""
        return self._view

    def buttons(self) -> list[PresetButton]:
        """Return the preset buttons, built-in first."""
        return [
            group.itemAt(index).widget()
            for group in (self._built_in, self._saved)
            for index in range(group.count())
        ]

    def update_view(self, view: SidebarView) -> None:
        """Show ``view``."""
        if view == self._view:
            return
        previous, self._view = self._view, view
        if previous is None or previous.built_in != view.built_in:
            self._fill(self._built_in, view.built_in)
        if previous is None or previous.saved != view.saved:
            self._fill(self._saved, view.saved)
        self._saved_label.setText(view.saved_group)
        self.rename_button.setEnabled(view.can_rename)
        self.delete_button.setEnabled(view.can_delete)
        self.use_button.setEnabled(view.can_use)
        self._note.setText(view.note)

    def _fill(self, layout: QVBoxLayout, entries: tuple[PresetEntry, ...]) -> None:
        while layout.count():
            widget = layout.takeAt(0).widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()
        for entry in entries:
            button = PresetButton(entry)
            button.clicked.connect(lambda checked=False, key=entry.key: self._clicked(key))
            layout.addWidget(button)

    def _clicked(self, key: str) -> None:
        # The view decides which entry is the draft: undo Qt's own toggle until it says so.
        for button in self.buttons():
            button.setChecked(button.entry.selected)
        self.chosen.emit(key)
