"""The Session card for Turbo-Satori's methods; it sends SetParticipantAge and SetTsSampleRate."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QLocale, QSignalBlocker
from PySide6.QtWidgets import QAbstractSpinBox, QDoubleSpinBox, QGridLayout, QSpinBox, QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.session.turbo_satori import TurboSatoriView
from fnirs_analyses.app.widgets.card import Card
from fnirs_analyses.app.widgets.labels import font, label
from fnirs_analyses.session.commands import Command, SetParticipantAge, SetTsSampleRate

AGE_UNSET = -1  # the age field's lowest value, shown as "not set"
MAX_AGE_YEARS = 120
RATE_UNSET = 0.0  # the rate field's lowest value, shown as the source's rate
MAX_RATE_HZ = 1000.0
RATE_DECIMALS = 6
FIELD_PX = 150


class TurboSatoriCard(Card):
    """The participant's age and TS's sample rate, each sent when editing ends. The lowest value
    of a field means "not set"."""

    def __init__(self, submit: Callable[[Command], None], parent: QWidget | None = None) -> None:
        super().__init__("Turbo-Satori methods", parent=parent)
        self.body.setSpacing(6)
        self._submit = submit
        self._view: TurboSatoriView | None = None
        self._age = QSpinBox()
        self._age.setRange(AGE_UNSET, MAX_AGE_YEARS)
        self._age.setSpecialValueText("not set")
        self._age.setSuffix(" years")
        self._rate = QDoubleSpinBox()
        self._rate.setRange(RATE_UNSET, MAX_RATE_HZ)
        self._rate.setDecimals(RATE_DECIMALS)
        self._rate.setLocale(QLocale.c())  # 10.172772, as every number in the app
        self._rate.setSuffix(" Hz")
        for field in (self._age, self._rate):
            field.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
            field.setFont(font(TOKENS.small_px, mono=True))
            field.setFixedWidth(FIELD_PX)
        self._age.editingFinished.connect(self._age_edited)
        self._rate.editingFinished.connect(self._rate_edited)
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(6)
        grid.addWidget(label("Participant age"), 0, 0)
        grid.addWidget(self._age, 0, 1)
        grid.addWidget(label("TS sample rate"), 1, 0)
        grid.addWidget(self._rate, 1, 1)
        grid.setColumnStretch(2, 1)
        self.body.addLayout(grid)
        self._age_note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        self._note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        self.body.addWidget(self._age_note)
        self.body.addWidget(self._note)

    @property
    def age_field(self) -> QSpinBox:
        """Return the age field, for tests."""
        return self._age

    @property
    def rate_field(self) -> QDoubleSpinBox:
        """Return TS's rate field, for tests."""
        return self._rate

    @property
    def age_note(self) -> str:
        """Return the note shown while the age is not set, for tests."""
        return self._age_note.text()

    def update_view(self, view: TurboSatoriView) -> None:
        """Show ``view``; a field is left alone while the user edits it."""
        if view == self._view:
            return
        self._view = view
        self._rate.setSpecialValueText(view.unset_rate)
        if not self._age.hasFocus():
            with QSignalBlocker(self._age):
                self._age.setValue(AGE_UNSET if view.age_years is None else view.age_years)
        if not self._rate.hasFocus():
            with QSignalBlocker(self._rate):
                self._rate.setValue(RATE_UNSET if view.rate_hz is None else view.rate_hz)
        self._age_note.setText(view.age_note)
        self._age_note.setVisible(bool(view.age_note))
        self._note.setText(view.note)

    def _age_edited(self) -> None:
        age = None if self._age.value() == AGE_UNSET else self._age.value()
        if self._view is not None and age != self._view.age_years:
            self._submit(SetParticipantAge(age))

    def _rate_edited(self) -> None:
        rate = None if self._rate.value() == RATE_UNSET else self._rate.value()
        if self._view is not None and rate != self._view.rate_hz:
            self._submit(SetTsSampleRate(rate))
