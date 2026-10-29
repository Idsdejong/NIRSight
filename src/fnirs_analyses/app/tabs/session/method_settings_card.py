"""The Session card for the method settings; it sends SetParticipantAge and
SetProcessingSampleRate."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QLocale, QSignalBlocker, QSize
from PySide6.QtWidgets import QAbstractSpinBox, QDoubleSpinBox, QGridLayout, QSpinBox, QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.session.method_settings import MethodSettingsView
from fnirs_analyses.app.widgets.card import Card
from fnirs_analyses.app.widgets.icons import Icon, icon_image
from fnirs_analyses.app.widgets.labels import font, label
from fnirs_analyses.app.widgets.outlined import ToolButton as QToolButton
from fnirs_analyses.session.commands import Command, SetParticipantAge, SetProcessingSampleRate

AGE_UNSET = -1  # the age field's lowest value, shown as "not set"
MAX_AGE_YEARS = 120
RATE_UNSET = 0.0  # the rate field's lowest value, shown as the source's rate
MAX_RATE_HZ = 1000.0
RATE_DECIMALS = 6
FIELD_PX = 150
ICON_PX = 16  # as the transport row's restart


class MethodSettingsCard(Card):
    """The participant's age and the processing sample rate, each sent when editing ends. The
    lowest value of a field means "not set"; the button next to the rate resets it to the
    source's."""

    def __init__(self, submit: Callable[[Command], None], parent: QWidget | None = None) -> None:
        super().__init__("Method settings", parent=parent)
        self.body.setSpacing(6)
        self._submit = submit
        self._view: MethodSettingsView | None = None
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
        self._reset_rate = QToolButton()
        self._reset_rate.setObjectName("iconButton")
        self._reset_rate.setFixedSize(TOKENS.control_height, TOKENS.control_height)
        self._reset_rate.setIconSize(QSize(ICON_PX, ICON_PX))
        self._reset_rate.setIcon(icon_image(Icon.RESTART, TOKENS.text, ICON_PX))
        self._reset_rate.clicked.connect(self._rate_reset)
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(6)
        grid.addWidget(label("Participant age"), 0, 0)
        grid.addWidget(self._age, 0, 1)
        grid.addWidget(label("Processing sample rate"), 1, 0)
        grid.addWidget(self._rate, 1, 1)
        grid.addWidget(self._reset_rate, 1, 2)
        grid.setColumnStretch(3, 1)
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
        """Return the rate field, for tests."""
        return self._rate

    @property
    def reset_rate_button(self) -> QToolButton:
        """Return the button that resets the rate to the source's, for tests."""
        return self._reset_rate

    @property
    def age_note(self) -> str:
        """Return the note shown while the age is not set, for tests."""
        return self._age_note.text()

    def update_view(self, view: MethodSettingsView) -> None:
        """Show ``view``; a field is left alone while the user edits it."""
        if view == self._view:
            return
        self._view = view
        self._rate.setSpecialValueText(view.unset_rate)
        self._reset_rate.setEnabled(view.can_reset_rate)
        self._reset_rate.setToolTip(view.reset_rate_tip)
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
            self._submit(SetProcessingSampleRate(rate))

    def _rate_reset(self) -> None:
        # A tool button doesn't take the focus: drop the field's, so it shows the next view and
        # sends no editingFinished of its own.
        with QSignalBlocker(self._rate):
            self._rate.setValue(RATE_UNSET)
            self._rate.clearFocus()
        if self._view is not None and self._view.rate_hz is not None:
            self._submit(SetProcessingSampleRate(None))
