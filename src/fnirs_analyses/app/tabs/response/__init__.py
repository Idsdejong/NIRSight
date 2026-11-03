"""Response tab: event averages per condition over the ROI, which the Channels table builds from
the selection shared with Signals and Quality (docs/program/ui.md "Response")."""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout

from fnirs_analyses.app.tabs.base import Tab, TabContext, page_layout, title_row
from fnirs_analyses.app.tabs.response.cards import AveragesCard, ChannelsCard
from fnirs_analyses.app.tabs.response.sidebar import ResponseSidebar
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.pairs import toggle
from fnirs_analyses.app.views.response import ResponseView, response_view
from fnirs_analyses.app.views.response.choice import ResponseChoice
from fnirs_analyses.app.widgets.labels import label
from fnirs_analyses.app.widgets.outlined import PushButton as QPushButton
from fnirs_analyses.session.snapshot import Snapshot


class ResponseTab(Tab):
    """Render the Response view; a channel click toggles the pair in the shared selection."""

    def __init__(self, context: TabContext) -> None:
        super().__init__()
        self._pairs = context.pairs
        self._choice = ResponseChoice()
        self._snapshot: Snapshot | None = None
        self._view: ResponseView | None = None
        self.sidebar = ResponseSidebar()
        column = page_layout(self, self.sidebar)
        row, self._context = title_row("Response")
        self._context.setWordWrap(True)
        row.setStretch(1, 1)
        row.setStretch(2, 0)
        column.addLayout(row)
        empty_row = QHBoxLayout()
        self.empty = label(tone="muted", wrap=True)
        self.action = QPushButton()
        self.action.setProperty("link", True)
        self.action.clicked.connect(lambda: context.show_tab("Session"))
        empty_row.addWidget(self.empty, 1)
        empty_row.addWidget(self.action)
        column.addLayout(empty_row)
        self.channels = ChannelsCard()
        self.averages = AveragesCard()
        # The averages first: the table lists every pair, which pushes them far down on a large
        # montage. M12.5 puts the Map and Channels cards in one row (docs/development/plans).
        column.addWidget(self.averages)
        column.addWidget(self.channels)
        column.addStretch(1)
        column.setSpacing(TOKENS.card_gap)
        self.sidebar.choice_changed.connect(self._choose)
        self.channels.row_activated.connect(self._activate)
        self._pairs.changed.connect(self._selection_changed)

    @property
    def view(self) -> ResponseView | None:
        """Return the view shown."""
        return self._view

    def update_snapshot(self, snapshot: Snapshot) -> None:
        """Hold and render the latest visible snapshot."""
        self._snapshot = snapshot
        self._render()

    def _render(self) -> None:
        if self._snapshot is None:
            return
        view = response_view(self._snapshot, self._choice, self._pairs.selection)
        if view == self._view:
            return
        self._view = view
        self._context.setText(view.context)
        self.empty.setText(view.empty)
        self.empty.setVisible(bool(view.empty))
        self.action.setText(view.action)
        self.action.setVisible(bool(view.action))
        self.channels.update_view(view.channels, view.channels_note)
        self.averages.setVisible(view.averages is not None)
        if view.averages is not None:
            self.averages.update_view(view.averages)

    def _choose(self, choice: ResponseChoice) -> None:
        self._choice = choice
        self._render()

    def _activate(self, row: int) -> None:
        if self._view is not None and 0 <= row < len(self._view.row_pairs):
            self._pairs.set(toggle(self._pairs.selection, self._view.row_pairs[row]))

    def _selection_changed(self) -> None:
        if self.isVisible():
            self._render()
