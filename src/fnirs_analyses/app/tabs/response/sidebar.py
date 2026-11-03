"""The Response sidebar: the map's statistic, measure, threshold and correction; the conditions
table with the contrast pages; the event-average window, the band, earlier trials and HbT; the
GLM settings.

The map and event-average choices are the sidebar's own (``choice_changed``); the conditions and
GLM sections emit their clicks and settings for the tab to apply.
"""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import QCheckBox, QDoubleSpinBox, QFrame, QGridLayout, QVBoxLayout

from fnirs_analyses.app.tabs.base import sidebar_layout
from fnirs_analyses.app.tabs.response.conditions import ConditionsSection, GlmSection
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.response.choice import MEASURES, SPREADS, ResponseChoice
from fnirs_analyses.app.views.response.statistics import (
    CORRECTION_NAMES,
    STATISTIC_NAMES,
    Correction,
    Statistic,
)
from fnirs_analyses.app.widgets.combo import ComboBox
from fnirs_analyses.app.widgets.labels import label, section_label
from fnirs_analyses.app.widgets.segmented import Segmented
from fnirs_analyses.core.epochs import EpochWindow

MAX_WINDOW_SECONDS = 120.0
MAX_THRESHOLD = 1000.0
WINDOW_NOTE = (
    "Each trial runs from the pre-onset window before its marker and is corrected by its mean "
    "there. The band shows from 3 trials on."
)
MAP_NOTE = (
    "Values from the minimum on are coloured, saturating at the maximum. A correction sets t's "
    "minimum from the p-values."
)
STATISTICS = tuple(Statistic)
CORRECTIONS = tuple(Correction)


class ResponseSidebar(QFrame):
    """Emit a new ``ResponseChoice`` on every edit; the tab renders it."""

    choice_changed = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self._choice = ResponseChoice()
        column = sidebar_layout(self)
        column.addLayout(self._map_section())
        self.conditions = ConditionsSection()
        column.addWidget(self.conditions)
        column.addLayout(self._average_section())
        self.glm = GlmSection()
        column.addWidget(self.glm)
        column.addStretch(1)
        self.update_view(self._choice)

    def _map_section(self) -> QVBoxLayout:
        section = QVBoxLayout()
        section.setSpacing(6)
        section.addWidget(section_label("Map"))
        section.addWidget(label("Statistic", tone="secondary", px=TOKENS.small_px))
        self.statistic = ComboBox()
        self.statistic.addItems([STATISTIC_NAMES[statistic] for statistic in STATISTICS])
        section.addWidget(self.statistic)
        section.addWidget(label("Measure", tone="secondary", px=TOKENS.small_px))
        self.measure = Segmented(tuple(text for _, text in MEASURES))
        section.addWidget(self.measure)
        fields = QGridLayout()
        self.minimum = _number_field(0.0, MAX_THRESHOLD, 2)
        self.maximum = _number_field(0.01, MAX_THRESHOLD, 2)
        for row, (text, field) in enumerate((("Minimum", self.minimum), ("Maximum", self.maximum))):
            fields.addWidget(label(text, tone="secondary", px=TOKENS.small_px), row, 0)
            fields.addWidget(field, row, 1)
        section.addLayout(fields)
        section.addWidget(label("Correction (t)", tone="secondary", px=TOKENS.small_px))
        self.correction = ComboBox()
        self.correction.addItems([CORRECTION_NAMES[correction] for correction in CORRECTIONS])
        section.addWidget(self.correction)
        alpha = QGridLayout()
        self.alpha = _number_field(0.001, 0.5, 3)
        self.alpha.setSingleStep(0.01)
        self.alpha_label = label("α", tone="secondary", px=TOKENS.small_px)
        alpha.addWidget(self.alpha_label, 0, 0)
        alpha.addWidget(self.alpha, 0, 1)
        section.addLayout(alpha)
        section.addWidget(label(MAP_NOTE, tone="muted", px=TOKENS.small_px, wrap=True))
        self.statistic.activated.connect(lambda index: self._emit(statistic=STATISTICS[index]))
        self.measure.selected.connect(lambda index: self._emit(measure=MEASURES[index][0]))
        self.minimum.editingFinished.connect(self._threshold)
        self.maximum.editingFinished.connect(self._threshold)
        self.correction.activated.connect(lambda index: self._emit(correction=CORRECTIONS[index]))
        self.alpha.editingFinished.connect(self._alpha)
        return section

    def _average_section(self) -> QVBoxLayout:
        average = QVBoxLayout()
        average.setSpacing(6)
        average.addWidget(section_label("Event average"))
        fields = QGridLayout()
        self.pre = _number_field(0.0, MAX_WINDOW_SECONDS - 1, 1)
        self.full = _number_field(1.0, MAX_WINDOW_SECONDS, 1)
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
        self.pre.editingFinished.connect(self._window)
        self.full.editingFinished.connect(self._window)
        self.spread.selected.connect(lambda index: self._emit(spread=SPREADS[index][0]))
        self.earlier.clicked.connect(lambda checked: self._emit(earlier_trials=checked))
        self.hbt.clicked.connect(lambda checked: self._emit(show_hbt=checked))
        return average

    def update_view(self, choice: ResponseChoice) -> None:
        """Show ``choice`` without emitting."""
        self._choice = choice
        low, high = choice.threshold()
        for field, value in (
            (self.pre, choice.window.pre_seconds),
            (self.full, choice.window.full_seconds),
            (self.minimum, low),
            (self.maximum, high),
            (self.alpha, choice.alpha),
        ):
            with QSignalBlocker(field):
                field.setValue(value)
        for combo, index in (
            (self.statistic, STATISTICS.index(choice.statistic)),
            (self.correction, CORRECTIONS.index(choice.correction)),
        ):
            with QSignalBlocker(combo):
                combo.setCurrentIndex(index)
        is_t = choice.statistic is Statistic.T
        self.correction.setEnabled(is_t)
        corrected = is_t and choice.correction is not Correction.NONE
        self.minimum.setEnabled(not corrected)
        self.alpha.setEnabled(corrected)
        self.alpha_label.setText("q" if choice.correction is Correction.FDR else "α")
        self.measure.set_selected(
            next(i for i, (m, _) in enumerate(MEASURES) if m == choice.measure)
        )
        self.spread.set_selected(next(i for i, (s, _) in enumerate(SPREADS) if s is choice.spread))
        for check, value in ((self.earlier, choice.earlier_trials), (self.hbt, choice.show_hbt)):
            with QSignalBlocker(check):
                check.setChecked(value)

    def _threshold(self) -> None:
        low, high = self.minimum.value(), self.maximum.value()
        if high <= low:  # keep the range valid: the other field follows
            if self.sender() is self.minimum:
                high = low + 1.0
            else:
                low = high / 2
        if (low, high) != self._choice.threshold():
            self._choice = self._choice.with_threshold(low, high)
            self.update_view(self._choice)
            self.choice_changed.emit(self._choice)
        else:
            self.update_view(self._choice)

    def _alpha(self) -> None:
        if self.alpha.value() != self._choice.alpha:
            self._emit(alpha=self.alpha.value())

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


def _number_field(low: float, high: float, decimals: int) -> QDoubleSpinBox:
    field = QDoubleSpinBox()
    field.setRange(low, high)
    field.setDecimals(decimals)
    field.setSingleStep(1.0 if decimals <= 1 else 0.1)
    field.setKeyboardTracking(False)
    field.setFixedWidth(80)
    return field
