"""Message bar: a strip at the bottom of the window with the newest message; its tooltip lists the
recent ones."""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QHBoxLayout, QSizePolicy, QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.messages import MessageView
from fnirs_analyses.app.widgets.labels import label
from fnirs_analyses.app.widgets.status import StatusIcon

HEIGHT_PX = 28


class MessageBar(QFrame):
    """Shows a ``MessageView``: status icon, text and muted time; nothing for None."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("messageBar")
        self.setFixedHeight(HEIGHT_PX)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(TOKENS.page_padding, 0, TOKENS.page_padding, 0)
        layout.setSpacing(8)
        self._icon = StatusIcon(14)
        self._text = label(px=TOKENS.small_px)
        self._text.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._time = label(tone="muted", px=TOKENS.small_px, mono=True)
        layout.addWidget(self._icon)
        layout.addWidget(self._text, 1)
        layout.addWidget(self._time)
        self._view: MessageView | None = None

    @property
    def view(self) -> MessageView | None:
        """Return the message shown."""
        return self._view

    @property
    def text(self) -> str:
        """Return the message text shown."""
        return self._text.text()

    def update_view(self, view: MessageView | None) -> None:
        """Show ``view``; None clears the bar."""
        if view == self._view:
            return
        self._view = view
        status = None if view is None else view.status
        self._icon.set_status(status)
        self._icon.setVisible(status is not None)
        self._text.setText("" if view is None else view.text)
        self._time.setText("" if view is None else view.time)
        self.setToolTip("" if view is None else "\n".join(view.history))
