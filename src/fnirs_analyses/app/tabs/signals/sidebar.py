"""Signals controls: radios, measure checks and the shared pair list."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import QButtonGroup, QCheckBox, QFrame, QRadioButton, QVBoxLayout

from fnirs_analyses.app.tabs.base import TabContext, sidebar_layout
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.pairs import deselect, select
from fnirs_analyses.app.views.signals.choice import KIND_LABELS, SignalKind, SignalsChoice
from fnirs_analyses.app.views.signals.sidebar import SignalsSidebarView
from fnirs_analyses.app.widgets.labels import label, section_label
from fnirs_analyses.app.widgets.pair_list import PairList


class SignalsSidebar(QFrame):
    """Render the sidebar and emit immutable GUI choices; pair edits go to SharedPairs."""

    choice_changed = Signal(object)

    def __init__(self, context: TabContext) -> None:
        super().__init__()
        self._context = context
        self._choice = SignalsChoice()
        column = sidebar_layout(self)
        signals = QVBoxLayout()
        signals.setSpacing(2)
        signals.addWidget(section_label("Signal"))
        self.kinds: dict[SignalKind, QRadioButton] = {}
        self._reasons = {}
        self._group = QButtonGroup(self)
        for kind, text in KIND_LABELS.items():
            button = QRadioButton(text)
            self._group.addButton(button)
            self.kinds[kind] = button
            signals.addWidget(button)
            reason = label(tone="muted", px=TOKENS.small_px, wrap=True)
            reason.hide()
            self._reasons[kind] = reason
            signals.addWidget(reason)
            button.clicked.connect(lambda checked=False, kind=kind: self._emit(kind=kind))
        self.filtered = QCheckBox("Filtered by preset")
        self.filtered.clicked.connect(lambda checked: self._emit(filtered=checked))
        signals.addWidget(self.filtered)
        column.addLayout(signals)
        show = QVBoxLayout()
        show.setSpacing(2)
        show.addWidget(section_label("Show"))
        self._measures = QVBoxLayout()
        show.addLayout(self._measures)
        column.addLayout(show)
        self.measures: dict[str, QCheckBox] = {}
        pairs = QVBoxLayout()
        heading = section_label("Pairs")
        pairs.addWidget(heading)
        self.count = label(tone="muted", px=TOKENS.small_px)
        pairs.addWidget(self.count)
        self.pairs = PairList()
        pairs.addWidget(self.pairs, 1)
        self.note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        pairs.addWidget(self.note)
        column.addLayout(pairs, 1)
        self.pairs.toggled.connect(lambda pair, selected: self._pairs((pair,), selected))
        self.pairs.bulk.connect(self._pairs)

    def update_view(self, view: SignalsSidebarView, choice: SignalsChoice) -> None:
        """Show available controls while retaining choices for unavailable taps."""
        self._choice = choice
        for option in view.kinds:
            button = self.kinds[option.kind]
            with QSignalBlocker(button):
                button.setChecked(option.kind == view.kind)
                button.setEnabled(option.enabled)
                button.setToolTip(option.reason)
            self._reasons[option.kind].setText(option.reason)
            self._reasons[option.kind].setVisible(not option.enabled and bool(option.reason))
        with QSignalBlocker(self.filtered):
            self.filtered.setChecked(view.filtered)
            self.filtered.setEnabled(view.can_filter)
            self.filtered.setToolTip(view.filter_reason)
        if tuple(self.measures) != tuple(item.measure for item in view.measures):
            while self._measures.count():
                widget = self._measures.takeAt(0).widget()
                widget.hide()
                widget.deleteLater()
            self.measures = {}
            for option in view.measures:
                check = QCheckBox(option.label)
                check.clicked.connect(
                    lambda checked, measure=option.measure: self._measure(measure, checked)
                )
                self.measures[option.measure] = check
                self._measures.addWidget(check)
        for option in view.measures:
            check = self.measures[option.measure]
            with QSignalBlocker(check):
                check.setChecked(option.shown)
        self.count.setText(view.count)
        self.note.setText(view.note)
        self.pairs.update_view(view.pairs)

    def _emit(self, **changes: object) -> None:
        self.choice_changed.emit(replace(self._choice, **changes))

    def _measure(self, measure: str, shown: bool) -> None:
        hidden = self._choice.hidden_measures
        self._emit(hidden_measures=hidden - {measure} if shown else hidden | {measure})

    def _pairs(self, pairs: tuple[str, ...], selected: bool) -> None:
        edit = select if selected else deselect
        self._context.pairs.set(edit(self._context.pairs.selection, pairs))
