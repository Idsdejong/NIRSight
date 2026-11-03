"""Signals tab: GUI choices and shared selection over the last held snapshot."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtWidgets import QVBoxLayout, QWidget

from fnirs_analyses.app.tabs.base import Tab, TabContext, page_layout
from fnirs_analyses.app.tabs.signals.cards import MarkersCard, StreamCard
from fnirs_analyses.app.tabs.signals.plots import SignalPlots
from fnirs_analyses.app.tabs.signals.sidebar import SignalsSidebar
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.signals import SignalsView, signals_view
from fnirs_analyses.app.views.signals.choice import SignalsChoice
from fnirs_analyses.app.widgets.responsive import ResponsiveRow
from fnirs_analyses.session.snapshot import Snapshot


class SignalsTab(Tab):
    """The signal viewer, rerendering held data immediately after a visible control edit."""

    def __init__(self, context: TabContext) -> None:
        super().__init__()
        self._choice = SignalsChoice()
        self._snapshot: Snapshot | None = None
        self._view: SignalsView | None = None
        self._pairs = context.pairs
        self.sidebar = SignalsSidebar(context)
        column = page_layout(self, self.sidebar)
        self.row = ResponsiveRow(960, TOKENS.card_gap)
        self.plots = SignalPlots()
        self.row.add(self.plots, 3)
        side = QWidget()
        side.setMinimumWidth(270)
        cards = QVBoxLayout(side)
        cards.setContentsMargins(0, 0, 0, 0)
        cards.setSpacing(TOKENS.card_gap)
        self.markers = MarkersCard()
        self.stream = StreamCard()
        cards.addWidget(self.markers)
        cards.addWidget(self.stream)
        cards.addStretch(1)
        self.row.add(side)
        column.addWidget(self.row)
        column.addStretch(1)
        self.sidebar.choice_changed.connect(self._choose)
        self.plots.window_changed.connect(
            lambda seconds: self._choose(replace(self._choice, window_seconds=seconds))
        )
        self._pairs.changed.connect(self._selection_changed)

    @property
    def view(self) -> SignalsView | None:
        """Return the rendered view."""
        return self._view

    def update_snapshot(self, snapshot: Snapshot) -> None:
        """Hold the latest visible snapshot and show its signal view."""
        self._snapshot = snapshot
        self.plots.follow(snapshot)
        self._render()

    def _render(self) -> None:
        if self._snapshot is None:
            return
        view = signals_view(self._snapshot, self._choice, self._pairs.selection)
        if view == self._view:
            return
        self._view = view
        self.sidebar.update_view(view.sidebar, self._choice)
        self.plots.update_view(view.plots, self._snapshot)
        self.markers.update_view(view.markers)
        self.stream.update_view(view.stream)

    def _choose(self, choice: SignalsChoice) -> None:
        self._choice = choice
        self._render()

    def _selection_changed(self) -> None:
        if self.isVisible():
            self._render()
