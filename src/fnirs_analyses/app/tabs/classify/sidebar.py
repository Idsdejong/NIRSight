"""The Classify sidebar: Load bundle…, the bundle's summary, Stop and the state, and the scoring
rule."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
)

from fnirs_analyses.app.tabs.base import TabContext, sidebar_layout
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.classify.sidebar import SidebarView
from fnirs_analyses.app.widgets.definitions import Definitions
from fnirs_analyses.app.widgets.labels import SEMIBOLD, label, section_label
from fnirs_analyses.app.widgets.outlined import PushButton as QPushButton
from fnirs_analyses.session.commands import LoadBundle, StopModel


def choose_bundle_folder(parent: QWidget, start: Path) -> str:
    """Return the bundle folder the user picks, starting in ``start``; ``""`` when cancelled."""
    return QFileDialog.getExistingDirectory(parent, "Load bundle", str(start))


class ClassifySidebar(QFrame):
    """The sidebar, rendering a ``SidebarView``; its buttons send commands."""

    def __init__(self, context: TabContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._context = context
        self._view: SidebarView | None = None
        layout = sidebar_layout(self)
        layout.addLayout(self._build_model())
        layout.addLayout(self._build_scoring())
        layout.addStretch(1)

    @property
    def load_button(self) -> QPushButton:
        """Return the Load bundle… button, for tests."""
        return self._load

    @property
    def stop_button(self) -> QPushButton:
        """Return the Stop button, for tests."""
        return self._stop

    def update_view(self, view: SidebarView) -> None:
        """Show ``view``."""
        if view == self._view:
            return
        self._view = view
        self._name.setText(view.bundle_name)
        self._definitions.update_view(view.definitions)
        self._definitions.setVisible(bool(view.definitions))
        self._stop.setEnabled(view.can_stop)
        self._stop.setVisible(bool(view.state))
        self._state.setText(view.state)
        self._note.setText(view.note)
        self._scoring.setText(view.scoring)
        self._scoring_note.setText(view.scoring_note)

    def _build_model(self) -> QVBoxLayout:
        section = QVBoxLayout()
        section.setSpacing(10)
        header = QHBoxLayout()
        header.addWidget(section_label("Model"))
        header.addStretch(1)
        self._load = QPushButton("Load bundle…")
        self._load.setProperty("compact", True)
        self._load.clicked.connect(self._load_clicked)
        header.addWidget(self._load)
        section.addLayout(header)
        self._name = label(px=TOKENS.card_title_px, weight=SEMIBOLD, wrap=True)
        section.addWidget(self._name)
        self._definitions = Definitions()
        section.addWidget(self._definitions)
        state = QHBoxLayout()
        state.setSpacing(10)
        self._stop = QPushButton("Stop")
        self._stop.clicked.connect(lambda: self._context.submit(StopModel()))
        self._state = label(tone="secondary", wrap=True)
        state.addWidget(self._stop)
        state.addWidget(self._state, 1)
        section.addLayout(state)
        self._note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        section.addWidget(self._note)
        return section

    def _build_scoring(self) -> QVBoxLayout:
        section = QVBoxLayout()
        section.setSpacing(8)
        section.addWidget(section_label("Scoring"))
        self._scoring = label(tone="secondary", px=TOKENS.small_px, wrap=True)
        self._scoring_note = label(tone="muted", px=TOKENS.small_px, wrap=True)
        section.addWidget(self._scoring)
        section.addWidget(self._scoring_note)
        return section

    def _load_clicked(self) -> None:
        path = choose_bundle_folder(self, self._context.folders.bundles)
        if path:
            self._context.submit(LoadBundle(path))
