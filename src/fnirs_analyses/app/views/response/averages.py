"""Event averages: one panel per condition, the ROI's mean ± band per haemoglobin species, the
live trial over it, and optionally the earlier trials; every panel on one y scale.

A condition's trials and panel are kept between snapshots (``_HELD``): new samples change them
only while a trial is pending, so between trials, and in every panel but the live one, the same
``PlotView`` comes back and the plot isn't redrawn.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from fnirs_analyses.app.theme import TOKENS, mix
from fnirs_analyses.app.views.common import LegendItem
from fnirs_analyses.app.views.plot import Curve, Fill, Mark, PlotView
from fnirs_analyses.app.views.response.choice import ResponseChoice
from fnirs_analyses.core.channels import measure_label
from fnirs_analyses.core.epochs import Average, Epochs, Exclusion, Spread, average, epochs, pooled
from fnirs_analyses.core.events import Marker, MarkerMap, onsets
from fnirs_analyses.session.snapshot import TapView

MIN_TRIALS_FOR_BAND = 3
SPECIES_COLORS = {"hbo": TOKENS.hbo, "hbr": TOKENS.hbr, "hbt": TOKENS.hbt}
LIVE_WIDTH_PX = 3.0
MEAN_WIDTH_PX = 2.0
EARLIER_WIDTH_PX = 1.0
LIVE_LIGHTER = 0.55  # the live trial's mix toward the text colour, to stand out from the mean
EARLIER_FAINTER = 0.6  # the earlier trials' mix toward the card colour
Y_PAD = 0.05


@dataclass(slots=True, eq=False)
class _Held:
    """A condition's last trials: the buffer and inputs they were cut from, the number of rows
    (which matters only while a trial is pending), and the last panel drawn from them."""

    owner: np.ndarray
    inputs: tuple[Any, ...]
    rows: int
    trials: Epochs
    panel: tuple[tuple[Any, ...], PlotView] | None = None


_HELD: dict[str, _Held] = {}


@dataclass(frozen=True, slots=True, eq=False)
class AveragesView:
    """The panels, their legend, and a muted line on excluded trials (``""`` for none)."""

    panels: tuple[PlotView, ...]
    legend: tuple[LegendItem, ...]
    note: str = ""
    x_label: str = field(default="Seconds from the onset")


def species(data: TapView, show_hbt: bool) -> tuple[str, ...]:
    """Return the haemoglobin measures to draw, in HbO, HbR, HbT order."""
    present = {channel.measure for channel in data.channels}
    wanted = ("hbo", "hbr", "hbt") if show_hbt else ("hbo", "hbr")
    return tuple(measure for measure in wanted if measure in present)


def roi_groups(
    data: TapView, measures: Sequence[str], roi: Sequence[str]
) -> tuple[tuple[int, ...], ...]:
    """Return per measure the columns of ``data`` that belong to the ROI's pairs."""
    pairs = set(roi)
    return tuple(
        tuple(
            index
            for index, channel in enumerate(data.channels)
            if channel.measure == measure and channel.pair in pairs
        )
        for measure in measures
    )


def averages_view(
    data: TapView,
    sfreq: float,
    conditions: Sequence[str],
    markers: Sequence[Marker],
    marker_map: MarkerMap,
    roi: Sequence[str],
    choice: ResponseChoice,
) -> AveragesView:
    """Return one panel per condition, pooled over the ROI pairs ``roi``.

    ``markers`` are the snapshot's markers (session s, the taps' axis). Without ROI pairs every
    panel says so.
    """
    measures = species(data, choice.show_hbt)
    groups = roi_groups(data, measures, roi)
    window = choice.window
    owner = _owner(data.values)
    cut = []
    for value in conditions:
        inputs = (tuple(onsets(markers, value)), window, sfreq, groups)
        held = _HELD.get(value)
        if (
            held is None
            or held.owner is not owner
            or held.inputs != inputs
            or (held.trials.pending and held.rows != len(data.times))
        ):
            trials = epochs(data.times, data.values, inputs[0], window, sfreq)
            held = _Held(owner, inputs, len(data.times), pooled(trials, groups))
            _HELD[value] = held
        cut.append((value, held))
    y_range = _y_range([held.trials for _, held in cut], choice) if roi else None
    panels = []
    for value, held in cut:
        key = (held.trials, measures, marker_map.display(value), data.unit, choice, y_range)
        if held.panel is None or held.panel[0] != key:
            panel = _panel(
                value, held.trials, measures, marker_map, data.unit, choice, y_range, bool(roi)
            )
            held.panel = (key, panel)
        panels.append(held.panel[1])
    trials = [(value, held.trials) for value, held in cut]
    return AveragesView(tuple(panels), _legend(measures, choice), _excluded_note(trials))


