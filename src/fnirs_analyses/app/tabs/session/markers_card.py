"""The Markers card: the draft's state, the value · name · role editor, the add buttons, its
problems, the unmapped values and a note.

The card renders a ``MarkersView`` and sends each edit as a signal; ``MarkersEditing`` carries it
out.
"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QWidget

from fnirs_analyses.app.tabs.session.markers_editor import MarkersEditor
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.session.draft import AddRow, AddValues
from fnirs_analyses.app.views.session.markers import MarkersView
from fnirs_analyses.app.widgets.card import Card
from fnirs_analyses.app.widgets.labels import label
from fnirs_analyses.app.widgets.outlined import PushButton as QPushButton
from fnirs_analyses.app.widgets.status import StatusList


def _button(text: str) -> QPushButton:
    button = QPushButton(text)
    button.setProperty("compact", True)
    return button


class MarkersCard(Card):
    """The Markers card, rendering a ``MarkersView``. Signal: ``edited(Edit)``."""

    edited = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Markers", "Names and roles for marker values", parent=parent)
        self._state = StatusList()
        self.body.addWidget(self._state)
        self.editor = MarkersEditor()
        self.editor.edited.connect(self.edited.emit)
        self.body.addWidget(self.editor)
        adds = QHBoxLayout()
        adds.setSpacing(8)
        self.add_button = _button("+ Add value")
        self.add_button.clicked.connect(lambda: self.edited.emit(AddRow()))
        self.add_unmapped_button = _button("")
        self.add_unmapped_button.clicked.connect(self._add_unmapped)
        adds.addWidget(self.add_button)
        adds.addWidget(self.add_unmapped_button)
        adds.addStretch(1)
        self.body.addLayout(adds)
        self._problems = StatusList()
        self.body.addWidget(self._problems)
        self._unmapped = label(tone="secondary", px=TOKENS.small_px, wrap=True)
        self._note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        self.body.addWidget(self._unmapped)
        self.body.addWidget(self._note)
        self.body.addStretch(1)
        self._view: MarkersView | None = None

    @property
    def view(self) -> MarkersView | None:
        """Return the view shown."""
        return self._view

    def update_view(self, view: MarkersView) -> None:
        """Show ``view``."""
        if view == self._view:
            return
        self._view = view
        self._state.setVisible(view.state is not None)
        if view.state is not None:
            self._state.update_view((view.state,))
        editor = view.editor
        self.editor.update_view(editor)
        self.add_unmapped_button.setText(f"Add unmapped values {', '.join(editor.add_values)}")
        self.add_unmapped_button.setVisible(bool(editor.add_values))
        self._problems.setVisible(bool(editor.problems))
        self._problems.update_view(editor.problems)
        self._unmapped.setText(view.unmapped)
        self._note.setText(view.note)

    def _add_unmapped(self) -> None:
        if self._view is not None and self._view.editor.add_values:
            self.edited.emit(AddValues(self._view.editor.add_values))
