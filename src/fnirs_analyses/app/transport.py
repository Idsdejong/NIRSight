"""File replay and live capture transport rows. Controls send commands or app actions."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QSize
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
)

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.common import Status
from fnirs_analyses.app.views.header import (
    SPEEDS,
    FileTransportView,
    StreamTransportView,
    seek_seconds,
    seek_text,
    step_seconds,
)
from fnirs_analyses.app.widgets.icons import Icon, icon_image
from fnirs_analyses.app.widgets.labels import label
from fnirs_analyses.app.widgets.outlined import PushButton as QPushButton
from fnirs_analyses.app.widgets.outlined import ToolButton as QToolButton
from fnirs_analyses.app.widgets.seek_bar import SeekBar
from fnirs_analyses.app.widgets.segmented import Segmented
from fnirs_analyses.app.widgets.status import StatusIcon
from fnirs_analyses.session.commands import Command, Pause, Resume, SetSpeed

ICON_PX = 16
BUTTON_GAP_PX = 8
RESTART_TIP = "Restart: replay this file from the start with the current settings"
STOP_TIP = "Stop: close the stream and finalize the capture into its recording, then open it"
DISCARD_TIP = "Discard: close the stream and delete the capture; its run stays free"


class FileTransport(QFrame):
    """Replay controls with seek previews and file state."""

    def __init__(
        self,
        submit: Callable[[Command], None],
        restart: Callable[[], None],
        seek: Callable[[float], None],
    ) -> None:
        super().__init__()
        self._submit, self._restart_source, self._seek = submit, restart, seek
        self._view: FileTransportView | None = None
        self._previewing = False
        self._build()

    def update_view(self, view: FileTransportView, state: str, status: Status | None) -> None:
        """Show file progress and acquisition state."""
        self._view = view
        self._pause.setEnabled(view.can_pause)
        icon, tip = (Icon.PLAY, "Resume") if view.paused else (Icon.PAUSE, "Pause")
        self._pause.setIcon(icon_image(icon, TOKENS.text, ICON_PX))
        self._pause.setToolTip(tip)
        self._speeds.set_selected(view.speed_index)
        self._progress.set_position(view.fraction, view.seek_to)
        if not self._previewing:
            self._position.setText(view.position)
        self._state.setText(state)
        self._state_icon.set_status(status)
        self._state_icon.setVisible(status is not None)

    def _build(self) -> None:
        self.setObjectName("transport")
        row = QHBoxLayout(self)
        row.setContentsMargins(TOKENS.page_padding, 8, TOKENS.page_padding, 8)
        row.setSpacing(16)
        self._pause = _icon_button()
        self._pause.setProperty("emphasis", True)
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

    def _pause_clicked(self) -> None:
        if self._view is None:
            return
        self._submit(Resume() if self._view.paused else Pause())

    def _speed_chosen(self, index: int) -> None:
        self._submit(SetSpeed(SPEEDS[index][0]))

    def _preview(self, fraction: float | None) -> None:
        transport = None if self._view is None else self._view
        if transport is None:
            return
        self._previewing = fraction is not None
        text = transport.position if fraction is None else seek_text(transport, fraction)
        self._position.setText(text)

    def _seek_chosen(self, fraction: float) -> None:
        if self._view is not None:
            self._seek(seek_seconds(self._view, fraction))

    def _seek_stepped(self, direction: int) -> None:
        if self._view is not None:
            self._seek(step_seconds(self._view, direction))


class StreamTransport(QFrame):
    """Freeze/resume the display; Stop finalizes the capture into its recording, Discard deletes
    it."""

    def __init__(
        self,
        freeze: Callable[[bool], None],
        stop: Callable[[], None],
        discard: Callable[[], None],
    ) -> None:
        super().__init__()
        self.setObjectName("transport")
        self._view: StreamTransportView | None = None
        row = QHBoxLayout(self)
        row.setContentsMargins(TOKENS.page_padding, 8, TOKENS.page_padding, 8)
        row.setSpacing(16)
        self.pause_button = _icon_button()
        self.pause_button.setProperty("emphasis", True)
        self.pause_button.clicked.connect(
            lambda: freeze(not self._view.frozen) if self._view else None
        )
        self.stop_button = QPushButton("Stop")
        self.stop_button.setToolTip(STOP_TIP)
        self.stop_button.clicked.connect(stop)
        self.discard_button = QPushButton("Discard")
        self.discard_button.setToolTip(DISCARD_TIP)
        self.discard_button.clicked.connect(discard)
        self.state_icon = StatusIcon(14)
        self.state = label(tone="muted")
        self.details = label(tone="muted")
        buttons = QHBoxLayout()
        buttons.setSpacing(BUTTON_GAP_PX)
        for button in (self.pause_button, self.stop_button, self.discard_button):
            buttons.addWidget(button)
        row.addLayout(buttons)
        row.addWidget(self.state_icon)
        row.addWidget(self.state)
        row.addStretch(1)
        row.addWidget(self.details)

    def update_view(self, view: StreamTransportView) -> None:
        """Show live state while the analysis tabs may be frozen."""
        self._view = view
        icon, tip = (
            (Icon.PLAY, "Resume the live display")
            if view.frozen
            else (Icon.PAUSE, "Freeze the live display")
        )
        self.pause_button.setIcon(icon_image(icon, TOKENS.text, ICON_PX))
        self.pause_button.setToolTip(tip)
        self.state.setText(view.state)
        self.state_icon.set_status(view.state_status)
        self.state_icon.setVisible(view.state_status is not None)
        self.details.setText(view.details)
        self.stop_button.setEnabled(view.capturing)
        self.discard_button.setEnabled(view.capturing)


def _icon_button() -> QToolButton:
    """Return a square icon button of the control height, as in the transport row."""
    button = QToolButton()
    button.setObjectName("iconButton")
    button.setFixedSize(TOKENS.control_height, TOKENS.control_height)
    button.setIconSize(QSize(ICON_PX, ICON_PX))
    return button
