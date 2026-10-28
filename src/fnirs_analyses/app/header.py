"""The header and the transport row: app mark, source and protocol chips, the view preset combo,
then pause, restart, speed, the seek bar, position and state.

Controls are refreshed with their signals blocked, so a refresh never sends a command; a refused
command (a placeholder preset) snaps back on the next view, and its warning shows in the message
bar. A stream source hides the file transport (M8 adds its own row). While the seek bar is dragged
the position label previews the target; the seek starts on release.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QSignalBlocker, QSize, Qt
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.header import (
    SPEEDS,
    HeaderView,
    PresetChoice,
    seek_seconds,
    seek_text,
    step_seconds,
)
from fnirs_analyses.app.widgets.chip import Chip
from fnirs_analyses.app.widgets.combo import ComboBox
from fnirs_analyses.app.widgets.icons import Icon, IconWidget, icon_image
from fnirs_analyses.app.widgets.labels import SEMIBOLD, font, label
from fnirs_analyses.app.widgets.seek_bar import SeekBar
from fnirs_analyses.app.widgets.segmented import Segmented
from fnirs_analyses.app.widgets.status import StatusIcon
from fnirs_analyses.session.commands import Command, Pause, Resume, SetSpeed, SetViewPreset

APP_TITLE = "fNIRS analyses"
CHOICE_ROLE = Qt.ItemDataRole.UserRole
ICON_PX = 16
BUTTON_GAP_PX = 8  # between pause and restart
RESTART_TIP = "Restart: replay this file from the start with the current settings"


class Header(QWidget):
    """The header and transport row, rendering a ``HeaderView``; user actions go to ``submit``,
    Restart calls ``restart`` and the seek bar calls ``seek`` with a position in s."""

    def __init__(
        self,
        submit: Callable[[Command], None],
        *,
        restart: Callable[[], None],
        seek: Callable[[float], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._submit = submit
        self._restart_source = restart
        self._seek = seek
        self._previewing = False
        self._view: HeaderView | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_top())
        layout.addWidget(self._build_transport())

    @property
    def view(self) -> HeaderView | None:
        """Return the view shown."""
        return self._view

    @property
    def source_chip(self) -> Chip:
        """Return the source chip, for tests."""
        return self._source

    @property
    def speeds(self) -> Segmented:
        """Return the speed control, for tests."""
        return self._speeds

    @property
    def pause_button(self) -> QToolButton:
        """Return the pause/resume button, for tests."""
        return self._pause

    @property
    def restart_button(self) -> QToolButton:
        """Return the restart button, for tests."""
        return self._restart

    @property
    def seek_bar(self) -> SeekBar:
        """Return the seek bar, for tests."""
        return self._progress

    @property
    def position_label(self) -> QLabel:
        """Return the position label, for tests."""
        return self._position

    @property
    def preset_combo(self) -> QComboBox:
        """Return the view preset combo, for tests."""
        return self._preset_combo

    def update_view(self, view: HeaderView) -> None:
        """Show ``view``."""
        if view == self._view:
            return
        previous, self._view = self._view, view
        self._source.set_text(f"{view.source_kind} · {view.source_name}", view.source_details)
        self._protocol.set_text(view.protocol)
        if previous is None or previous.presets != view.presets:
            self._fill_presets(view.presets)
        with QSignalBlocker(self._preset_combo):
            self._preset_combo.setCurrentIndex(self._preset_rows.index(view.selected_preset))
        self._show_transport(view)
        self._state_icon.set_status(view.state_status)
        self._state_icon.setVisible(view.state_status is not None)
        self._state.setText(view.state)

    # building

    def _build_top(self) -> QFrame:
        top = QFrame()
        top.setObjectName("header")
        row = QHBoxLayout(top)
        row.setContentsMargins(TOKENS.page_padding, 10, TOKENS.page_padding, 10)
        row.setSpacing(20)
        brand = QHBoxLayout()
        brand.setSpacing(10)
        mark = IconWidget(22)
        mark.set_icon(Icon.MARK, TOKENS.text)
        brand.addWidget(mark)
        brand.addWidget(label(APP_TITLE, px=TOKENS.app_title_px, weight=SEMIBOLD))
        row.addLayout(brand)
        self._source = Chip("Source", mono=True)
        self._protocol = Chip("Protocol")
        row.addWidget(self._source)
        row.addWidget(self._protocol)
        row.addStretch(1)
        row.addWidget(label("View preset", tone="muted"))
        self._preset_combo = ComboBox()
        self._preset_combo.setMinimumContentsLength(12)
        self._preset_combo.activated.connect(self._preset_chosen)
        self._preset_rows: list[int | None] = []
        row.addWidget(self._preset_combo)
        return top

    def _build_transport(self) -> QFrame:
        transport = QFrame()
        transport.setObjectName("transport")
        row = QHBoxLayout(transport)
        row.setContentsMargins(TOKENS.page_padding, 8, TOKENS.page_padding, 8)
        row.setSpacing(16)
        self._pause = _icon_button()
        self._pause.clicked.connect(self._pause_clicked)
        self._restart = _icon_button()
        self._restart.setIcon(icon_image(Icon.RESTART, TOKENS.text, ICON_PX))
        self._restart.setToolTip(RESTART_TIP)
        self._restart.clicked.connect(self._restart_source)
        self._speeds = Segmented([text for _, text in SPEEDS])
        self._speeds.selected.connect(self._speed_chosen)
        self._progress = SeekBar()
        self._progress.previewed.connect(self._preview)
        self._progress.chosen.connect(self._seek_chosen)
        self._progress.stepped.connect(self._seek_stepped)
        self._position = label(px=TOKENS.small_px, mono=True)
        self._state_icon = StatusIcon(14)
        self._state = label(tone="muted")
        buttons = QHBoxLayout()
        buttons.setSpacing(BUTTON_GAP_PX)
        buttons.addWidget(self._pause)
        buttons.addWidget(self._restart)
        row.addLayout(buttons)
        row.addWidget(self._speeds)
        row.addWidget(self._progress, 1)
        row.addWidget(self._position)
        state = QHBoxLayout()
        state.setSpacing(6)
        state.addWidget(self._state_icon)
        state.addWidget(self._state)
        row.addLayout(state)
        return transport

    # refreshing

    def _fill_presets(self, presets: tuple[PresetChoice, ...]) -> None:
        """Fill the combo: a disabled heading per group, then its presets; remember each row's
        index into ``presets`` (None for headings)."""
        model = QStandardItemModel(self._preset_combo)
        rows: list[int | None] = []
        group = None
        for index, choice in enumerate(presets):
            if choice.group != group:
                group = choice.group
                heading = QStandardItem(group)
                heading.setFlags(Qt.ItemFlag.NoItemFlags)
                heading.setFont(font(TOKENS.small_px, weight=SEMIBOLD))
                model.appendRow(heading)
                rows.append(None)
            item = QStandardItem(f"  {choice.name}")
            item.setData(index, CHOICE_ROLE)
            model.appendRow(item)
            rows.append(index)
        with QSignalBlocker(self._preset_combo):
            self._preset_combo.setModel(model)
        self._preset_rows = rows

    def _show_transport(self, view: HeaderView) -> None:
        transport = view.transport
        for widget in (self._pause, self._restart, self._speeds, self._progress, self._position):
            widget.setVisible(transport is not None)
        if transport is None:
            return
        self._pause.setEnabled(transport.can_pause)
        icon, tip = (Icon.PLAY, "Resume") if transport.paused else (Icon.PAUSE, "Pause")
        self._pause.setIcon(icon_image(icon, TOKENS.text, ICON_PX))
        self._pause.setToolTip(tip)
        self._speeds.set_selected(transport.speed_index)
        self._progress.set_position(transport.fraction, transport.seek_to)
        if not self._previewing:
            self._position.setText(transport.position)

    # user actions

    def _preset_chosen(self, row: int) -> None:
        index = self._preset_rows[row] if 0 <= row < len(self._preset_rows) else None
        if self._view is None or index is None or index == self._view.selected_preset:
            return
        self._submit(SetViewPreset(self._view.presets[index].preset))

    def _pause_clicked(self) -> None:
        if self._view is None or self._view.transport is None:
            return
        self._submit(Resume() if self._view.transport.paused else Pause())

    def _speed_chosen(self, index: int) -> None:
        self._submit(SetSpeed(SPEEDS[index][0]))

    def _preview(self, fraction: float | None) -> None:
        transport = None if self._view is None else self._view.transport
        if transport is None:
            return
        self._previewing = fraction is not None
        text = transport.position if fraction is None else seek_text(transport, fraction)
        self._position.setText(text)

    def _seek_chosen(self, fraction: float) -> None:
        if self._view is not None and self._view.transport is not None:
            self._seek(seek_seconds(self._view.transport, fraction))

    def _seek_stepped(self, direction: int) -> None:
        if self._view is not None and self._view.transport is not None:
            self._seek(step_seconds(self._view.transport, direction))


def _icon_button() -> QToolButton:
    """Return a square icon button of the control height, as in the transport row."""
    button = QToolButton()
    button.setObjectName("iconButton")
    button.setFixedSize(TOKENS.control_height, TOKENS.control_height)
    button.setIconSize(QSize(ICON_PX, ICON_PX))
    return button
