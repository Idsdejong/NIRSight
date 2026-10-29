"""Segmented control: a row of exclusive buttons, e.g. the replay speeds."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QWidget,
)

from fnirs_analyses.app.widgets.outlined import ToolButton as QToolButton


class Segmented(QFrame):
    """Exclusive buttons; ``selected`` carries the index the user clicked.

    ``set_selected`` changes the checked button without emitting ``selected``.
    """

    selected = Signal(int)

    def __init__(self, labels: Sequence[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("segmented")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)
        self._group = QButtonGroup(self)
        self._buttons: list[QToolButton] = []
        for index, text in enumerate(labels):
            button = QToolButton()
            button.setText(text)
            button.setCheckable(True)
            self._group.addButton(button, index)
            layout.addWidget(button)
            self._buttons.append(button)
        self._group.idClicked.connect(self.selected.emit)

    def button(self, index: int) -> QToolButton:
        """Return the button at ``index``."""
        return self._buttons[index]

    @property
    def selected_index(self) -> int | None:
        """Return the checked button's index, or None."""
        index = self._group.checkedId()
        return None if index < 0 else index

    def set_selected(self, index: int | None) -> None:
        """Check the button at ``index``; None checks none."""
        if index == self.selected_index:
            return
        if index is None:
            self._group.setExclusive(False)
            for button in self._buttons:
                button.setChecked(False)
            self._group.setExclusive(True)
        else:
            self._buttons[index].setChecked(True)
