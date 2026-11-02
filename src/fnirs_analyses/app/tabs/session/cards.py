"""The Session baseline card, which sends SetBaselineRule. Montage and recording have their
own card modules."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QLocale, QSignalBlocker
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QButtonGroup,
    QDoubleSpinBox,
    QHBoxLayout,
    QRadioButton,
    QWidget,
)

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.session.baseline import BaselineChoice, BaselineView
from fnirs_analyses.app.widgets.card import Card
from fnirs_analyses.app.widgets.labels import font, label
from fnirs_analyses.core.baseline import BaselineMarkers, FirstSeconds
from fnirs_analyses.session.commands import Command, SetBaselineRule

MIN_FIRST_SECONDS = 1.0
MAX_FIRST_SECONDS = 600.0
SECONDS_FIELD_PX = 80


class BaselineCard(Card):
    """The baseline rule: the baseline markers, or the first N s. A choice the user
    makes is sent at once; N is sent when editing ends, while the first-N-s rule is chosen."""

    def __init__(self, submit: Callable[[Command], None], parent: QWidget | None = None) -> None:
        super().__init__("Baseline", parent=parent)
        self.body.setSpacing(6)
        self._submit = submit
        self._view: BaselineView | None = None
        self._markers = QRadioButton()
        self._first = QRadioButton("First N s after start:")
        group = QButtonGroup(self)
        group.addButton(self._markers)
        group.addButton(self._first)
        self._seconds = QDoubleSpinBox()
        self._seconds.setRange(MIN_FIRST_SECONDS, MAX_FIRST_SECONDS)
        self._seconds.setDecimals(1)
        self._seconds.setLocale(QLocale.c())  # 20.0, as every number in the app
        self._seconds.setSuffix(" s")
        self._seconds.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self._seconds.setFont(font(TOKENS.small_px, mono=True))
        self._seconds.setFixedWidth(SECONDS_FIELD_PX)
        self._markers.clicked.connect(self._markers_clicked)
        self._first.clicked.connect(self._first_clicked)
        self._seconds.editingFinished.connect(self._seconds_edited)
        self.body.addWidget(self._markers)
        first_row = QHBoxLayout()
        first_row.setSpacing(8)
        first_row.addWidget(self._first)
        first_row.addWidget(self._seconds)
        first_row.addStretch(1)
        self.body.addLayout(first_row)
        self._note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        self.body.addWidget(self._note)

    @property
    def markers_button(self) -> QRadioButton:
        """Return the baseline-markers rule's radio button, for tests."""
        return self._markers

    @property
    def first_button(self) -> QRadioButton:
        """Return the first-N-s rule's radio button, for tests."""
        return self._first

    @property
    def seconds_field(self) -> QDoubleSpinBox:
        """Return the N field, for tests."""
        return self._seconds

    def update_view(self, view: BaselineView) -> None:
        """Show ``view``; N is left alone while the user edits it."""
        if view == self._view:
            return
        self._view = view
        self._markers.setText(view.markers_option)
        self._markers.setEnabled(view.markers_enabled)
        button = self._first if view.selected is BaselineChoice.FIRST else self._markers
        button.setChecked(True)
        if not self._seconds.hasFocus():
            with QSignalBlocker(self._seconds):
                self._seconds.setValue(view.first_seconds)
        self._note.setText(view.note)

    def _markers_clicked(self) -> None:
        if self._view is not None and self._view.selected is not BaselineChoice.MARKERS:
            self._submit(SetBaselineRule(BaselineMarkers()))

    def _first_clicked(self) -> None:
        if self._view is not None and self._view.selected is not BaselineChoice.FIRST:
            self._submit(SetBaselineRule(FirstSeconds(self._seconds.value())))

    def _seconds_edited(self) -> None:
        view = self._view
        if view is None or view.selected is not BaselineChoice.FIRST:
            return
        if self._seconds.value() != view.first_seconds:
            self._submit(SetBaselineRule(FirstSeconds(self._seconds.value())))
