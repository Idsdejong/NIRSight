"""Card: a framed section with a title row (title left, muted context right) and a body."""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.widgets.labels import SEMIBOLD, label

BODY_SPACING = 12


class Card(QFrame):
    """A card; add content to ``body``. ``context_mono`` sets the context in the mono font.

    ``header`` is the title row (title, stretch, context), for cards that add a subtitle or a
    legend to it.
    """

    def __init__(
        self,
        title: str,
        context: str = "",
        *,
        context_mono: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        outer = QVBoxLayout(self)
        padding = TOKENS.card_padding
        outer.setContentsMargins(padding, padding, padding, padding)
        outer.setSpacing(BODY_SPACING)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.header = row
        self._title = label(title, px=TOKENS.card_title_px, weight=SEMIBOLD)
        self._context = label(context, tone="muted", px=TOKENS.small_px, mono=context_mono)
        row.addWidget(self._title)
        row.addStretch(1)
        row.addWidget(self._context)
        outer.addLayout(row)
        self.body = QVBoxLayout()
        self.body.setSpacing(BODY_SPACING)
        outer.addLayout(self.body)

    @property
    def title(self) -> str:
        """Return the title."""
        return self._title.text()

    @property
    def context(self) -> str:
        """Return the context text."""
        return self._context.text()

    def set_title(self, text: str) -> None:
        """Set the title."""
        if text != self._title.text():
            self._title.setText(text)

    def set_context(self, text: str) -> None:
        """Set the muted context at the right of the title row."""
        if text != self._context.text():
            self._context.setText(text)
