"""The Response tab's view: the context, the empty state, the event averages and the Channels
table, from a snapshot, the GUI choices and the shared pair selection.

One module per card: ``averages`` and ``channels``; ``choice`` holds the GUI choices.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from fnirs_analyses.app.views.common import TableView
from fnirs_analyses.app.views.formatting import baseline_text, seconds
from fnirs_analyses.app.views.pairs import PairSelection
from fnirs_analyses.app.views.response.averages import AveragesView, averages_view
from fnirs_analyses.app.views.response.channels import CHANNELS_NOTE, channels_table
from fnirs_analyses.app.views.response.choice import ResponseChoice, response_tap
from fnirs_analyses.core.channels import pairs
from fnirs_analyses.core.events import conditions
from fnirs_analyses.session.snapshot import Snapshot

SESSION_ACTION = "Set them in Session"
TAP_NAMES = {"filtered": "filtered Hb", "hb": "Hb"}


@dataclass(frozen=True, slots=True)
class ResponseView:
    """The whole Response tab; compared by ``key`` (never arrays).

    - ``empty``: why nothing is shown (``""`` when the averages are); ``action`` the label of a
      link to Session that helps (``""`` for none).
    - ``averages``: None while ``empty`` is set.
    - ``row_pairs``: the Channels table's pair per row.
    """

    key: tuple[object, ...]
    context: str = field(compare=False)
    empty: str = field(compare=False)
    action: str = field(compare=False)
    averages: AveragesView | None = field(compare=False)
    channels: TableView = field(compare=False)
    row_pairs: tuple[str, ...] = field(compare=False)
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
    if not empty:
        averages = averages_view(
            data,
            snapshot.source.sfreq,
            found,
            snapshot.markers,
            snapshot.settings.markers,
            roi,
            choice,
        )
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
    )
    return ResponseView(
        key,
        _context(snapshot, tap, roi),
        empty,
        action,
        averages,
        channels_table(names, selection),
        names,
    )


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
