"""Response tab: the statistic on a montage map and in the Channels table, and event averages per
condition over the ROI, which a click on either builds from the selection shared with Signals
and Quality (docs/program/ui.md "Response").

Weights, contrast pages and the GLM settings are session settings: an edit is sent as
``SetResponse`` and shown at once, until a snapshot carries it (or other settings replace it).
"""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtWidgets import QHBoxLayout

from fnirs_analyses.app.tabs.base import Tab, TabContext, page_layout, title_row
from fnirs_analyses.app.tabs.response.cards import AveragesCard, ChannelsCard, MapCard
from fnirs_analyses.app.tabs.response.sidebar import ResponseSidebar
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.pairs import toggle
from fnirs_analyses.app.views.response import ResponseView, response_view
from fnirs_analyses.app.views.response.choice import ResponseChoice
from fnirs_analyses.app.views.response.conditions import (
    added_page,
    conditions_view,
    cycled,
    removed_page,
    task_conditions,
)
from fnirs_analyses.app.widgets.labels import label
from fnirs_analyses.app.widgets.outlined import PushButton as QPushButton
from fnirs_analyses.app.widgets.responsive import ResponsiveRow
from fnirs_analyses.session.commands import SetResponse
from fnirs_analyses.session.snapshot import ResponseSettings, Snapshot

MAP_ROW_PX = 820  # the map and the Channels table sit side by side from this width


class ResponseTab(Tab):
    """Render the Response view; a channel click toggles the pair in the shared selection."""

    def __init__(self, context: TabContext) -> None:
        super().__init__()
        self._pairs = context.pairs
        self._submit = context.submit
        self._pending: tuple[ResponseSettings, ResponseSettings] | None = None  # (sent, base)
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
        self.map = MapCard()
        self.channels = ChannelsCard()
        self.averages = AveragesCard()
        row = ResponsiveRow(MAP_ROW_PX, TOKENS.card_gap)
        row.add(self.map, 3)
        row.add(self.channels, 2)
        column.addWidget(row)
        column.addWidget(self.averages)
        column.addStretch(1)
        column.setSpacing(TOKENS.card_gap)
        self.sidebar.choice_changed.connect(self._choose)
        conditions = self.sidebar.conditions
        conditions.shown_toggled.connect(self._show_condition)
        conditions.weight_clicked.connect(self._cycle_weight)
        conditions.page_moved.connect(self._move_page)
        conditions.page_added.connect(self._add_page)
        conditions.page_removed.connect(self._remove_page)
        conditions.conjunction_toggled.connect(lambda on: self._choose_from(conjunction=on))
        self.sidebar.glm.settings_changed.connect(self._send)
        self.channels.row_activated.connect(self._activate)
        self.map.channel_clicked.connect(self._toggle)
        self._pairs.changed.connect(self._selection_changed)

    @property
    def view(self) -> ResponseView | None:
        """Return the view shown."""
        return self._view

    @property
    def settings(self) -> ResponseSettings | None:
        """Return the response settings shown: the last sent, else the snapshot's."""
        if self._pending is not None:
            return self._pending[0]
        return None if self._snapshot is None else self._snapshot.settings.response

    def update_snapshot(self, snapshot: Snapshot) -> None:
        """Hold and render the latest visible snapshot."""
        self._snapshot = snapshot
        if self._pending is not None and snapshot.settings.response != self._pending[1]:
            self._pending = None  # carried out, or replaced by other settings
        self._render()

    def _render(self) -> None:
        if self._snapshot is None:
            return
        snapshot = self._snapshot
        settings = self.settings
        self.sidebar.conditions.update_view(
            conditions_view(snapshot.settings.markers, snapshot.markers, settings, self._choice)
        )
        self.sidebar.glm.update_view(settings)
        view = response_view(snapshot, self._choice, self._pairs.selection)
        if view == self._view:
            return
        self._view = view
        self._context.setText(view.context)
        self.empty.setText(view.empty)
        self.empty.setVisible(bool(view.empty))
        self.action.setText(view.action)
        self.action.setVisible(bool(view.action))
        self.channels.update_view(view.channels, view.channels_note)
        self.map.update_view(view.map, view.map_legend, view.map_note)
        self.averages.setVisible(view.averages is not None)
        if view.averages is not None:
            self.averages.update_view(view.averages)

    def _choose(self, choice: ResponseChoice) -> None:
        self._choice = choice
        self._render()

    def _choose_from(self, **changes: object) -> None:
        self._choice = replace(self._choice, **changes)
        self.sidebar.update_view(self._choice)
        self._render()

    def _tasks(self) -> tuple[str, ...]:
        snapshot = self._snapshot
        return (
            () if snapshot is None else task_conditions(snapshot.settings.markers, snapshot.markers)
        )

    def _page(self) -> int:
        settings = self.settings
        n_pages = 1 if settings is None else len(settings.page_weights(self._tasks()))
        return min(self._choice.page, n_pages - 1)

    def _show_condition(self, value: str, shown: bool) -> None:
        if value in self._tasks():
            hidden = self._choice.hidden - {value} if shown else self._choice.hidden | {value}
            self._choose_from(hidden=hidden)
        else:
            rest = self._choice.shown_rest
            self._choose_from(shown_rest=rest | {value} if shown else rest - {value})

    def _cycle_weight(self, value: str) -> None:
        if self.settings is not None:
            self._send(cycled(self.settings, self._tasks(), self._page(), value))

    def _move_page(self, step: int) -> None:
        settings = self.settings
        if settings is not None:
            n_pages = len(settings.page_weights(self._tasks()))
            self._choose_from(page=min(max(self._page() + step, 0), n_pages - 1))

    def _add_page(self) -> None:
        if self.settings is not None:
            settings = added_page(self.settings, self._tasks())
            self._send(settings)
            self._choose_from(page=len(settings.pages) - 1)

    def _remove_page(self) -> None:
        if self.settings is not None:
            page = self._page()
            self._send(removed_page(self.settings, self._tasks(), page))
            self._choose_from(page=max(page - 1, 0))

    def _send(self, settings: ResponseSettings) -> None:
        """Send ``settings`` to the session and show them until a snapshot carries them."""
        if self._snapshot is None or settings == self.settings:
            return
        base = self._snapshot.settings.response if self._pending is None else self._pending[1]
        self._pending = (settings, base)
        self._submit(SetResponse(settings))
        self._render()

    def _activate(self, row: int) -> None:
        if self._view is not None and 0 <= row < len(self._view.row_pairs):
            self._toggle(self._view.row_pairs[row])

    def _toggle(self, pair: str) -> None:
        self._pairs.set(toggle(self._pairs.selection, pair))

    def _selection_changed(self) -> None:
        if self.isVisible():
            self._render()
