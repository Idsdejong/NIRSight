"""The Response tab's view: the context, the empty state, the event averages, the map and the
Channels table, from a snapshot, the GUI choices and the shared pair selection.

One module per card: ``averages`` and ``channels`` (the map and the table); ``statistics`` turns
the GLM and the signal into the statistic they show; ``conditions`` is the sidebar's conditions
table and its edits of the contrast pages; ``choice`` holds the GUI choices.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from fnirs_analyses.app.views.common import LegendItem, TableView
from fnirs_analyses.app.views.formatting import baseline_text, seconds
from fnirs_analyses.app.views.montage import MapView
from fnirs_analyses.app.views.pairs import PairSelection
from fnirs_analyses.app.views.response.averages import AveragesView, averages_view
from fnirs_analyses.app.views.response.channels import (
    CHANNELS_NOTE,
    channels_map,
    channels_table,
    scale_legend,
)
from fnirs_analyses.app.views.response.choice import ResponseChoice, response_tap
from fnirs_analyses.app.views.response.conditions import shown_conditions
from fnirs_analyses.app.views.response.statistics import (
    STATISTIC_NAMES,
    Statistic,
    Statistics,
    correlations,
    glm_values,
    statistics,
)
from fnirs_analyses.core.channels import HB_MEASURES, pairs
from fnirs_analyses.core.events import conditions
from fnirs_analyses.session.snapshot import Snapshot, TapView

SESSION_ACTION = "Set them in Session"
TAP_NAMES = {"filtered": "filtered Hb", "hb": "Hb"}
NONE_SHOWN = "No condition shown: tick one under Conditions"


@dataclass(frozen=True, slots=True)
class ResponseView:
    """The whole Response tab; compared by ``key`` (never arrays).

    - ``empty``: why nothing is shown (``""`` when the averages are); ``action`` the label of a
      link to Session that helps (``""`` for none).
    - ``averages``: None while ``empty`` is set.
    - ``row_pairs``: the Channels table's pair per row.
    - ``map``, ``map_legend``, ``map_note``: the map, its colour scale and what it shows (or why
      it has no values).
    """

    key: tuple[object, ...]
    context: str = field(compare=False)
    empty: str = field(compare=False)
    action: str = field(compare=False)
    averages: AveragesView | None = field(compare=False)
    channels: TableView = field(compare=False)
    row_pairs: tuple[str, ...] = field(compare=False)
    map: MapView = field(compare=False)
    map_legend: tuple[LegendItem, ...] = field(compare=False)
    map_note: str = field(compare=False)
    channels_note: str = field(default=CHANNELS_NOTE, compare=False)


def response_view(
    snapshot: Snapshot, choice: ResponseChoice, selection: PairSelection
) -> ResponseView:
    """Return the Response tab for ``snapshot``: the averages of every condition over the ROI
    (the selected pairs), or the empty state that says what is missing."""
    tap = response_tap(snapshot)
    data = None if tap is None else snapshot.taps[tap]
    names = tuple(pairs(snapshot.source.channels if data is None else data.channels))
    roi = tuple(pair for pair in selection.pairs if pair in names)
    found = conditions(snapshot.settings.markers, snapshot.markers)
    empty, action = _empty(snapshot, tap, found)
    averages = None
    shown = shown_conditions(snapshot.settings.markers, snapshot.markers, choice)
    if not empty and not shown:
        averages = AveragesView((), (), NONE_SHOWN)
    elif not empty:
        averages = averages_view(
            data,
            snapshot.source.sfreq,
            shown,
            snapshot.markers,
            snapshot.settings.markers,
            roi,
            choice,
        )
    values = _statistics(snapshot, data, names, roi, choice)
    response = snapshot.response
    key = (
        tap,
        None if data is None else _owner(data.values),
        snapshot.stream.n_samples,
        snapshot.source,
        snapshot.baseline,
        snapshot.settings.markers,
        snapshot.settings.view_preset,
        snapshot.markers,
        choice,
        selection,
        response.revision,
        response.unavailable,
        snapshot.settings.response,
    )
    return ResponseView(
        key,
        _context(snapshot, tap, roi),
        empty,
        action,
        averages,
        channels_table(names, _measures(data), selection, values, choice.statistic),
        names,
        channels_map(
            snapshot.source.montage, names, selection, values, choice.statistic, choice.measure
        ),
        scale_legend(values, choice.measure),
        _map_note(values, choice),
    )


def _measures(data: TapView | None) -> tuple[str, ...]:
    """Return the haemoglobin measures of ``data``, in HbO, HbR, HbT order."""
    present = set() if data is None else {channel.measure for channel in data.channels}
    return tuple(measure for measure in HB_MEASURES if measure in present)


def _statistics(
    snapshot: Snapshot,
    data: TapView | None,
    names: tuple[str, ...],
    roi: tuple[str, ...],
    choice: ResponseChoice,
) -> Statistics:
    """Return the statistic shown, per pair and measure."""
    if choice.statistic in (Statistic.BETA, Statistic.T):
        found, reason = glm_values(
            snapshot.response, choice.statistic, choice.page, choice.conjunction
        )
    elif data is None:
        found, reason = {}, "Needs Hb"
    else:
        found, reason = correlations(data, snapshot.source.sfreq, choice.statistic, roi)
    return statistics(
        names,
        found,
        choice.statistic,
        choice.threshold(),
        choice.correction,
        choice.alpha,
        reason,
    )


def _map_note(values: Statistics, choice: ResponseChoice) -> str:
    """Return what the map shows: the statistic and page, or why it has no values."""
    if values.unavailable:
        return values.unavailable
    text = STATISTIC_NAMES[choice.statistic]
    if choice.statistic is Statistic.T and choice.conjunction:
        text += " · conjunction of the pages"
    elif choice.statistic in (Statistic.BETA, Statistic.T):
        text += f" · page {choice.page + 1}"
    return text


def _owner(array: np.ndarray) -> int:
    """Return the identity of the buffer behind a history view; a recompute makes a new one."""
    while isinstance(array.base, np.ndarray):
        array = array.base
    return id(array)


def _empty(snapshot: Snapshot, tap: str | None, found: tuple[str, ...]) -> tuple[str, str]:
    if snapshot.stream.n_samples == 0:
        return "Waiting for data", ""
    if tap is None:
        reason = snapshot.unavailable_taps.get("hb", "")
        text = "Needs optode positions for Hb" + (f": {reason}" if reason else "")
        return text, SESSION_ACTION
    if not snapshot.markers:
        if snapshot.source.marker_source is None:
            return "Needs markers: this source has no marker stream", ""
        return "Needs markers: none have arrived yet", ""
    if not found:
        return "No task markers: give a marker value the task role in Session", SESSION_ACTION
    if not snapshot.baseline.complete:
        return f"Waiting for the baseline: {baseline_text(snapshot)}", ""
    return "", ""


def _context(snapshot: Snapshot, tap: str | None, roi: tuple[str, ...]) -> str:
    parts = [f"at {seconds(snapshot.stream.newest_time)}"]
    if tap is not None:
        signal = TAP_NAMES[tap]
        if tap == "filtered":
            signal += f" (preset {snapshot.settings.view_preset.name})"
        parts.append(signal)
    parts.append(f"ROI {len(roi)} pair{'' if len(roi) == 1 else 's'}")
    names = "names from the marker map" if snapshot.settings.markers.entries else "no marker map"
    parts.append(names)
    return " · ".join(parts)
