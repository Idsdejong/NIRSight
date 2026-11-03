"""What every tab gets and is: the context it is built with, the ``Tab`` base, the page layout
(a sidebar and a scrolling main column), and the placeholder for tabs not built yet."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from fnirs_analyses.app.selection import SharedPairs
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.widgets.labels import label, page_title
from fnirs_analyses.session.commands import Command
from fnirs_analyses.session.factory import SourceSpec
from fnirs_analyses.session.snapshot import Snapshot


@dataclass(frozen=True, slots=True)
class AppFolders:
    """The data root, whose ``bids/`` holds the datasets."""

    data: Path

    @property
    def bids(self) -> Path:
        """Return the folder of the datasets."""
        return self.data / "bids"


@dataclass(frozen=True, slots=True)
class TabContext:
    """What a tab is built with.

    - ``submit``: sends a command to the current session.
    - ``open_source``: starts a new session on a source; None restarts the current one.
    - ``source``: returns the current source.
    - ``folders``: where file dialogs start.
    - ``pairs``: app-only selection shared by Signals, Quality and later Response.
    - ``show_tab``: selects a named tab (for links back to Session).
    - ``report``: shows an error of the app's own in the message bar.
    """

    submit: Callable[[Command], None]
    open_source: Callable[[SourceSpec | None], None]
    source: Callable[[], SourceSpec]
    folders: AppFolders
    pairs: SharedPairs = field(default_factory=SharedPairs, kw_only=True)
    show_tab: Callable[[str], None] = field(default=lambda name: None, kw_only=True)
    report: Callable[[str], None] = field(default=lambda text: None, kw_only=True)


class Tab(QWidget):
    """A tab of the main window; the window calls ``update_snapshot`` while the tab is visible."""

    freezes = True

    def update_snapshot(self, snapshot: Snapshot) -> None:
        """Show ``snapshot``; the base shows nothing."""


def page_layout(tab: QWidget, sidebar: QWidget | None = None) -> QVBoxLayout:
    """Lay ``tab`` out as ``sidebar`` (when given, scrolling when taller than the window) and a
    scrolling main column; return the main column's layout, for the page title and the cards."""
    row = QHBoxLayout(tab)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(0)
    if sidebar is not None:
        rail = QScrollArea()
        rail.setWidgetResizable(True)
        rail.setFrameShape(QFrame.Shape.NoFrame)
        rail.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        rail.setFixedWidth(TOKENS.sidebar_width)
        sidebar.setMinimumWidth(1)  # takes the rail's width, as a fixed width did, not its hint's
        rail.setWidget(sidebar)
        row.addWidget(rail)
    page = QWidget()
    page.setObjectName("page")
    column = QVBoxLayout(page)
    padding = TOKENS.page_padding
    column.setContentsMargins(padding, padding, padding, padding)
    column.setSpacing(TOKENS.card_gap)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setWidget(page)
    row.addWidget(scroll, 1)
    return column


def sidebar_layout(frame: QFrame) -> QVBoxLayout:
    """Style ``frame`` as a sidebar (``page_layout`` gives it the theme's width); return its
    layout, for sections."""
    frame.setObjectName("sidebar")
    layout = QVBoxLayout(frame)
    padding = TOKENS.page_padding
    layout.setContentsMargins(padding, padding, padding, padding)
    layout.setSpacing(TOKENS.section_gap)
    return layout


def title_row(title: str, context: str = "") -> tuple[QHBoxLayout, QLabel]:
    """Return a page title row (title, then a muted context) and its context label."""
    row = QHBoxLayout()
    row.setSpacing(14)
    row.addWidget(page_title(title))
    context_label = label(context, tone="muted")
    row.addWidget(context_label)
    row.addStretch(1)
    return row, context_label


class PlaceholderTab(Tab):
    """A tab not built yet: its title, what it will show and the milestone that builds it."""

    def __init__(self, title: str, text: str, milestone: str) -> None:
        super().__init__()
        column = page_layout(self)
        row, _ = title_row(title)
        column.addLayout(row)
        self.text = f"{text} Comes in {milestone}."
        column.addWidget(label(self.text, tone="muted", wrap=True))
        column.addStretch(1)
