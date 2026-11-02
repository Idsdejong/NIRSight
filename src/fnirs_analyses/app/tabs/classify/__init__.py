"""The Classify tab: a sidebar with the model, then the Now and Checks cards, the strip of the last
2 minutes and the scores (docs/program/ui.md "Classify").

Each card renders its part of ``ClassifyView``; to add a card, see ``app/views/classify``.
"""

from __future__ import annotations

from fnirs_analyses.app.tabs.base import Tab, TabContext, page_layout, title_row
from fnirs_analyses.app.tabs.classify.checks_card import ChecksCard
from fnirs_analyses.app.tabs.classify.now_card import NowCard
from fnirs_analyses.app.tabs.classify.scores_card import ScoresCard
from fnirs_analyses.app.tabs.classify.sidebar import ClassifySidebar
from fnirs_analyses.app.tabs.classify.strip_card import StripCard
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.classify import TITLE, ClassifyView, classify_view
from fnirs_analyses.app.widgets.responsive import ResponsiveRow
from fnirs_analyses.session.snapshot import Snapshot

TOP_ROW_BREAKPOINT_PX = 900  # Now and Checks side by side from this width


class ClassifyTab(Tab):
    """The Classify tab, rendering a ``ClassifyView``."""

    def __init__(self, context: TabContext) -> None:
        super().__init__()
        self.sidebar = ClassifySidebar(context)
        column = page_layout(self, self.sidebar)
        row, self._context = title_row(TITLE)
        column.addLayout(row)
        self.top_row = ResponsiveRow(TOP_ROW_BREAKPOINT_PX, TOKENS.card_gap)
        self.now = NowCard()
        self.checks = ChecksCard()
        self.top_row.add(self.now)
        self.top_row.add(self.checks)
        column.addWidget(self.top_row)
        self.strip = StripCard()
        self.scores = ScoresCard()
        column.addWidget(self.strip)
        column.addWidget(self.scores)
        column.addStretch(1)
        self._view: ClassifyView | None = None

    @property
    def view(self) -> ClassifyView | None:
        """Return the view shown."""
        return self._view

    def update_snapshot(self, snapshot: Snapshot) -> None:
        """Show ``snapshot``."""
        self.sidebar.show_models(snapshot)
        self.update_view(classify_view(snapshot))

    def update_view(self, view: ClassifyView) -> None:
        """Show ``view``."""
        if view == self._view:
            return
        self._view = view
        self._context.setText(view.context)
        self.sidebar.update_view(view.sidebar)
        self.now.update_view(view.now)
        parts = ((self.checks, view.checks), (self.strip, view.strip), (self.scores, view.scores))
        for card, part in parts:
            card.setVisible(part is not None)
            if part is not None:
                card.update_view(part)
