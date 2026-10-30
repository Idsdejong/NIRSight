"""A stage card of the Pipeline tab: on/off, the kind and what it takes, the status badge, move
and remove buttons, the method, the parameters, the assumed parts and a note.

The card renders a ``StageCardView`` and sends edits (``app/views/pipeline/draft.py``) through
``edited``. Its widgets follow the view's ``layout``; the tab makes a new card when that changes.
A field is left alone while the user types in it, and a field typed wrong keeps a ``bad`` border
with its problem as a tooltip.
"""

from __future__ import annotations

from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import QCheckBox, QGridLayout, QLineEdit, QVBoxLayout, QWidget

from fnirs_analyses.app.tabs.session.protocol_editor import set_invalid
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.pipeline.draft import (
    MoveStage,
    RemoveStage,
    SetEnabled,
    SetMethod,
    SetParam,
)
from fnirs_analyses.app.views.pipeline.stages import ParamView, StageCardView
from fnirs_analyses.app.widgets.card import Card
from fnirs_analyses.app.widgets.combo import ComboBox
from fnirs_analyses.app.widgets.labels import font, label, set_tone
from fnirs_analyses.app.widgets.outlined import ToolButton
from fnirs_analyses.app.widgets.status import StatusIcon

PARAM_COLUMNS = 3
BUTTON_PX = 28


def _icon_button(text: str, tip: str) -> ToolButton:
    button = ToolButton()
    button.setText(text)
    button.setToolTip(tip)
    button.setFixedSize(BUTTON_PX, BUTTON_PX)
    button.setObjectName("iconButton")
    return button


