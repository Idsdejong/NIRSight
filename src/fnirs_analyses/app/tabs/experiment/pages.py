"""The Experiment tab's setup page (the sidebar, Start, the last run and the order) and the
operator page shown while cues are on another monitor."""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QSpinBox, QWidget

from fnirs_analyses.app.tabs.base import page_layout, title_row
from fnirs_analyses.app.tabs.experiment.sidebar import ExperimentSidebar
from fnirs_analyses.app.views.experiment import SetupView
from fnirs_analyses.app.widgets.card import Card
from fnirs_analyses.app.widgets.labels import label
from fnirs_analyses.app.widgets.outlined import PushButton
from fnirs_analyses.app.widgets.table import Table

BUTTON_WIDTH = 160
MAX_COUNTDOWN_SECONDS = 600


class SetupPage(QWidget):
    """The sidebar beside Start and its countdown, why Start is off, the last run and the drawn
    order."""

    def __init__(self, sidebar: ExperimentSidebar) -> None:
        super().__init__()
        self.sidebar = sidebar
        column = page_layout(self, sidebar)
        row, _ = title_row("Experiment", "cue words from the marker map")
        column.addLayout(row)
        self.start_button = PushButton("Start")
        self.start_button.setProperty("primary", True)
        self.start_button.setFixedWidth(BUTTON_WIDTH)
        self.countdown_seconds = QSpinBox()
        self.countdown_seconds.setRange(0, MAX_COUNTDOWN_SECONDS)
        self.countdown_seconds.setSuffix(" s")
        self.countdown_seconds.setToolTip(
            "Seconds between Start and the run's first trigger, counted down on the cue screen; "
            "0 starts at once"
        )
        start_row = QHBoxLayout()
        start_row.addWidget(self.start_button)
        start_row.addWidget(label("Countdown", tone="secondary"))
        start_row.addWidget(self.countdown_seconds)
        start_row.addStretch(1)
        column.addLayout(start_row)
        self.start_note = label(tone="muted", wrap=True)
        column.addWidget(self.start_note)
        self.last = label(tone="secondary", wrap=True)
        column.addWidget(self.last)
        self.order_card = Card("Order")
        self.order = Table()
        self.order_card.body.addWidget(self.order)
        column.addWidget(self.order_card)
        column.addStretch(1)

    def update_view(self, view: SetupView) -> None:
        """Show ``view`` in the sidebar and the page."""
        self.sidebar.update_view(view)
        self.start_button.setEnabled(view.start_enabled)
        self.start_note.setText(view.start_note)
        self.order_card.set_context(view.summary)
        self.order.update_view(view.order)


class OperatorPage(QWidget):
    """What the operator sees while cues show on another monitor: progress and Stop."""

    def __init__(self) -> None:
        super().__init__()
        column = page_layout(self)
        row, _ = title_row("Running", "cues on the chosen monitor · Esc there stops too")
        column.addLayout(row)
        self.progress = label(tone="muted", mono=True)
        column.addWidget(self.progress)
        self.stop_button = PushButton("Stop")
        self.stop_button.setFixedWidth(BUTTON_WIDTH)
        column.addWidget(self.stop_button)
        column.addStretch(1)
