"""The cue screen: one centred word in white on black, and no cursor.

Used twice: as the Experiment tab's page when cues show in the tab, and as a full-screen window
on another monitor (``show_on``). Esc asks to stop the run; the tab confirms.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeyEvent, QScreen
from PySide6.QtWidgets import QFrame, QVBoxLayout, QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.widgets.labels import SEMIBOLD, label


class CuePanel(QFrame):
    """A black frame with one centred label; ``abort_requested`` is emitted on Esc."""

    abort_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("stimulus")
        self.setCursor(Qt.CursorShape.BlankCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        layout = QVBoxLayout(self)
        self._label = label(px=TOKENS.stimulus_px, weight=SEMIBOLD)
        self._label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._label)

    @property
    def text(self) -> str:
        """Return the word shown."""
        return self._label.text()

    def show_text(self, text: str) -> None:
        """Show ``text`` and paint it now, before the caller sends the trigger."""
        self._label.setText(text)
        self.repaint()

    def show_on(self, screen: QScreen) -> None:
        """Show the panel as a full-screen window on ``screen``, with the keyboard focus."""
        self.setScreen(screen)
        self.setGeometry(screen.geometry())
        self.showFullScreen()
        self.activateWindow()
        self.setFocus()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.abort_requested.emit()
            return
        super().keyPressEvent(event)
