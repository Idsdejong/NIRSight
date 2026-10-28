"""Chip: a muted label, a value and muted details in a rounded box, as in the header."""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QHBoxLayout, QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.widgets.labels import label


class Chip(QFrame):
    """A chip: ``label`` (muted), the value (mono when ``mono``) and details (muted)."""

    def __init__(self, label_text: str, *, mono: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("chip")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.setSpacing(8)
        self._label = label(label_text, tone="muted")
        self._value = label(px=TOKENS.small_px if mono else None, mono=mono)
        self._details = label(tone="muted")
        for widget in (self._label, self._value, self._details):
            layout.addWidget(widget)

    @property
    def value(self) -> str:
        """Return the value shown."""
        return self._value.text()

    @property
    def details(self) -> str:
        """Return the details shown."""
        return self._details.text()

    def set_text(self, value: str, details: str = "") -> None:
        """Show ``value`` and ``details``; empty details are hidden."""
        if value != self._value.text():
            self._value.setText(value)
        if details != self._details.text():
            self._details.setText(details)
        self._details.setVisible(bool(details))
