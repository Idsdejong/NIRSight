"""The Edit on map dialog's view: the draft positions on the map with each channel's distance,
the channel chosen with the end that moves, a typed distance previewed on the optode's other
channels, the table of distances and what changed, and the warnings.

Pure: ``EditorState`` is the dialog's state, and the edits (``chosen``, ``applied``,
``scaled_to``) return a new one; the geometry is ``core.montage``'s.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from fnirs_analyses.app.theme import CONTEXT_SERIES, TOKENS
from fnirs_analyses.app.views.common import Align, TableCell, TableRow, TableView
from fnirs_analyses.app.views.montage import ChannelMark, MapView, montage_layout
from fnirs_analyses.core.montage import (
    End,
    Montage,
    default_end,
    optode_names,
    other_channels,
    scaled,
    with_distance,
)

WARN_BELOW_MM = 10.0
WARN_ABOVE_MM = 50.0
CHANGED_MM = 0.05  # a distance this close to the original counts as unchanged
NOTE = (
    "Click a channel on the map or in the table, type its distance and press Enter. The chosen "
    "end moves along the channel, so its other channels change too; they are previewed first."
)


@dataclass(frozen=True, slots=True)
class EditorState:
    """The original positions, the draft, the pairs shown, the chosen pair (``""`` for none),
    the end that moves and the distance typed but not applied (None for none)."""

    original: Montage
    draft: Montage
    pairs: tuple[str, ...]
    pair: str = ""
    end: End = End.DETECTOR
    typed: float | None = None


@dataclass(frozen=True, slots=True)
class EditorView:
    """The dialog: its title, the map, the table, the chosen pair's distance and end, the
    preview line (``""`` for none), the warnings (``""`` for none) and whether the draft
    differs from the original."""

    title: str
    map: MapView
    table: TableView
    pair: str
    distance: float | None
    end: End
    preview: str
    warnings: str
    changed: bool
    note: str = NOTE


def start(montage: Montage, pairs: tuple[str, ...]) -> EditorState:
    """Return the editor on ``montage``, with the pairs of ``pairs`` it covers."""
    return EditorState(montage, montage, tuple(p for p in pairs if p in montage.pairs))


def chosen(state: EditorState, pair: str) -> EditorState:
    """Return ``state`` with ``pair`` chosen, moving its end with fewer other channels."""
    if pair not in state.pairs:
        return state
    return replace(state, pair=pair, end=default_end(state.draft, pair), typed=None)


def previewed(state: EditorState) -> Montage | None:
    """Return the draft with the typed distance applied, or None without one."""
    if not state.pair or state.typed is None:
        return None
    return with_distance(state.draft, state.pair, state.typed, state.end)


def applied(state: EditorState) -> EditorState:
    """Return ``state`` with the typed distance applied to the draft."""
    preview = previewed(state)
    return state if preview is None else replace(state, draft=preview, typed=None)


def scaled_to(state: EditorState, median_mm: float) -> EditorState:
    """Return ``state`` with every patch scaled so its median channel distance is
    ``median_mm``."""
    return replace(state, draft=scaled(state.draft, median_mm), typed=None)


def reset(state: EditorState) -> EditorState:
    """Return ``state`` with the draft back at the original positions."""
    return replace(state, draft=state.original, typed=None)


def editor_view(state: EditorState, subject: str) -> EditorView:
    """Return the dialog for ``state``, titled with ``subject`` (``"01"``)."""
    shown = previewed(state) or state.draft
    before = _distances(state.draft, state.pairs)
    after = _distances(shown, state.pairs)
    original = _distances(state.original, state.pairs)
    knocked = set()
    if state.pair and state.typed is not None:
        knocked = set(other_channels(state.draft, state.pair, state.end))
    preview = ""
    if knocked or (state.pair and state.typed is not None):
        moved = optode_names(state.pair)[state.end is End.DETECTOR]
        parts = [
            f"{p} {before[p]:.1f} → {after[p]:.1f} mm"
            for p in (state.pair, *sorted(knocked, key=state.pairs.index))
        ]
        preview = f"Moves {moved}: " + "; ".join(parts)
    marks = tuple(
        ChannelMark(
            pair,
            TOKENS.focus if pair == state.pair else CONTEXT_SERIES,
            outlined=pair == state.pair,
            highlighted=pair in knocked,
            label=(
                f"{before[pair]:.1f} → {after[pair]:.1f}"
                if pair in knocked
                else f"{after[pair]:.1f}"
            ),
            tooltip=f"{pair} · {after[pair]:.1f} mm",
        )
        for pair in state.pairs
    )
    layout = montage_layout(shown, state.pairs)
    return EditorView(
        f"Positions of sub-{subject}",
        MapView(layout, marks),
        _table(state, after, original),
        state.pair,
        after.get(state.pair) if state.pair else None,
        state.end,
        preview,
        _warnings(after),
        _changed(state.draft, state.original),
    )


def _distances(montage: Montage, pairs: tuple[str, ...]) -> dict[str, float]:
    return dict(zip(pairs, (float(d) for d in montage.distances_mm(pairs)), strict=True))


def _table(state: EditorState, after: dict[str, float], original: dict[str, float]) -> TableView:
    rows = []
    for pair in state.pairs:
        was = original[pair]
        changed = abs(after[pair] - was) >= CHANGED_MM
        rows.append(
            TableRow(
                (
                    TableCell(pair, mono=True),
                    TableCell(f"{after[pair]:.1f}", align=Align.RIGHT, mono=True),
                    TableCell(f"{was:.1f}" if changed else "–", align=Align.RIGHT, mono=True),
                ),
                highlighted=pair == state.pair,
            )
        )
    n_changed = sum(abs(after[p] - original[p]) >= CHANGED_MM for p in state.pairs)
    median = float(np.median(list(after.values()))) if after else float("nan")
    return TableView(
        (
            TableCell("Channel"),
            TableCell("Distance (mm)", align=Align.RIGHT),
            TableCell("Changed from", align=Align.RIGHT),
        ),
        tuple(rows),
        f"{n_changed} of {len(state.pairs)} changed · median {median:.1f} mm",
    )


def _warnings(distances: dict[str, float]) -> str:
    outside = [
        f"{pair} {d:.1f}"
        for pair, d in distances.items()
        if not WARN_BELOW_MM <= d <= WARN_ABOVE_MM
    ]
    if not outside:
        return ""
    return f"Outside {WARN_BELOW_MM:g}–{WARN_ABOVE_MM:g} mm: {', '.join(outside)} (saved anyway)"


def _changed(a: Montage, b: Montage) -> bool:
    return a.sources != b.sources or a.detectors != b.detectors
