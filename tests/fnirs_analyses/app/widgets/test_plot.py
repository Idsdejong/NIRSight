"""Generic plot rendering and the synchronized hover primitives."""

from __future__ import annotations

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from fnirs_analyses.app.views.plot import Band, Curve, Fill, Mark, PlotView
from fnirs_analyses.app.widgets.plot import Plot

pytestmark = pytest.mark.qt


def test_curves_overlays_range_reuse_and_empty(qtbot: QtBot, themed: QApplication) -> None:
    plot = Plot()
    qtbot.addWidget(plot)
    x = np.arange(10.0)
    view = PlotView(
        "HbO",
        "µM",
        (Curve("A", "#3987e5", x, x),),
        (Band(1, 2, "#262624"),),
        (Mark(3, "3 · A", "#6b6a64"),),
        (0, 10),
        True,
        True,
    )
    plot.update_view(view)
    assert len(plot.curves) == len(plot.bands) == len(plot.marks) == 1
    assert plot.graph.viewRange()[0] == [0, 10]
    curve = plot.curves[0]
    plot.update_view(view)
    assert plot.curves[0] is curve
    plot.set_hover(3, ((3, "#3987e5"),))
    assert plot.crosshair.isVisible()
    plot.set_hover(None, ())
    assert not plot.crosshair.isVisible()
    empty = PlotView("OD", "OD", (), (), (), (0, 30), True, True, "Waiting for data")
    plot.update_view(empty)
    assert plot.empty.text() == "Waiting for data" and not plot.curves


def test_y_fits_visible_data_and_mouse_cannot_change_x(qtbot: QtBot, themed: QApplication) -> None:
    plot = Plot()
    qtbot.addWidget(plot)
    plot.show()
    x = np.arange(10.0)
    y = np.array([1000, 1000, 1000, 1000, 4, 5, 6, 7, 8, 9], dtype=float)
    plot.update_view(
        PlotView("raw", "a.u.", (Curve("A", "#3987e5", x, y),), (), (), (5, 9), False, True)
    )
    qtbot.waitUntil(lambda: plot.graph.viewRange()[1][1] < 20)
    assert plot.graph.getViewBox().state["mouseEnabled"] == [False, False]


def test_scoped_y_only_grows_until_the_scope_changes(qtbot: QtBot, themed: QApplication) -> None:
    plot = Plot()
    qtbot.addWidget(plot)
    x = np.arange(20.0)
    y = np.where(x < 10, 100.0, 1.0)

    def view(start: float, scope: object = "hbo", scale: float = 1.0) -> PlotView:
        curve = Curve("A", "#3987e5", x, y * scale)
        return PlotView(
            "HbO", "µM", (curve,), (), (), (start, start + 10), True, True, y_scope=scope
        )

    plot.update_view(view(0))
    assert plot.graph.viewRange()[1][1] > 100
    plot.update_view(view(10))  # the large values scrolled out: y keeps them
    assert plot.graph.viewRange()[1][1] > 100
    plot.update_view(view(10, "hbr"))  # another measure starts over
    assert plot.graph.viewRange()[1][1] < 2
    plot.update_view(view(15, "hbr", 100))
    assert plot.graph.viewRange()[1][1] > 100
    plot.update_view(view(0, "hbr", 0.01))  # x moved back (a restart): starts over
    assert plot.graph.viewRange()[1][1] < 2


def test_fills_skip_nan_and_a_fixed_y_range_wins(qtbot: QtBot, themed: QApplication) -> None:
    plot = Plot()
    qtbot.addWidget(plot)
    x = np.arange(10.0)
    lower = np.where(x < 3, np.nan, x - 1)
    fill = Fill(x, lower, x + 1, "#f8907f")
    view = PlotView(
        "3 · task",
        "µM",
        (Curve("A", "#f8907f", x, x),),
        (),
        (),
        (0, 9),
        True,
        True,
        fills=(fill,),
        y_range=(-50.0, 50.0),
    )
    plot.update_view(view)

    (item, low, _) = plot.fills[0]
    assert len(low.getData()[0]) == 7
    assert plot.graph.viewRange()[1] == [-50.0, 50.0]
    plot.update_view(PlotView("3 · task", "µM", (), (), (), (0, 9), True, True))
    assert plot.fills == []
