"""Windowed signal panels: zero-copy histories, protocol overlays and stable equality keys."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from fnirs_analyses.app.theme import CHANNEL_COLORS, CONTEXT_SERIES, TOKENS
from fnirs_analyses.app.views.common import LegendItem
from fnirs_analyses.app.views.formatting import baseline_text, trigger_text
from fnirs_analyses.app.views.pairs import PairSelection, pair_color
from fnirs_analyses.app.views.plot import Band, Curve, Mark, PlotView
from fnirs_analyses.app.views.signals.choice import (
    WINDOWS,
    SignalsChoice,
    chosen_tap,
    shown_tap,
)
from fnirs_analyses.core.blocks import protocol_blocks
from fnirs_analyses.core.channels import measure_label, measures
from fnirs_analyses.core.protocol import Role
from fnirs_analyses.session.snapshot import Snapshot, Tap, TapView

TITLES = {
    "raw": "Raw intensity",
    "od": "Optical density",
    "hb": "Hemoglobin",
    "filtered": "Hemoglobin, filtered",
}
X_LABEL = "Seconds since the session's first sample"


@dataclass(frozen=True, slots=True)
class PlotsView:
    """Signal plots, comparing only the inputs captured in ``key`` (never NumPy arrays)."""

    key: tuple[object, ...]
    title: str = field(compare=False)
    context: str = field(compare=False)
    window_index: int = field(compare=False)
    legend: tuple[LegendItem, ...] = field(compare=False)
    panels: tuple[PlotView, ...] = field(compare=False)
    tap: Tap = field(compare=False)
    x_label: str = field(default=X_LABEL, compare=False)


def _owner(array: np.ndarray) -> int:
    while isinstance(array.base, np.ndarray):
        array = array.base
    return id(array)


def _window(snapshot: Snapshot, choice: SignalsChoice) -> tuple[float, float]:
    newest = snapshot.stream.newest_time or 0.0
    seconds = choice.window_seconds
    return (0.0, newest) if seconds is None else (max(0.0, newest - seconds), max(seconds, newest))


def _context(
    snapshot: Snapshot, choice: SignalsChoice, tap: Tap, bounds: tuple[float, float]
) -> str:
    unit = snapshot.taps[tap].unit
    context = unit
    if tap != "raw":
        context += f" vs {baseline_text(snapshot).replace(', ', ' ', 1)}"
    if tap == "filtered":
        context += f" · preset {snapshot.settings.view_preset.name}"
    window = "whole run" if choice.window_seconds is None else f"last {choice.window_seconds:g} s"
    context += f" · {window} ({bounds[0]:.1f}–{bounds[1]:.1f} s)"
    chosen = chosen_tap(choice)
    if tap != chosen:
        reason = snapshot.unavailable_taps.get(chosen, "Waiting for data")
        unavailable = (
            "Filtered hemoglobin"
            if chosen == "filtered" and "hb" in snapshot.taps
            else TITLES[chosen].split(",")[0]
        )
        context += f" · {unavailable} unavailable: {reason}"
    return context


def _overlays(
    snapshot: Snapshot, bounds: tuple[float, float]
) -> tuple[tuple[Band, ...], tuple[Mark, ...]]:
    start, end = bounds
    newest = snapshot.stream.newest_time or 0.0
    protocol = snapshot.settings.protocol
    marks = tuple(
        Mark(t.time, trigger_text(t.value, protocol), TOKENS.tick)
        for t in snapshot.triggers
        if start <= t.time <= end
    )
    if protocol is None:
        return (), marks
    bands = tuple(
        Band(
            max(start, block.start),
            min(end, block.end if block.end is not None else newest),
            TOKENS.plot_band,
        )
        for block in protocol_blocks(snapshot.triggers, protocol, Role.TASK)
        if block.start < end and (block.end if block.end is not None else newest) > start
    )
    return bands, marks


def _empty(snapshot: Snapshot, tap: Tap, selection: PairSelection) -> str:
    if snapshot.stream.n_samples == 0:
        return "Waiting for data"
    if tap != "raw" and not snapshot.baseline.complete:
        return f"Optical density starts when the baseline is complete: {baseline_text(snapshot)}"
    if not selection.pairs:
        return "Select pairs in the sidebar"
    return ""


def _curves(
    data: TapView, measure: str, selection: PairSelection, window: slice
) -> tuple[Curve, ...]:
    columns = {
        (channel.pair, channel.measure): index for index, channel in enumerate(data.channels)
    }
    curves = []
    for pair, slot in selection.slots:
        column = columns.get((pair, measure))
        if column is not None:
            curves.append(
                Curve(
                    pair,
                    pair_color(selection, pair),
                    data.times[window],
                    data.values[window, column],
                    TOKENS.context_line_px
                    if slot >= len(CHANNEL_COLORS)
                    else TOKENS.signal_line_px,
                )
            )
    return tuple(sorted(curves, key=lambda curve: curve.width_px))


def plots_view(snapshot: Snapshot, choice: SignalsChoice, selection: PairSelection) -> PlotsView:
    """Return panels for the shown measures with a fixed window and view-only array slices."""
    tap = shown_tap(choice, snapshot)
    data = snapshot.taps[tap]
    bounds = _window(snapshot, choice)
    start = max(0, int(np.searchsorted(data.times, bounds[0], side="left")) - 1)
    end = int(
        np.searchsorted(data.times, min(bounds[1], snapshot.stream.newest_time or 0), side="right")
    )
    window = slice(start, end)
    bands, marks = _overlays(snapshot, bounds)
    shown = [
        measure for measure in measures(data.channels) if measure not in choice.hidden_measures
    ]
    empty = _empty(snapshot, tap, selection)
    panels = tuple(
        PlotView(
            measure_label(measure),
            data.unit,
            _curves(data, measure, selection, window),
            bands,
            marks,
            bounds,
            tap != "raw",
            index == len(shown) - 1,
            empty,
        )
        for index, measure in enumerate(shown)
    )
    legend = [
        LegendItem("bar", (pair_color(selection, pair),), pair)
        for pair, slot in selection.slots
        if slot < len(CHANNEL_COLORS)
    ]
    if any(slot >= len(CHANNEL_COLORS) for _, slot in selection.slots):
        legend.append(LegendItem("bar", (CONTEXT_SERIES,), "context"))
    if bands:
        legend.append(LegendItem("swatch", (TOKENS.plot_band,), "task block"))
    key = (
        tap,
        _owner(data.values),
        snapshot.source,
        snapshot.stream.n_samples,
        snapshot.stream.newest_time,
        snapshot.baseline,
        snapshot.settings.view_preset,
        snapshot.settings.protocol,
        snapshot.triggers,
        choice,
        selection,
        tuple(snapshot.unavailable_taps.items()),
    )
    return PlotsView(
        key,
        TITLES[tap],
        _context(snapshot, choice, tap, bounds),
        next(i for i, (seconds, _) in enumerate(WINDOWS) if seconds == choice.window_seconds),
        tuple(legend),
        panels,
        tap,
    )
