"""The Pipeline tab: the preset list in the sidebar; the draft's stage cards with "+ Add stage",
its frequency response and the actions (docs/program/ui.md "Pipeline").

``PresetEditing`` carries the actions out; the saved presets are shared with the header
(``TabContext.presets``). Only "Use as view preset" and "Apply and recompute" reach the session
(``SetViewPreset``), which recomputes the history.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import QHBoxLayout, QMenu, QVBoxLayout, QWidget

from fnirs_analyses.app.tabs.base import Tab, TabContext, page_layout
from fnirs_analyses.app.tabs.pipeline.editing import PresetEditing
from fnirs_analyses.app.tabs.pipeline.sidebar import PresetSidebar
from fnirs_analyses.app.tabs.pipeline.stage_card import StageCard
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.pipeline import ActionsView, PipelineView, pipeline_view
from fnirs_analyses.app.views.pipeline.draft import AddStage
from fnirs_analyses.app.views.pipeline.response import ResponseView
from fnirs_analyses.app.views.pipeline.stages import AddChoice, StageCardView
from fnirs_analyses.app.widgets.card import Card
from fnirs_analyses.app.widgets.labels import label, page_title
from fnirs_analyses.app.widgets.legend import Legend
from fnirs_analyses.app.widgets.outlined import PushButton as QPushButton
from fnirs_analyses.app.widgets.plot import Plot
from fnirs_analyses.app.widgets.responsive import ResponsiveRow
from fnirs_analyses.app.widgets.status import StatusList
from fnirs_analyses.session.snapshot import Snapshot

COLUMNS_BREAKPOINT_PX = 980  # the stage cards beside the response and actions from this width


class ResponseCard(Card):
    """The frequency response: a legend of the stages and one of the chains, the plot and a
    muted line per stage without a response."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Frequency response", parent=parent)
        self.body.setSpacing(6)
        self.legend = Legend()
        self.chain_legend = Legend()
        self.plot = Plot()
        self.plot.setObjectName("")  # inside this card, not a card of its own
        self._notes = label(tone="muted", px=TOKENS.small_px, wrap=True)
        for legend in (self.legend, self.chain_legend):
            row = QHBoxLayout()
            row.addWidget(legend)
            row.addStretch(1)
            self.body.addLayout(row)
        self.body.addWidget(self.plot)
        self.body.addWidget(self._notes)
        self._view: ResponseView | None = None

    @property
    def view(self) -> ResponseView | None:
        """Return the view shown."""
        return self._view

    def update_view(self, view: ResponseView) -> None:
        """Show ``view``."""
        if view is self._view:
            return
        self._view = view
        self.set_context(view.context)
        self.legend.update_view(view.legend)
        self.chain_legend.update_view(view.chain_legend)
        self.plot.update_view(view.plot)
        self._notes.setText("\n".join(view.notes))
        self._notes.setVisible(bool(view.notes))