def _panel(
    value: str,
    trials: Epochs,
    measures: Sequence[str],
    marker_map: MarkerMap,
    unit: str,
    choice: ResponseChoice,
    y_range: tuple[float, float] | None,
    has_roi: bool,
) -> PlotView:
    mean = average(trials, choice.spread)
    highlighted = _highlighted(trials)
    curves: list[Curve] = []
    fills: list[Fill] = []
    for column, measure in enumerate(measures):
        color = SPECIES_COLORS[measure]
        label = measure_label(measure)
        if choice.earlier_trials:
            faint = mix(color, TOKENS.bg_card, EARLIER_FAINTER)
            curves.extend(
                Curve(f"{label} trial", faint, trials.offsets, trial[:, column], EARLIER_WIDTH_PX)
                for trial in trials.trials
            )
        if _banded(mean, choice):
            fills.append(Fill(trials.offsets, mean.lower[:, column], mean.upper[:, column], color))
        curves.append(
            Curve(f"{label} mean", color, trials.offsets, mean.mean[:, column], MEAN_WIDTH_PX)
        )
        if highlighted is not None:
            curves.append(
                Curve(
                    f"{label} live",
                    mix(color, TOKENS.text, LIVE_LIGHTER),
                    trials.offsets,
                    _read_only(highlighted[:, column]),
                    LIVE_WIDTH_PX,
                )
            )
    n = trials.n_trials
    title = f"{marker_map.display(value)} · {n} trial{'' if n == 1 else 's'}"
    if trials.live is not None:
        title += " · live"
    return PlotView(
        title,
        unit,
        tuple(curves),
        (),
        (Mark(0.0, "onset", TOKENS.tick),),
        (float(trials.offsets[0]), float(trials.offsets[0]) + choice.window.full_seconds),
        True,
        True,
        _panel_empty(trials, has_roi),
        fills=tuple(fills),
        y_range=y_range,
    )


def _highlighted(trials: Epochs) -> np.ndarray | None:
    """Return the live trial, or between trials the last counted one."""
    if trials.live is not None:
        return trials.live
    return trials.trials[-1] if trials.n_trials else None


def _banded(mean: Average, choice: ResponseChoice) -> bool:
    return choice.spread is not Spread.NONE and mean.n_trials >= MIN_TRIALS_FOR_BAND


def _panel_empty(trials: Epochs, has_roi: bool) -> str:
    if not has_roi:
        return "Select channels in the Channels table"
    if trials.n_trials == 0 and trials.live is None:
        return "No trial yet"
    return ""


def _y_range(cut: Sequence[Epochs], choice: ResponseChoice) -> tuple[float, float] | None:
    """Return one y range for every panel: the means with their bands, the highlighted trials
    and, when shown, the earlier trials."""
    parts = []
    for trials in cut:
        mean = average(trials, choice.spread)
        parts.append(mean.mean.ravel())
        if _banded(mean, choice):
            parts += [mean.lower.ravel(), mean.upper.ravel()]
        highlighted = _highlighted(trials)
        if highlighted is not None:
            parts.append(highlighted.ravel())
        if choice.earlier_trials:
            parts.append(trials.trials.ravel())
    values = np.concatenate(parts) if parts else np.empty(0)
    values = values[np.isfinite(values)]
    if not values.size:
        return None
    low, high = float(values.min()), float(values.max())
    pad = Y_PAD * (high - low) if high > low else max(abs(low) * Y_PAD, 1e-3)
    return low - pad, high + pad


def _legend(measures: Sequence[str], choice: ResponseChoice) -> tuple[LegendItem, ...]:
    band = {Spread.SD: " ± SD", Spread.SE: " ± SE", Spread.NONE: ""}[choice.spread]
    items = [
        LegendItem("bar", (SPECIES_COLORS[measure],), f"{measure_label(measure)} mean{band}")
        for measure in measures
    ]
    items.append(
        LegendItem("bar", (mix(TOKENS.hbo, TOKENS.text, LIVE_LIGHTER),), "live or last trial")
    )
    if choice.earlier_trials:
        items.append(
            LegendItem("bar", (mix(TOKENS.hbo, TOKENS.bg_card, EARLIER_FAINTER),), "earlier trials")
        )
    return tuple(items)


def _excluded_note(cut: Sequence[tuple[str, Epochs]]) -> str:
    counts = {reason: 0 for reason in Exclusion}
    for _, trials in cut:
        for _, reason in trials.excluded:
            counts[reason] += 1
    parts = [f"{n} {reason}" for reason, n in counts.items() if n]
    return f"Not counted: {', '.join(parts)}" if parts else ""


def _owner(array: np.ndarray) -> np.ndarray:
    """Return the buffer behind a history view; a recompute makes a new one."""
    while isinstance(array.base, np.ndarray):
        array = array.base
    return array


def _read_only(array: np.ndarray) -> np.ndarray:
    array.flags.writeable = False
    return array
