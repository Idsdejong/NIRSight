"""The header and the transport row: app mark, source and markers chips, then pause, restart,
speed, the seek bar, position and state.

File and stream transport rows live in app/transport.py. While the seek bar is dragged the
position label previews the target; the seek starts on release.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.transport import FileTransport, StreamTransport
from fnirs_analyses.app.views.header import (
    FileTransportView,
    HeaderView,
    StreamTransportView,
)
from fnirs_analyses.app.widgets.chip import Chip
from fnirs_analyses.app.widgets.icons import Icon, IconWidget
from fnirs_analyses.app.widgets.labels import SEMIBOLD, label
from fnirs_analyses.app.widgets.outlined import ToolButton as QToolButton
from fnirs_analyses.app.widgets.seek_bar import SeekBar
from fnirs_analyses.app.widgets.segmented import Segmented
from fnirs_analyses.session.commands import Command

APP_TITLE = "NIRSight"


class Header(QWidget):
    """The header and transport row, rendering a ``HeaderView``; user actions go to ``submit``,
    Restart calls ``restart``, the seek bar calls ``seek`` with a position in s, and a stream's
    Freeze, Stop and Discard call ``freeze``, ``stop`` and ``discard``."""

    def __init__(
        self,
        submit: Callable[[Command], None],
        *,
        restart: Callable[[], None],
        seek: Callable[[float], None],
        freeze: Callable[[bool], None] = lambda on: None,
        stop: Callable[[], None] = lambda: None,
        discard: Callable[[], None] = lambda: None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._submit = submit
        self._view: HeaderView | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_top())
        self.file_transport = FileTransport(submit, restart, seek)
        self.stream_transport = StreamTransport(freeze, stop, discard)
        layout.addWidget(self.file_transport)
        layout.addWidget(self.stream_transport)
        self.file_transport.hide()
        self.stream_transport.hide()
        self._pause = self.file_transport._pause
        self._restart = self.file_transport._restart
        self._speeds = self.file_transport._speeds
        self._progress = self.file_transport._progress
        self._position = self.file_transport._position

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

    def update_view(self, view: HeaderView) -> None:
        """Show ``view``."""
        if view == self._view:
            return
        self._view = view
        self._source.set_text(f"{view.source_kind} · {view.source_name}", view.source_details)
        self._markers.set_text(view.markers)
        self.file_transport.setVisible(isinstance(view.transport, FileTransportView))
        self.stream_transport.setVisible(isinstance(view.transport, StreamTransportView))
        if isinstance(view.transport, FileTransportView):
            self.file_transport.update_view(view.transport, view.state, view.state_status)
        elif isinstance(view.transport, StreamTransportView):
            self.stream_transport.update_view(view.transport)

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
        self._markers = Chip("Markers")
        row.addWidget(self._source)
        row.addWidget(self._markers)
        row.addStretch(1)
        return top
