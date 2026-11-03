"""Generic plot data, reusable for time signals, frequency responses and model fits."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True, slots=True, eq=False)
class Curve:
    """A labelled series: read-only x/y views, NaN breaking the line; ``dashed`` for a
    comparison."""

    label: str
    color: str
    x: np.ndarray
    y: np.ndarray
    width_px: float = 2.0
    dashed: bool = False


@dataclass(frozen=True, slots=True)
class Band:
    """A shaded range on the x axis."""

    start: float
    end: float
    color: str


@dataclass(frozen=True, slots=True)
class Mark:
    """A vertical line with a label at the top."""

    x: float
    label: str
    color: str


@dataclass(frozen=True, slots=True, eq=False)
class PlotView:
    """A figure caption, series, overlays, fixed x range and empty state; ``log_x`` draws x on a
    log scale (``x_range`` stays in x's units). With ``y_scope`` None, y fits the visible data;
    otherwise y only grows while ``y_scope`` stays equal (and x doesn't move back)."""

    title: str
    unit: str
    curves: tuple[Curve, ...]
    bands: tuple[Band, ...]
    marks: tuple[Mark, ...]
    x_range: tuple[float, float]
    zero_line: bool
    show_x_axis: bool
    empty: str = ""
    log_x: bool = False
    y_scope: object = None
