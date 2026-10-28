"""Status icons and status lists: an icon (check, warning, cross) with a label and a value. Color
is only on the icon; the words carry the meaning."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QLabel, QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.common import Status, StatusLineView
from fnirs_analyses.app.widgets.icons import Icon, IconWidget
from fnirs_analyses.app.widgets.labels import label, rich_text

STATUS_ICONS: dict[Status, tuple[Icon, str]] = {
    Status.GOOD: (Icon.CHECK, TOKENS.good),
    Status.WARNING: (Icon.WARNING, TOKENS.warning),
    Status.BAD: (Icon.CROSS, TOKENS.bad),
}


class StatusIcon(IconWidget):
    """The icon of a status, or nothing for None."""

    def set_status(self, status: Status | None) -> None:
        """Show the icon of ``status``."""
        if status is None:
            self.set_icon(None)
        else:
            self.set_icon(*STATUS_ICONS[status])


class StatusList(QWidget):
    """Status lines in a grid: icon, muted label, value; ``px`` is the text size."""

    def __init__(self, px: int = TOKENS.small_px, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._px = px
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(10)
        self._grid.setVerticalSpacing(7)
        self._grid.setColumnStretch(2, 1)
        self._rows: list[tuple[StatusIcon, QLabel, QLabel]] = []
        self._view: tuple[StatusLineView, ...] | None = None

    @property
    def view(self) -> tuple[StatusLineView, ...] | None:
        """Return the lines shown."""
        return self._view

    def update_view(self, lines: Sequence[StatusLineView]) -> None:
        """Show ``lines``."""
        lines = tuple(lines)
        if lines == self._view:
            return
        self._view = lines
        while len(self._rows) < len(lines):
            self._add_row()
        for index, (icon, term, value) in enumerate(self._rows):
            shown = index < len(lines)
            for widget in (icon, term, value):
                widget.setVisible(shown)
            if shown:
                line = lines[index]
                icon.set_status(line.status)
                term.setText(line.label)
                value.setText(rich_text(line.value, mono_prefix=line.mono))

    def _add_row(self) -> None:
        row = len(self._rows)
        icon = StatusIcon(14)
        term = label(tone="muted", px=self._px)
        value = label(px=self._px, wrap=True, rich=True)
        self._grid.addWidget(icon, row, 0, Qt.AlignmentFlag.AlignVCenter)
        self._grid.addWidget(term, row, 1)
        self._grid.addWidget(value, row, 2)
        self._rows.append((icon, term, value))
