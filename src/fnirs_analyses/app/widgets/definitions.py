"""Definition list: muted terms and their texts in a two-column grid, with a muted note per row."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QLabel, QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.common import Definition
from fnirs_analyses.app.widgets.labels import label, rich_text


class Definitions(QWidget):
    """Rows of ``Definition``; ``px`` is the text size."""

    def __init__(self, px: int = TOKENS.small_px, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._px = px
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(12)
        self._grid.setVerticalSpacing(6)
        self._grid.setColumnStretch(1, 1)
        self._rows: list[tuple[QLabel, QLabel]] = []
        self._view: tuple[Definition, ...] | None = None

    @property
    def view(self) -> tuple[Definition, ...] | None:
        """Return the definitions shown."""
        return self._view

    def update_view(self, definitions: Sequence[Definition]) -> None:
        """Show ``definitions``; a text may hold line breaks."""
        definitions = tuple(definitions)
        if definitions == self._view:
            return
        self._view = definitions
        while len(self._rows) < len(definitions):
            self._add_row()
        for index, (term, text) in enumerate(self._rows):
            shown = index < len(definitions)
            term.setVisible(shown)
            text.setVisible(shown)
            if shown:
                definition = definitions[index]
                term.setText(definition.term)
                html = rich_text(definition.text, muted_note=definition.note)
                text.setText(html.replace("\n", "<br>"))

    def _add_row(self) -> None:
        row = len(self._rows)
        term = label(tone="muted", px=self._px)
        text = label(px=self._px, wrap=True, rich=True)
        self._grid.addWidget(term, row, 0, Qt.AlignmentFlag.AlignTop)
        self._grid.addWidget(text, row, 1, Qt.AlignmentFlag.AlignTop)
        self._rows.append((term, text))
