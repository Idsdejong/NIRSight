"""Tile: a big number with a muted suffix, a caption and a muted sub-caption."""

from __future__ import annotations

from html import escape

from PySide6.QtWidgets import QFrame, QVBoxLayout, QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.common import TileView
from fnirs_analyses.app.widgets.labels import label


class Tile(QFrame):
    """A tile rendering a ``TileView``."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("tile")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(2)
        self._number = label(rich=True)
        self._caption = label(tone="secondary")
        self._sub_caption = label(tone="muted", px=TOKENS.small_px, wrap=True)
        for widget in (self._number, self._caption, self._sub_caption):
            layout.addWidget(widget)
        layout.addStretch(1)
        self._view: TileView | None = None

    @property
    def view(self) -> TileView | None:
        """Return the view shown."""
        return self._view

    def update_view(self, view: TileView) -> None:
        """Show ``view``."""
        if view == self._view:
            return
        self._view = view
        number = (
            f'<span style="font-size: {TOKENS.tile_px}px; font-weight: 600;">'
            f"{escape(view.number)}</span>"
        )
        if view.suffix:
            number += (
                f' <span style="font-size: {TOKENS.body_px}px; color: {TOKENS.text_muted};">'
                f"{escape(view.suffix)}</span>"
            )
        self._number.setText(number)
        self._caption.setText(view.caption)
        self._sub_caption.setText(view.sub_caption)
