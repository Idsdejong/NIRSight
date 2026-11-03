"""A themed pyqtgraph figure with fixed x range, pooled series and linked hover markers."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QEvent, QObject, Qt, Signal
from PySide6.QtGui import QColor, QResizeEvent
from PySide6.QtWidgets import QFrame, QVBoxLayout, QWidget

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.plot import Fill, PlotView
from fnirs_analyses.app.widgets.labels import font, label


class Plot(QFrame):
    """Render a generic plot; window controls own x, while y follows visible finite data, or
    only grows while the view's ``y_scope`` stays equal."""

    hovered = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self.setMinimumHeight(TOKENS.plot_height)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 6)
        layout.setSpacing(2)
        self.caption = label(tone="secondary")
        layout.addWidget(self.caption)
        self.graph = pg.PlotWidget(background=TOKENS.bg_card)
        self.graph.setMinimumHeight(TOKENS.plot_height - 40)
        self.graph.setMenuEnabled(False)
        self.graph.setMouseEnabled(x=False, y=False)
        self.graph.hideButtons()
        self.graph.showGrid(x=False, y=True, alpha=1.0)
        self.graph.enableAutoRange(x=False, y=True)
        self.graph.setAutoVisible(y=True)
        for name in ("left", "bottom"):
            axis = self.graph.getAxis(name)
            axis.setPen(TOKENS.border)
            axis.setTickPen(TOKENS.plot_grid)
            axis.setTextPen(TOKENS.text_muted)
            axis.setTickFont(font(TOKENS.section_px))
            axis.enableAutoSIPrefix(False)
        self.graph.getAxis("left").setWidth(56)
        layout.addWidget(self.graph)
        self.empty = label(tone="muted", wrap=True)
        self.empty.setParent(self.graph)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.empty.hide()
        self._zero = pg.InfiniteLine(pos=0, angle=0, pen=pg.mkPen(TOKENS.plot_zero))
        self.graph.addItem(self._zero, ignoreBounds=True)
        self.crosshair = pg.InfiniteLine(
            angle=90, pen=pg.mkPen(TOKENS.text_secondary, style=Qt.PenStyle.DashLine)
        )
        self.graph.addItem(self.crosshair, ignoreBounds=True)
        self.crosshair.hide()
        self._dots = pg.ScatterPlotItem(size=9, pxMode=True)
        self.graph.addItem(self._dots, ignoreBounds=True)
        self.curves: list[pg.PlotDataItem] = []
        self.fills: list[tuple[pg.FillBetweenItem, pg.PlotDataItem, pg.PlotDataItem]] = []
        self.bands: list[pg.LinearRegionItem] = []
        self.marks: list[pg.InfiniteLine] = []
        self._view: PlotView | None = None
        self._y: tuple[float, float] | None = None  # the grown y range, for a scoped view
        self.graph.viewport().setMouseTracking(True)
        self.graph.viewport().installEventFilter(self)

    @property
    def view(self) -> PlotView | None:
        """Return the view being drawn."""
        return self._view

    def update_view(self, view: PlotView) -> None:
        """Update series in place, preserving pyqtgraph's peak downsampling and clipping."""
        if view is self._view:
            return
        previous, self._view = self._view, view
        self.caption.setText(f"{view.title} {view.unit}")
        while len(self.curves) > len(view.curves):
            self.graph.removeItem(self.curves.pop())
        while len(self.curves) < len(view.curves):
            item = pg.PlotDataItem(antialias=True)
            item.setDownsampling(auto=True, method="peak")
            item.setClipToView(True)
            self.graph.addItem(item)
            self.curves.append(item)
        self.graph.setLogMode(x=view.log_x, y=False)
        self._update_fills(view)
        for item, curve in zip(self.curves, view.curves, strict=True):
            style = Qt.PenStyle.DashLine if curve.dashed else Qt.PenStyle.SolidLine
            item.setPen(pg.mkPen(curve.color, width=curve.width_px, style=style))
            item.setData(curve.x, curve.y, connect="finite")
            item.setVisible(not view.empty)
        if previous is None or previous.bands != view.bands:
            self._update_bands(view)
        if previous is None or previous.marks != view.marks:
            self._update_marks(view)
        self._zero.setVisible(view.zero_line)
        self.graph.showAxis("bottom", view.show_x_axis)
        self.set_x_range(*view.x_range)
        self._fit_y(view, previous)
        self.empty.setText(view.empty)
        self.empty.setVisible(bool(view.empty))
        self._place_empty()

    def set_x_range(self, start: float, end: float) -> None:
        """Show x from ``start`` to ``end``, in x's units even on a log axis."""
        if self._view is not None and self._view.log_x:
            start, end = np.log10(start), np.log10(end)
        self.graph.setXRange(start, end if end > start else start + 1, padding=0)

    def _update_fills(self, view: PlotView) -> None:
        while len(self.fills) > len(view.fills):
            self.graph.removeItem(self.fills.pop()[0])
        while len(self.fills) < len(view.fills):
            lower, upper = pg.PlotDataItem(), pg.PlotDataItem()
            item = pg.FillBetweenItem(lower, upper, pen=pg.mkPen(None))
            item.setZValue(-5)
            self.graph.addItem(item)
            self.fills.append((item, lower, upper))
        for (item, lower, upper), fill in zip(self.fills, view.fills, strict=True):
            lower.setData(*_finite(fill, fill.lower))
            upper.setData(*_finite(fill, fill.upper))
            color = QColor(fill.color)
            color.setAlphaF(TOKENS.fill_alpha)
            item.setBrush(pg.mkBrush(color))
            item.setVisible(not view.empty)

    def _fit_y(self, view: PlotView, previous: PlotView | None) -> None:
        if view.y_range is not None:
            self._y = None
            self.graph.enableAutoRange(y=False)
            low, high = view.y_range
            self.graph.setYRange(low, high if high > low else low + 1, padding=0)
            return
        if view.y_scope is None:
            self._y = None
            self.graph.enableAutoRange(y=True)
            return
        if (
            previous is None
            or previous.y_scope != view.y_scope
            or view.x_range[1] < previous.x_range[1]
        ):
            self._y = None
        start, end = view.x_range
        for curve in view.curves:
            shown = curve.y[(curve.x >= start) & (curve.x <= end) & np.isfinite(curve.y)]
            if shown.size:
                low, high = float(shown.min()), float(shown.max())
                self._y = (
                    (low, high)
                    if self._y is None
                    else (min(self._y[0], low), max(self._y[1], high))
                )
        self.graph.enableAutoRange(y=False)
        if self._y is not None:
            low, high = self._y
            pad = 0.05 * (high - low) if high > low else max(abs(low) * 0.05, 1e-9)
            self.graph.setYRange(low - pad, high + pad, padding=0)

    def _update_bands(self, view: PlotView) -> None:
        while len(self.bands) > len(view.bands):
            self.graph.removeItem(self.bands.pop())
        while len(self.bands) < len(view.bands):
            item = pg.LinearRegionItem(movable=False, pen=pg.mkPen(None))
            item.setZValue(-10)
            self.graph.addItem(item, ignoreBounds=True)
            self.bands.append(item)
        for item, band in zip(self.bands, view.bands, strict=True):
            item.setRegion((band.start, band.end))
            item.setBrush(pg.mkBrush(band.color))

    def _update_marks(self, view: PlotView) -> None:
        # Labels can change with the marker map even while the data are paused.
        for item in self.marks:
            self.graph.removeItem(item)
        self.marks = []
        for mark in view.marks:
            item = pg.InfiniteLine(
                mark.x,
                angle=90,
                movable=False,
                pen=pg.mkPen(mark.color),
                label=mark.label,
                labelOpts={"position": 0.96, "color": TOKENS.text_muted},
            )
            self.graph.addItem(item, ignoreBounds=True)
            self.marks.append(item)

    def link_x(self, other: Plot) -> None:
        """Share the other panel's x axis."""
        self.graph.setXLink(other.graph)

    def set_hover(self, x: float | None, points: Sequence[tuple[float, str]]) -> None:
        """Show a dashed crosshair and finite 9 px dots, or hide them for None."""
        self.crosshair.setVisible(x is not None)
        if x is None:
            self._dots.clear()
            return
        self.crosshair.setPos(x)
        self._dots.setData(
            [
                {
                    "pos": (x, value),
                    "brush": pg.mkBrush(color),
                    "pen": pg.mkPen(TOKENS.bg_card, width=2),
                }
                for value, color in points
                if np.isfinite(value)
            ]
        )

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.graph.viewport():
            if event.type() == QEvent.Type.Leave:
                self.hovered.emit(None)
            elif event.type() == QEvent.Type.MouseMove:
                scene = self.graph.mapToScene(event.position().toPoint())
                box = self.graph.getViewBox()
                self.hovered.emit(
                    float(box.mapSceneToView(scene).x())
                    if box.sceneBoundingRect().contains(scene)
                    else None
                )
        return super().eventFilter(watched, event)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._place_empty()

    def _place_empty(self) -> None:
        self.empty.setGeometry(self.graph.rect().adjusted(64, 20, -16, -20))


def _finite(fill: Fill, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return the points of ``fill`` where both bounds are finite; a fill can't break at NaN."""
    keep = np.isfinite(fill.lower) & np.isfinite(fill.upper)
    return fill.x[keep], y[keep]
