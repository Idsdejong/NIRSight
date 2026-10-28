"""The Session tab's smaller cards: montage, baseline (which sends ``SetBaselineRule``) and
recording."""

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
from fnirs_analyses.app.views.session.baseline import BaselineChoice, BaselineView, MontageView
from fnirs_analyses.app.widgets.card import Card
from fnirs_analyses.app.widgets.labels import font, label
from fnirs_analyses.core.baseline import FirstSeconds, ProtocolBaseline
from fnirs_analyses.session.commands import Command, SetBaselineRule

MIN_FIRST_SECONDS = 1.0
MAX_FIRST_SECONDS = 600.0
SECONDS_FIELD_PX = 80


class MontageCard(Card):
    """Where the optode positions come from."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Montage", parent=parent)
        self.body.setSpacing(6)
        self._text = label(wrap=True)
        self._note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        self.body.addWidget(self._text)
        self.body.addWidget(self._note)
        self._view: MontageView | None = None

    def update_view(self, view: MontageView) -> None:
        """Show ``view``."""
        if view == self._view:
            return
        self._view = view
        self._text.setText(view.text)
        self._note.setText(view.note)


class BaselineCard(Card):
    """The baseline rule: the protocol's baseline trigger, or the first N s. A choice the user
    makes is sent at once; N is sent when editing ends, while the first-N-s rule is chosen."""

    def __init__(self, submit: Callable[[Command], None], parent: QWidget | None = None) -> None:
        super().__init__("Baseline", parent=parent)
        self.body.setSpacing(6)
        self._submit = submit
        self._view: BaselineView | None = None
        self._protocol = QRadioButton()
        self._first = QRadioButton("First N s after start:")
        group = QButtonGroup(self)
        group.addButton(self._protocol)
        group.addButton(self._first)
        self._seconds = QDoubleSpinBox()
        self._seconds.setRange(MIN_FIRST_SECONDS, MAX_FIRST_SECONDS)
        self._seconds.setDecimals(1)
        self._seconds.setLocale(QLocale.c())  # 20.0, as every number in the app
        self._seconds.setSuffix(" s")
        self._seconds.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self._seconds.setFont(font(TOKENS.small_px, mono=True))
        self._seconds.setFixedWidth(SECONDS_FIELD_PX)
        self._protocol.clicked.connect(self._protocol_clicked)
        self._first.clicked.connect(self._first_clicked)
        self._seconds.editingFinished.connect(self._seconds_edited)
        self.body.addWidget(self._protocol)
        first_row = QHBoxLayout()
        first_row.setSpacing(8)
        first_row.addWidget(self._first)
        first_row.addWidget(self._seconds)
        first_row.addStretch(1)
        self.body.addLayout(first_row)
        self._note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        self.body.addWidget(self._note)

    @property
    def protocol_button(self) -> QRadioButton:
        """Return the protocol rule's radio button, for tests."""
        return self._protocol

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
        self._protocol.setText(view.protocol_option)
        self._protocol.setEnabled(view.protocol_enabled)
        button = self._first if view.selected is BaselineChoice.FIRST else self._protocol
        button.setChecked(True)
        if not self._seconds.hasFocus():
            with QSignalBlocker(self._seconds):
                self._seconds.setValue(view.first_seconds)
        self._note.setText(view.note)

    def _protocol_clicked(self) -> None:
        if self._view is not None and self._view.selected is not BaselineChoice.PROTOCOL:
            self._submit(SetBaselineRule(ProtocolBaseline()))

    def _first_clicked(self) -> None:
        if self._view is not None and self._view.selected is not BaselineChoice.FIRST:
            self._submit(SetBaselineRule(FirstSeconds(self._seconds.value())))

    def _seconds_edited(self) -> None:
        view = self._view
        if view is None or view.selected is not BaselineChoice.FIRST:
            return
        if self._seconds.value() != view.first_seconds:
            self._submit(SetBaselineRule(FirstSeconds(self._seconds.value())))


class RecordingCard(Card):
    """Recording: not needed for a file; M8.3 adds recording a stream."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Recording", parent=parent)
        self._text = label(tone="secondary", wrap=True)
        self.body.addWidget(self._text)

    def update_view(self, text: str) -> None:
        """Show ``text``."""
        if text != self._text.text():
            self._text.setText(text)
