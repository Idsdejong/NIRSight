"""The protocol editor: a grid with a row of inputs per trigger value (value, name, role, duration,
groups) and a remove button, as in the design.

It renders an ``EditorView`` and emits each finished edit (``editingFinished``, a role chosen, a
row removed) as a draft ``Edit``; it holds no protocol of its own. Rows are rebuilt only when their
number changes, and a refresh never writes into the input that has focus, so typing is never
overwritten.
"""

from __future__ import annotations

from functools import partial

from PySide6.QtCore import QSignalBlocker, QSize, Qt, Signal
from PySide6.QtWidgets import (
    QGridLayout,
    QLineEdit,
    QWidget,
)

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.session.draft import Column, EditCell, RemoveRow
from fnirs_analyses.app.views.session.protocol import COLUMN_TITLES, EditorView
from fnirs_analyses.app.widgets.combo import ComboBox
from fnirs_analyses.app.widgets.icons import Icon, icon_image
from fnirs_analyses.app.widgets.labels import font, label
from fnirs_analyses.app.widgets.outlined import ToolButton as QToolButton

COLUMNS = tuple(Column)
VALUE_PX = 64
ROLE_PX = 128
DURATION_PX = 96
STRETCH = {Column.NAME: 3, Column.GROUPS: 2}
MONO = (Column.VALUE, Column.DURATION)


class ProtocolEditor(QWidget):
    """The editor grid, rendering an ``EditorView``; ``edited`` carries each ``Edit``."""

    edited = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(8)
        self._grid.setVerticalSpacing(6)
        for index, title in enumerate(COLUMN_TITLES):
            self._grid.addWidget(label(title, tone="muted", px=TOKENS.small_px), 0, index)
        for index, column in enumerate(COLUMNS):
            self._grid.setColumnStretch(index, STRETCH.get(column, 0))
        self._rows: list[tuple[dict[Column, QWidget], QToolButton]] = []
        self._roles: tuple[str, ...] = ()
        self._view: EditorView | None = None

    @property
    def view(self) -> EditorView | None:
        """Return the view shown."""
        return self._view

    @property
    def row_count(self) -> int:
        """Return the number of rows shown."""
        return len(self._rows)

    def cell(self, row: int, column: Column) -> QWidget:
        """Return the input of a cell, for tests: a ``QLineEdit``, or a ``ComboBox`` for the
        role."""
        return self._rows[row][0][column]

    def remove_button(self, row: int) -> QToolButton:
        """Return a row's remove button, for tests."""
        return self._rows[row][1]

    def update_view(self, view: EditorView) -> None:
        """Show ``view``."""
        if view == self._view:
            return
        if len(view.rows) != len(self._rows) or view.roles != self._roles:
            self._roles = view.roles
            self._rebuild(len(view.rows))
        self._view = view
        for (cells, _), row in zip(self._rows, view.rows, strict=True):
            for column, text, problem in zip(COLUMNS, row.cells, row.problems, strict=True):
                _show_cell(cells[column], text, problem)

    # building

    def _rebuild(self, n_rows: int) -> None:
        for cells, remove in self._rows:
            for widget in (*cells.values(), remove):
                self._grid.removeWidget(widget)
                widget.hide()  # deleted on the next event-loop pass; never shown meanwhile
                widget.deleteLater()
        self._rows = [self._add_row(index) for index in range(n_rows)]

    def _add_row(self, index: int) -> tuple[dict[Column, QWidget], QToolButton]:
        cells: dict[Column, QWidget] = {}
        for position, column in enumerate(COLUMNS):
            widget = (
                self._role_input(index)
                if column is Column.ROLE
                else self._text_input(index, column)
            )
            widget.setProperty("cell", True)
            cells[column] = widget
            self._grid.addWidget(widget, index + 1, position)
        remove = QToolButton()
        remove.setObjectName("iconButton")
        remove.setProperty("cell", True)
        remove.setFixedSize(TOKENS.cell_height, TOKENS.cell_height)
        remove.setIconSize(QSize(14, 14))
        remove.setIcon(icon_image(Icon.REMOVE, TOKENS.text_muted, 14))
        remove.setToolTip("Remove this value")
        remove.clicked.connect(partial(self.edited.emit, RemoveRow(index)))
        self._grid.addWidget(remove, index + 1, len(COLUMNS))
        return cells, remove

    def _text_input(self, index: int, column: Column) -> QLineEdit:
        field = QLineEdit()
        field.setFont(font(mono=column in MONO))
        if column is Column.VALUE:
            field.setFixedWidth(VALUE_PX)
        elif column is Column.DURATION:
            field.setFixedWidth(DURATION_PX)
        field.editingFinished.connect(partial(self._finished, index, column))
        return field

    def _role_input(self, index: int) -> ComboBox:
        combo = ComboBox()
        combo.setFixedWidth(ROLE_PX)
        combo.addItems(list(self._roles))
        combo.activated.connect(partial(self._role_chosen, index))
        return combo

    # user actions

    def _finished(self, index: int, column: Column) -> None:
        field = self._rows[index][0][column]
        self._emit_if_changed(index, column, field.text())

    def _role_chosen(self, index: int, choice: int) -> None:
        self._emit_if_changed(index, Column.ROLE, self._roles[choice])

    def _emit_if_changed(self, index: int, column: Column, text: str) -> None:
        if self._view is None or self._view.rows[index].cells[COLUMNS.index(column)] == text:
            return
        self.edited.emit(EditCell(index, column, text))


def _show_cell(widget: QWidget, text: str, problem: str) -> None:
    """Show ``text`` (unless the user is typing there) and mark ``problem``."""
    with QSignalBlocker(widget):
        if isinstance(widget, ComboBox):
            widget.setCurrentIndex(widget.findText(text, Qt.MatchFlag.MatchExactly))
        elif not widget.hasFocus() and widget.text() != text:
            widget.setText(text)
    set_invalid(widget, problem)


def set_invalid(widget: QWidget, problem: str) -> None:
    """Mark ``widget`` invalid with ``problem`` as its tooltip; ``""`` clears it."""
    widget.setToolTip(problem)
    if bool(widget.property("invalid")) != bool(problem):
        widget.setProperty("invalid", bool(problem))
        widget.style().unpolish(widget)
        widget.style().polish(widget)
