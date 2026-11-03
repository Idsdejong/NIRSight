"""The signal figure stack, its window control and synchronized hover tooltip; a frame timer
glides the window between snapshots while data arrive, redrawing only when it moved a pixel and
leaving the GUI thread most of its time for input."""

from __future__ import annotations

import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QCursor, QHideEvent, QShowEvent
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.signals.choice import WINDOWS
from fnirs_analyses.app.views.signals.hover import hover_view
from fnirs_analyses.app.views.signals.plots import PlotsView, window_bounds
from fnirs_analyses.app.views.signals.scroll import Scroll
from fnirs_analyses.app.widgets.hover_box import HoverBox
from fnirs_analyses.app.widgets.labels import label, page_title
from fnirs_analyses.app.widgets.legend import Legend
from fnirs_analyses.app.widgets.plot import Plot
from fnirs_analyses.app.widgets.segmented import Segmented
from fnirs_analyses.session.snapshot import RunState, Snapshot

FRAME_MS = 16  # the glide's shortest frame interval, about 60 frames a second
MAX_FRAME_MS = 100  # its longest, when drawing is slow
FRAME_SHARE = 3  # the interval is at least this many times a frame's drawing time


class SignalPlots(QWidget):
    """Render pooled linked panels and route any panel's hover to all panels."""

    window_changed = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(10)
        title = QHBoxLayout()
        self._title = page_title("")
        title.addWidget(self._title)
        title.addStretch(1)
        title.addWidget(label("Window", tone="muted"))
        self.window = Segmented(tuple(text for _, text in WINDOWS))
        self.window.selected.connect(lambda index: self.window_changed.emit(WINDOWS[index][0]))
        title.addWidget(self.window)
        column.addLayout(title)
        self._context = label(tone="muted", px=TOKENS.small_px, wrap=True)
        column.addWidget(self._context)
        self.legend = Legend()
        column.addWidget(self.legend)
        self._panels = QVBoxLayout()
        self._panels.setSpacing(10)
        column.addLayout(self._panels)
        self._x_label = label(tone="muted", px=TOKENS.small_px)
        self._x_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.addWidget(self._x_label)
        column.addStretch(1)
        self.panels: list[Plot] = []
        self.hover_box = HoverBox(self)
        self._view: PlotsView | None = None
        self._snapshot: Snapshot | None = None
        self._hover_x: float | None = None
        self._hover_panel: Plot | None = None
        self.scroll = Scroll()
        self._frames = QTimer(self)
        self._frames.setInterval(FRAME_MS)
        self._frames.timeout.connect(self._frame)

    @property
    def view(self) -> PlotsView | None:
        """Return the view shown."""
        return self._view

    def update_view(self, view: PlotsView, snapshot: Snapshot) -> None:
        """Update the figure only when its computation key changes."""
        self._snapshot = snapshot
        if view == self._view:
            return
        self._view = view
        self._title.setText(view.title)
        self._context.setText(view.context)
        self.window.set_selected(view.window_index)
        self.legend.update_view(view.legend)
        self._x_label.setText(view.x_label)
        if len(self.panels) != len(view.panels):
            for panel in self.panels:
                self._panels.removeWidget(panel)
                panel.hide()
                panel.deleteLater()
            self.panels = []
            for _ in view.panels:
                panel = Plot()
                panel.setFixedHeight(TOKENS.plot_height)
                panel.hovered.connect(lambda x, panel=panel: self._hover(x, panel))
                self._panels.addWidget(panel)
                self.panels.append(panel)
            for panel in self.panels[1:]:
                panel.link_x(self.panels[0])
        for panel, part in zip(self.panels, view.panels, strict=True):
            panel.update_view(part)
        self._glide()
        self._refresh_hover(remap=True)

    def follow(self, snapshot: Snapshot) -> None:
        """Note every snapshot's newest sample and state, changed view or not, for the glide."""
        stream = snapshot.stream
        self.scroll.update(
            stream.newest_time or 0.0,
            time.monotonic(),
            running=stream.state is RunState.RUNNING,
        )
        self._run_frames()
        if not self.scroll.running:
            self._glide()  # a pause or the end shows the newest sample

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._run_frames()

    def hideEvent(self, event: QHideEvent) -> None:
        self._hover(None)
        self._frames.stop()
        super().hideEvent(event)

    def _run_frames(self) -> None:
        if not (self.scroll.running and self.isVisible()):
            self._frames.stop()
        elif not self._frames.isActive():
            self._frames.start()

    def _frame(self) -> None:
        """Glide when the window moved at least a pixel, drawing at once; pace the next frame by
        how long the drawing took."""
        if not self.panels or self._view is None:
            return
        box = self.panels[0].graph.getViewBox()
        low, high = self._bounds()
        if abs(high - box.viewRange()[0][1]) * box.width() < max(high - low, 1e-9):
            return
        began = time.perf_counter()
        self.panels[0].set_x_range(low, high)
        for panel in self.panels:
            panel.graph.viewport().repaint()
        drawn_ms = (time.perf_counter() - began) * 1000
        self._frames.setInterval(int(min(MAX_FRAME_MS, max(FRAME_MS, FRAME_SHARE * drawn_ms))))

    def _glide(self) -> None:
        """Move the linked panels' window to where the scroll is now."""
        if self.panels and self._view is not None:
            self.panels[0].set_x_range(*self._bounds())

    def _bounds(self) -> tuple[float, float]:
        assert self._view is not None
        seconds = WINDOWS[self._view.window_index][0]
        return window_bounds(self.scroll.at(time.monotonic()), seconds)

    def _hover(self, x: float | None, panel: Plot | None = None) -> None:
        self._hover_x = x
        self._hover_panel = panel if x is not None else None
        self._refresh_hover()

    def _refresh_hover(self, *, remap: bool = False) -> None:
        panel = self._hover_panel
        if remap and panel in self.panels and panel is not None:
            # A stationary cursor refers to a new data time when a trailing window advances.
            pixel = panel.graph.viewport().mapFromGlobal(QCursor.pos())
            if panel.graph.viewport().rect().contains(pixel):
                scene = panel.graph.mapToScene(pixel)
                self._hover_x = float(panel.graph.getViewBox().mapSceneToView(scene).x())
        hover = None
        if self._hover_x is not None and self._snapshot is not None and self._view is not None:
            hover = hover_view(self._snapshot, self._view, self._hover_x)
        self.hover_box.update_view(hover, QCursor.pos())
        for index, panel in enumerate(self.panels):
            panel.set_hover(
                None if hover is None else hover.x, () if hover is None else hover.points[index]
            )