class StageCard(Card):
    """One stage, rendering a ``StageCardView``; ``edited(Edit)`` carries what the user does."""

    edited = Signal(object)

    def __init__(self, view: StageCardView, parent: QWidget | None = None) -> None:
        super().__init__(view.title, view.flow, parent=parent)
        self._view: StageCardView | None = None
        self.body.setSpacing(10)
        self.enabled_box = QCheckBox()
        self.enabled_box.toggled.connect(self._toggled)
        self.header.insertWidget(0, self.enabled_box)
        self._status_icon = StatusIcon(14)
        self._status = label(tone="secondary", px=TOKENS.small_px)
        self.up_button = _icon_button("↑", "Move up")
        self.down_button = _icon_button("↓", "Move down")
        self.remove_button = _icon_button("×", "Remove this stage")
        for widget in (
            self._status_icon,
            self._status,
            self.up_button,
            self.down_button,
            self.remove_button,
        ):
            self.header.addWidget(widget)
        self.up_button.clicked.connect(lambda: self._move(-1))
        self.down_button.clicked.connect(lambda: self._move(1))
        self.remove_button.clicked.connect(lambda: self._send(RemoveStage(self._index())))
        method_row = QVBoxLayout()
        method_row.setSpacing(4)
        method_row.addWidget(label("Method", tone="secondary", px=TOKENS.small_px))
        self.method_combo = ComboBox()
        self.method_combo.addItems(list(view.method_labels))
        self.method_combo.activated.connect(self._method_chosen)
        method_row.addWidget(self.method_combo)
        self.body.addLayout(method_row)
        self._fields: dict[str, QWidget] = {}
        if view.params:
            self.body.addLayout(self._build_params(view.params))
        self._assumed = label(tone="muted", px=TOKENS.small_px, wrap=True)
        self._note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        self.body.addWidget(self._assumed)
        self.body.addWidget(self._note)
        self.update_view(view)

    @property
    def view(self) -> StageCardView | None:
        """Return the view shown."""
        return self._view

    def field(self, name: str) -> QWidget:
        """Return the field of parameter ``name``, for tests."""
        return self._fields[name]

    def update_view(self, view: StageCardView) -> None:
        """Show ``view``; its ``layout`` must be the card's."""
        if view == self._view:
            return
        self._view = view
        self.set_context(view.flow)
        set_tone(self._title, "" if view.enabled else "muted")
        with QSignalBlocker(self.enabled_box):
            self.enabled_box.setChecked(view.enabled)
        self.enabled_box.setEnabled(view.can_disable)
        self.enabled_box.setToolTip(
            "Run this stage" if view.can_disable else "Every preset converts to OD and Hb"
        )
        self._status_icon.set_status(view.status_level)
        self._status.setText(view.status)
        self._status.setToolTip(view.status_tip)
        self._status_icon.setToolTip(view.status_tip)
        self.up_button.setEnabled(view.can_move_up)
        self.down_button.setEnabled(view.can_move_down)
        self.remove_button.setVisible(view.can_remove)
        with QSignalBlocker(self.method_combo):
            self.method_combo.setCurrentIndex(view.method_index)
        for param in view.params:
            self._show_param(param)
        self._assumed.setText("Assumed: " + "; ".join(view.assumed) + "." if view.assumed else "")
        self._assumed.setVisible(bool(view.assumed))
        self._note.setText(view.note)
        self._note.setVisible(bool(view.note))

    # building

    def _build_params(self, params: tuple[ParamView, ...]) -> QGridLayout:
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        for position, param in enumerate(params):
            cell = QVBoxLayout()
            cell.setSpacing(4)
            field = self._make_field(param)
            if param.kind == "boolean":
                cell.addStretch(1)
            else:
                cell.addWidget(label(param.label, tone="secondary", px=TOKENS.small_px))
            cell.addWidget(field)
            field.setToolTip(param.help)
            self._fields[param.name] = field
            grid.addLayout(cell, position // PARAM_COLUMNS, position % PARAM_COLUMNS)
        for column in range(PARAM_COLUMNS):
            grid.setColumnStretch(column, 1)
        return grid

    def _make_field(self, param: ParamView) -> QWidget:
        name = param.name
        match param.kind:
            case "boolean":
                box = QCheckBox(param.label)
                box.toggled.connect(lambda checked: self._send_param(name, checked))
                return box
            case "choice":
                combo = ComboBox()
                combo.addItems(list(param.choices))
                combo.activated.connect(lambda row: self._choice_chosen(name, row))
                return combo
        edit = QLineEdit()
        edit.setFont(font(TOKENS.small_px, mono=True))
        edit.editingFinished.connect(lambda: self._typed(name))
        return edit

    def _show_param(self, param: ParamView) -> None:
        field = self._fields[param.name]
        with QSignalBlocker(field):
            if isinstance(field, QCheckBox):
                field.setChecked(param.checked)
            elif isinstance(field, ComboBox):
                field.setCurrentIndex(param.choice_index)
            elif not field.hasFocus() and field.text() != param.text:
                field.setText(param.text)
        if isinstance(field, QLineEdit):
            set_invalid(field, param.problem)
            if not param.problem:
                field.setToolTip(param.help)

    # user actions

    def _index(self) -> int:
        return self._view.index

    def _send(self, edit: object) -> None:
        self.edited.emit(edit)

    def _toggled(self, checked: bool) -> None:
        self._send(SetEnabled(self._index(), checked))

    def _move(self, step: int) -> None:
        self._send(MoveStage(self._index(), self._index() + step))

    def _method_chosen(self, row: int) -> None:
        if row != self._view.method_index:
            self._send(SetMethod(self._index(), self._view.methods[row]))

    def _send_param(self, name: str, value: str | bool) -> None:
        self._send(SetParam(self._index(), name, value))

    def _choice_chosen(self, name: str, row: int) -> None:
        param = next(param for param in self._view.params if param.name == name)
        if row != param.choice_index:
            self._send_param(name, param.choices[row])

    def _typed(self, name: str) -> None:
        param = next(param for param in self._view.params if param.name == name)
        text = self._fields[name].text()
        if text != param.text:
            self._send_param(name, text)