class ActionsCard(Card):
    """The draft's state and Revert, Save as…, Save and "Apply and recompute"."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Preset", parent=parent)
        self.state = StatusList()
        self.error = StatusList()
        self.body.addWidget(self.state)
        self.body.addWidget(self.error)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        self.revert_button = QPushButton("Revert")
        self.save_as_button = QPushButton("Save as…")
        self.save_button = QPushButton("Save")
        self.apply_button = QPushButton("Apply and recompute")
        self.apply_button.setProperty("primary", True)
        for button in (self.revert_button, self.save_as_button, self.save_button):
            row.addWidget(button)
        row.addWidget(self.apply_button)
        self.body.addLayout(row)

    def update_view(self, view: ActionsView, error: object) -> None:
        """Show ``view`` and the last file ``error`` (a ``StatusLineView`` or None)."""
        self.state.update_view((view.state,))
        self.error.update_view(() if error is None else (error,))
        self.error.setVisible(error is not None)
        self.revert_button.setEnabled(view.can_revert)
        self.save_button.setEnabled(view.can_save)
        self.apply_button.setEnabled(view.can_apply)
        self.apply_button.setToolTip(view.apply_tip)


class PipelineTab(Tab):
    """The Pipeline tab, rendering a ``PipelineView``. The draft starts as the session's view
    preset; editing it never changes the session until it is applied."""

    freezes = False

    def __init__(self, context: TabContext) -> None:
        super().__init__()
        self._context = context
        self._presets = context.presets
        self._editing = PresetEditing(context.submit, self._presets, self)
        self._snapshot: Snapshot | None = None
        self._view: PipelineView | None = None
        self.sidebar = PresetSidebar()
        column = page_layout(self, self.sidebar)
        title_row = QHBoxLayout()
        title_row.setSpacing(14)
        self._title = page_title("")
        self._context_label = label(tone="muted")
        title_row.addWidget(self._title)
        title_row.addWidget(self._context_label)
        title_row.addStretch(1)
        column.addLayout(title_row)
        self.cards: list[StageCard] = []
        self._cards_layout = QVBoxLayout()
        self._cards_layout.setSpacing(10)
        self.add_button = QPushButton("+ Add stage")
        self._add_menu = QMenu(self.add_button)
        self.add_button.setMenu(self._add_menu)
        stages = QWidget()
        stages_layout = QVBoxLayout(stages)
        stages_layout.setContentsMargins(0, 0, 0, 0)
        stages_layout.setSpacing(10)
        stages_layout.addLayout(self._cards_layout)
        add_row = QHBoxLayout()
        add_row.addWidget(self.add_button)
        add_row.addStretch(1)
        stages_layout.addLayout(add_row)
        stages_layout.addStretch(1)
        self.response = ResponseCard()
        self.actions = ActionsCard()
        side = QWidget()
        side_layout = QVBoxLayout(side)
        side_layout.setContentsMargins(0, 0, 0, 0)
        side_layout.setSpacing(TOKENS.card_gap)
        side_layout.addWidget(self.response)
        side_layout.addWidget(self.actions)
        side_layout.addStretch(1)
        row = ResponsiveRow(COLUMNS_BREAKPOINT_PX, TOKENS.card_gap)
        row.add(stages, 1)
        row.add(side, 1)
        column.addWidget(row)
        column.addStretch(1)
        self._connect()

    @property
    def view(self) -> PipelineView | None:
        """Return the view shown."""
        return self._view

    @property
    def editing(self) -> PresetEditing:
        """Return the preset editing, for tests."""
        return self._editing

    def update_snapshot(self, snapshot: Snapshot) -> None:
        """Show ``snapshot``."""
        self._snapshot = snapshot
        self._editing.follow(snapshot.settings.view_preset)
        self._show()

    def update_view(self, view: PipelineView) -> None:
        """Show ``view``."""
        previous, self._view = self._view, view
        self.sidebar.update_view(view.sidebar)
        self._title.setText(view.title)
        self._context_label.setText(view.context)
        self._update_cards(view.cards)
        if previous is None or previous.add != view.add:
            self._fill_add_menu(view.add)
        self.response.update_view(view.response)
        self.actions.update_view(view.actions, view.error)

    def unsaved_changes(self) -> str:
        """Return which preset has unsaved changes, or ``""``."""
        draft = self._editing.draft
        if draft is None or not draft.unsaved:
            return ""
        return f"Preset {draft.preset.name} has unsaved changes."

    # building and refreshing

    def _connect(self) -> None:
        editing, sidebar, actions = self._editing, self.sidebar, self.actions
        sidebar.chosen.connect(lambda key: self._act(editing.choose, key))
        sidebar.new.connect(lambda: self._act(editing.new))
        sidebar.rename.connect(lambda: self._act(editing.rename))
        sidebar.delete.connect(lambda: self._act(editing.delete))
        sidebar.use.connect(lambda: self._act(editing.apply))
        actions.revert_button.clicked.connect(lambda: self._act(editing.revert))
        actions.save_as_button.clicked.connect(lambda: self._act(editing.save_as))
        actions.save_button.clicked.connect(lambda: self._act(editing.save))
        actions.apply_button.clicked.connect(lambda: self._act(editing.apply))
        self._presets.changed.connect(self._show)

    def _update_cards(self, cards: tuple[StageCardView, ...]) -> None:
        layouts = [card.layout for card in cards]
        if layouts != [card.view.layout for card in self.cards]:
            for card in self.cards:
                self._cards_layout.removeWidget(card)
                card.hide()
                card.deleteLater()
            self.cards = []
            for view in cards:
                card = StageCard(view)
                card.edited.connect(lambda edit: self._act(self._editing.edit, edit))
                self._cards_layout.addWidget(card)
                self.cards.append(card)
            return
        for card, view in zip(self.cards, cards, strict=True):
            card.update_view(view)

    def _fill_add_menu(self, choices: tuple[AddChoice, ...]) -> None:
        self._add_menu.clear()
        for choice in choices:
            action = self._add_menu.addAction(choice.label)
            action.triggered.connect(
                lambda checked=False, kind=choice.kind: self._act(
                    self._editing.edit, AddStage(kind)
                )
            )
        self.add_button.setEnabled(bool(choices))

    def _show(self) -> None:
        draft = self._editing.draft
        if self._snapshot is None or draft is None:
            return
        self.update_view(
            pipeline_view(
                self._snapshot,
                draft,
                self._presets.files,
                self._presets.folder,
                self._editing.error,
            )
        )

    def _act(self, action: Callable[..., object], *args: object) -> None:
        action(*args)
        self._show()
