"""Nearest-sample hover values for the coloured signal pairs."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from fnirs_analyses.app.theme import CONTEXT_SERIES
from fnirs_analyses.app.views.formatting import number, trigger_text
from fnirs_analyses.app.views.signals.plots import PlotsView
from fnirs_analyses.session.snapshot import Snapshot


@dataclass(frozen=True, slots=True)
class HoverRow:
    """One coloured pair and its formatted values in panel order."""

    color: str
    pair: str
    values: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class HoverView:
    """A tooltip table and per-panel points at the nearest sample's time."""

    title: str
    unit: str
    columns: tuple[str, ...]
    rows: tuple[HoverRow, ...]
    points: tuple[tuple[tuple[float, str], ...], ...]
    x: float


def hover_view(snapshot: Snapshot, plots: PlotsView, time_seconds: float) -> HoverView | None:
    """Return the nearest sample, None outside the data or without visible panels."""
    times = snapshot.taps[plots.tap].times
    if not plots.panels or not len(times) or not np.isfinite(time_seconds):
        return None
    if time_seconds < times[0] or time_seconds > times[-1]:
        return None
    index = min(int(np.searchsorted(times, time_seconds)), len(times) - 1)
    if index and time_seconds - times[index - 1] <= times[index] - time_seconds:
        index -= 1
    x = float(times[index])
    title = f"{x:.1f} s"
    trigger = next((t for t in reversed(snapshot.triggers) if t.time <= x), None)
    if trigger is not None:
        title += f" · {trigger_text(trigger.value, snapshot.settings.protocol)}"
    unit = plots.panels[0].unit
    spec = {"µM": ".3f", "OD": ".4f", "a.u.": ".4g"}.get(unit, ".4g")
    coloured = [curve for curve in plots.panels[0].curves if curve.color != CONTEXT_SERIES]
    by_panel = [{c.label: c for c in panel.curves} for panel in plots.panels]
    points: list[list[tuple[float, str]]] = [[] for _ in plots.panels]
    rows = []
    for curve in coloured:
        values = []
        for panel_index, curves in enumerate(by_panel):
            current = curves[curve.label]
            position = int(np.searchsorted(current.x, x))
            if position >= len(current.x) or current.x[position] != x:
                return None
            value = float(current.y[position])
            values.append(number(value, spec))
            points[panel_index].append((value, curve.color))
        rows.append(HoverRow(curve.color, curve.label, tuple(values)))
    return HoverView(
        title,
        unit,
        tuple(panel.title for panel in plots.panels),
        tuple(rows),
        tuple(tuple(panel) for panel in points),
        x,
    )
