"""The strip card: title and legend, the class strip, and the summary under it."""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.classify.strip import StripView
from fnirs_analyses.app.widgets.card import Card
from fnirs_analyses.app.widgets.class_strip import ClassStrip
from fnirs_analyses.app.widgets.labels import label
from fnirs_analyses.app.widgets.legend import Legend


class StripCard(Card):
    """The strip card, rendering a ``StripView``."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("", parent=parent)
        self._subtitle = label(tone="muted", px=TOKENS.small_px)
        self.header.insertWidget(1, self._subtitle)
        self._legend = Legend()
        self.header.addWidget(self._legend)
        self.body.setSpacing(8)
        self._strip = ClassStrip()
        self.body.addWidget(self._strip)
        footer = QHBoxLayout()
        footer.setSpacing(16)
        self._summary = label(tone="secondary", px=TOKENS.small_px, wrap=True)
        self._note = label(tone="muted", px=TOKENS.small_px)
        footer.addWidget(self._summary, 1)
        footer.addWidget(self._note)
        self.body.addLayout(footer)
        self._view: StripView | None = None

    @property
    def strip(self) -> ClassStrip:
        """Return the strip widget, for tests."""
        return self._strip

    def update_view(self, view: StripView) -> None:
        """Show ``view``."""
        if view == self._view:
            return
        self._view = view
        self.set_title(view.title)
        self._subtitle.setText(view.subtitle)
        self._legend.update_view(view.legend)
        self._strip.update_view(view)
        self._summary.setText(view.summary)
        self._note.setText(view.note)
        self._note.setVisible(bool(view.note))
