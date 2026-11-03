"""The Response sidebar: the event-average window, the band, earlier trials and HbT."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import QCheckBox, QDoubleSpinBox, QFrame, QGridLayout, QVBoxLayout

from fnirs_analyses.app.tabs.base import sidebar_layout
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.response.choice import SPREADS, ResponseChoice
from fnirs_analyses.app.widgets.labels import label, section_label
from fnirs_analyses.app.widgets.segmented import Segmented
from fnirs_analyses.core.epochs import EpochWindow

MAX_WINDOW_SECONDS = 120.0
WINDOW_NOTE = (
    "Each trial runs from the pre-onset window before its marker and is corrected by its mean "
    "there. The band shows from 3 trials on."
)


class ResponseSidebar(QFrame):
    """Emit a new ``ResponseChoice`` on every edit; the tab renders it."""

    choice_changed = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self._choice = ResponseChoice()
        column = sidebar_layout(self)
        average = QVBoxLayout()
        average.setSpacing(6)
        average.addWidget(section_label("Event average"))
        fields = QGridLayout()
        self.pre = _seconds_field(0.0, MAX_WINDOW_SECONDS - 1)
        self.full = _seconds_field(1.0, MAX_WINDOW_SECONDS)
        for row, (text, field) in enumerate(
            (("Pre-onset (s)", self.pre), ("Window (s)", self.full))
        ):
            fields.addWidget(label(text, tone="secondary", px=TOKENS.small_px), row, 0)
            fields.addWidget(field, row, 1)
        average.addLayout(fields)
        average.addWidget(label("Band", tone="secondary", px=TOKENS.small_px))
        self.spread = Segmented(tuple(text for _, text in SPREADS))
        average.addWidget(self.spread)
        self.earlier = QCheckBox("Earlier trials")
        self.hbt = QCheckBox("HbT")
        average.addWidget(self.earlier)
        average.addWidget(self.hbt)
        average.addWidget(label(WINDOW_NOTE, tone="muted", px=TOKENS.small_px, wrap=True))
        column.addLayout(average)
        column.addStretch(1)
        self.pre.editingFinished.connect(self._window)
        self.full.editingFinished.connect(self._window)
        self.spread.selected.connect(lambda index: self._emit(spread=SPREADS[index][0]))
        self.earlier.clicked.connect(lambda checked: self._emit(earlier_trials=checked))
        self.hbt.clicked.connect(lambda checked: self._emit(show_hbt=checked))
        self.update_view(self._choice)

    def update_view(self, choice: ResponseChoice) -> None:
        """Show ``choice`` without emitting."""
        self._choice = choice
        for field, value in (
            (self.pre, choice.window.pre_seconds),
            (self.full, choice.window.full_seconds),
        ):
            with QSignalBlocker(field):
                field.setValue(value)
        self.spread.set_selected(next(i for i, (s, _) in enumerate(SPREADS) if s is choice.spread))
        for check, value in ((self.earlier, choice.earlier_trials), (self.hbt, choice.show_hbt)):
            with QSignalBlocker(check):
                check.setChecked(value)

    def _window(self) -> None:
        pre, full = self.pre.value(), self.full.value()
        if full <= pre:  # keep the window valid: the other field follows
            if self.sender() is self.pre:
                full = min(pre + 1.0, MAX_WINDOW_SECONDS)
                pre = full - 1.0
            else:
                pre = max(full - 1.0, 0.0)
        window = EpochWindow(pre, full)
        if window != self._choice.window:
            self._emit(window=window)
        else:
            self.update_view(self._choice)

    def _emit(self, **changes: object) -> None:
        self._choice = replace(self._choice, **changes)
        self.update_view(self._choice)
        self.choice_changed.emit(self._choice)


def _seconds_field(low: float, high: float) -> QDoubleSpinBox:
    field = QDoubleSpinBox()
    field.setRange(low, high)
    field.setDecimals(1)
    field.setSingleStep(1.0)
    field.setKeyboardTracking(False)
    field.setFixedWidth(80)
    return field
