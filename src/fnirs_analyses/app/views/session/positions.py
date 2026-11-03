"""The Positions card: the source's optode positions on the montage map with each channel's
distance, where they come from, the pairs they miss, and what saving new ones replaces.

The card shows for any source of a dataset recording, file or stream; ``PositionsFacts`` (from
``session.dataset.positions_facts``) say what the dataset holds.
"""

from __future__ import annotations

from dataclasses import dataclass

from fnirs_analyses.app.theme import CONTEXT_SERIES
from fnirs_analyses.app.views.montage import ChannelMark, MapView, montage_layout
from fnirs_analyses.core.channels import pairs
from fnirs_analyses.core.montage import Montage
from fnirs_analyses.session.dataset import PositionsFacts
from fnirs_analyses.session.snapshot import SourceInfo

NONE = "None: Hb is unavailable. From file… sets them, e.g. a preset in data/montages"
EDIT_NOTE = "Start from a file: the editor needs a layout"
NO_MAP = "No positions to show"


@dataclass(frozen=True, slots=True)
class PositionsView:
    """The card: the map, where the positions come from, the pairs without one (``""`` for
    none), whether Edit on map can start (with a note when it can't), and the question asked
    before saving replaces the subject's files (``""`` when there are none)."""

    map: MapView
    origin: str
    missing: str
    can_edit: bool
    edit_note: str
    replaces: str


def positions_view(info: SourceInfo, facts: PositionsFacts) -> PositionsView:
    """Return the card for the source ``info`` of a recording the dataset facts ``facts`` are
    of."""
    montage = info.montage
    names = tuple(pairs(info.channels))
    subject = f"sub-{facts.subject}"
    if montage is None:
        origin = NONE
    elif facts.file is not None:
        origin = f"From {subject}'s {facts.file.name.removeprefix(subject + '_')} · 3D, in mm"
    else:
        origin = "From the source; saving writes them as the subject's optodes.tsv"
    missing = () if montage is None else montage.missing(names)
    replaces = ""
    if facts.file is not None:
        used = f", used by its {_runs(facts.runs)}" if facts.runs else ""
        replaces = f"Replaces {subject}'s positions{used}."
    return PositionsView(
        distance_map(montage, names),
        origin,
        f"No positions for {', '.join(missing)}" if missing else "",
        montage is not None,
        "" if montage is not None else EDIT_NOTE,
        replaces,
    )


def distance_map(montage: Montage | None, names: tuple[str, ...]) -> MapView:
    """Return the map of ``names`` with each channel labelled with its distance in mm."""
    if montage is None:
        return MapView(None, (), NO_MAP)
    shown = tuple(pair for pair in names if pair in montage.pairs)
    if not shown:
        return MapView(None, (), NO_MAP)
    layout = montage_layout(montage, shown)
    distances = dict(zip(shown, montage.distances_mm(shown), strict=True))
    marks = tuple(
        ChannelMark(
            pair,
            CONTEXT_SERIES,
            label=f"{distances[pair]:.1f}",
            tooltip=f"{pair} · {distances[pair]:.1f} mm",
        )
        for pair in shown
    )
    return MapView(layout, marks)


def _runs(n: int) -> str:
    return f"{n} run" if n == 1 else f"{n} runs"
