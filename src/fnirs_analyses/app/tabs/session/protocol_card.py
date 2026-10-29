"""The protocol card: the protocol file combo with New, Save, Save as…, Revert and Delete, why the
last file action failed, the draft's state, its name and editor, the add buttons, its problems and
groups, the unlabelled values and a note.

The card renders a ``ProtocolView`` and sends what the user does as signals; ``ProtocolEditing``
carries the actions out.
"""

from __future__ import annotations

from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from fnirs_analyses.app.tabs.session.protocol_editor import ProtocolEditor, set_invalid
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.common import StatusLineView
from fnirs_analyses.app.views.session.draft import AddRow, AddValues, Rename
from fnirs_analyses.app.views.session.protocol import EditorView, ProtocolView
from fnirs_analyses.app.widgets.card import Card
from fnirs_analyses.app.widgets.combo import ComboBox
from fnirs_analyses.app.widgets.labels import label
from fnirs_analyses.app.widgets.outlined import PushButton as QPushButton
from fnirs_analyses.app.widgets.status import StatusList


def _button(text: str) -> QPushButton:
    button = QPushButton(text)
    button.setProperty("compact", True)
    return button


class ProtocolCard(Card):
    """The protocol card, rendering a ``ProtocolView``.

    Signals: ``chosen(int)`` (an index into the choices), ``edited(Edit)``, and ``new``, ``save``,
    ``save_as``, ``delete`` and ``revert``.
    """

    chosen = Signal(int)
    edited = Signal(object)
    new = Signal()
    save = Signal()
    save_as = Signal()
    delete = Signal()
    revert = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(
            "Protocol",
            "Names, roles and groups for trigger values · dataset-specific",
            parent=parent,
        )
        self.body.addLayout(self._build_file_row())
        self.body.addLayout(self._build_actions())
        self._error = StatusList()
        self._state = StatusList()
        self.body.addWidget(self._error)
        self.body.addWidget(self._state)
        self._name_row = QWidget()
        name_layout = QVBoxLayout(self._name_row)
        name_layout.setContentsMargins(0, 0, 0, 0)
        name_layout.setSpacing(4)
        name_layout.addWidget(label("Name", tone="secondary", px=TOKENS.small_px))
        self._name = QLineEdit()
        self._name.editingFinished.connect(self._renamed)
        name_layout.addWidget(self._name)
        self.body.addWidget(self._name_row)
        self.editor = ProtocolEditor()
        self.editor.edited.connect(self.edited.emit)
        self.body.addWidget(self.editor)
        self._add_row = QWidget()
        adds = QHBoxLayout(self._add_row)
        adds.setContentsMargins(0, 0, 0, 0)
        adds.setSpacing(8)
        self.add_button = _button("+ Add value")
        self.add_button.clicked.connect(lambda: self.edited.emit(AddRow()))
        self.add_unlabelled_button = _button("")
        self.add_unlabelled_button.clicked.connect(self._add_unlabelled)
        adds.addWidget(self.add_button)
        adds.addWidget(self.add_unlabelled_button)
        adds.addStretch(1)
        self.body.addWidget(self._add_row)
        self._problems = StatusList()
        self.body.addWidget(self._problems)
        self._groups = label(tone="secondary", px=TOKENS.small_px, wrap=True)
        self._unlabelled = label(tone="secondary", px=TOKENS.small_px)
        self._note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        for widget in (self._groups, self._unlabelled, self._note):
            self.body.addWidget(widget)
        self.body.addStretch(1)
        self._view: ProtocolView | None = None

    @property
    def view(self) -> ProtocolView | None:
        """Return the view shown."""
        return self._view

    @property
    def combo(self) -> ComboBox:
        """Return the protocol combo, for tests."""
        return self._combo

    @property
    def error(self) -> StatusList:
        """Return the error line, for tests."""
        return self._error

    @property
    def name_field(self) -> QLineEdit:
        """Return the protocol name field, for tests."""
        return self._name

    def update_view(self, view: ProtocolView) -> None:
        """Show ``view``."""
        if view == self._view:
            return
        refill = self._view is None or view.choices != self._view.choices
        self._view = view
        with QSignalBlocker(self._combo):
            if refill:
                self._combo.clear()
                self._combo.addItems([choice.label for choice in view.choices])
            self._combo.setCurrentIndex(view.selected)
        actions = view.actions
        self.save_button.setEnabled(actions.can_save)
        self.save_as_button.setEnabled(actions.can_save_as)
        self.revert_button.setEnabled(actions.can_revert)
        self.delete_button.setEnabled(actions.can_delete)
        _show_lines(self._error, view.error)
        _show_lines(self._state, view.state)
        self._show_editor(view.editor)
        self._unlabelled.setText(view.unlabelled)
        self._unlabelled.setVisible(bool(view.unlabelled))
        self._note.setText(view.note)

    def reset_selection(self) -> None:
        """Select the draft's entry again, after a choice that changed nothing."""
        if self._view is not None:
            with QSignalBlocker(self._combo):
                self._combo.setCurrentIndex(self._view.selected)

    # building

    def _build_file_row(self) -> QVBoxLayout:
        field = QVBoxLayout()
        field.setSpacing(4)
        field.addWidget(label("Protocol file", tone="secondary", px=TOKENS.small_px))
        self._combo = ComboBox()
        self._combo.activated.connect(self.chosen.emit)
        field.addWidget(self._combo)
        return field

    def _build_actions(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        self.new_button = _button("New")
        self.save_button = _button("Save")
        self.save_as_button = _button("Save as…")
        self.revert_button = _button("Revert")
        self.delete_button = _button("Delete")
        signals = (self.new, self.save, self.save_as, self.revert, self.delete)
        buttons = (
            self.new_button,
            self.save_button,
            self.save_as_button,
            self.revert_button,
            self.delete_button,
        )
        for button, signal in zip(buttons, signals, strict=True):
            button.clicked.connect(signal.emit)
            row.addWidget(button)
        row.addStretch(1)
        return row

    # refreshing

    def _show_editor(self, editor: EditorView | None) -> None:
        shown = editor is not None
        for widget in (self._name_row, self.editor, self._add_row, self._groups):
            widget.setVisible(shown)
        self._problems.setVisible(shown and bool(editor.problems))
        if editor is None:
            return
        if not self._name.hasFocus() and self._name.text() != editor.name:
            with QSignalBlocker(self._name):
                self._name.setText(editor.name)
        set_invalid(self._name, editor.name_problem)
        self.editor.update_view(editor)
        values = ", ".join(str(value) for value in editor.add_values)
        self.add_unlabelled_button.setText(f"Add unlabelled values {values}")
        self.add_unlabelled_button.setVisible(bool(editor.add_values))
        self._problems.update_view(editor.problems)
        self._groups.setText(editor.groups)

    # user actions

    def _renamed(self) -> None:
        editor = None if self._view is None else self._view.editor
        if editor is not None and self._name.text() != editor.name:
            self.edited.emit(Rename(self._name.text()))

    def _add_unlabelled(self) -> None:
        editor = None if self._view is None else self._view.editor
        if editor is not None and editor.add_values:
            self.edited.emit(AddValues(editor.add_values))


def _show_lines(lines: StatusList, line: StatusLineView | None) -> None:
    lines.setVisible(line is not None)
    if line is not None:
        lines.update_view((line,))
