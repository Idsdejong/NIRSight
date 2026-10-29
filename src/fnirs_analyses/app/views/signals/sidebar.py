"""Signal options and pair rows, derived without Qt."""

from __future__ import annotations

from dataclasses import dataclass

from fnirs_analyses.app.views.pairs import PairSelection, pair_color
from fnirs_analyses.app.views.signals.choice import (
    KIND_LABELS,
    SignalKind,
    SignalsChoice,
    shown_tap,
)
from fnirs_analyses.core.channels import measure_label, measures, pairs
from fnirs_analyses.session.snapshot import Snapshot

PAIRS_NOTE = (
    "Up to 8 pairs get a colour; a pair keeps its colour while selected; more draw as grey "
    "context lines."
)


@dataclass(frozen=True, slots=True)
class KindOption:
    """A radio option and the reason an unavailable option is disabled."""

    kind: SignalKind
    label: str
    enabled: bool
    reason: str


@dataclass(frozen=True, slots=True)
class MeasureOption:
    """A measure's checkbox label and current visibility."""

    measure: str
    label: str
    shown: bool


@dataclass(frozen=True, slots=True)
class PairRow:
    """A pair row with its selection swatch."""

    pair: str
    color: str | None
    selected: bool


@dataclass(frozen=True, slots=True)
class SignalsSidebarView:
    """Signal radios, filter availability, measures and all available pairs."""

    kinds: tuple[KindOption, ...]
    kind: SignalKind
    filtered: bool
    can_filter: bool
    measures: tuple[MeasureOption, ...]
    pairs: tuple[PairRow, ...]
    count: str
    note: str = PAIRS_NOTE
    filter_reason: str = ""


def sidebar_view(
    snapshot: Snapshot, choice: SignalsChoice, selection: PairSelection
) -> SignalsSidebarView:
    """Return sidebar controls for the displayed tap, preserving the requested choice."""
    tap = shown_tap(choice, snapshot)
    kind = SignalKind.HB if tap in ("hb", "filtered") else SignalKind(tap)
    available = pairs(snapshot.source.channels)
    kinds = tuple(
        KindOption(
            item,
            KIND_LABELS[item],
            item.value in snapshot.taps,
            snapshot.unavailable_taps.get(item.value, ""),
        )
        for item in SignalKind
    )
    rows = tuple(
        PairRow(pair, pair_color(selection, pair), pair in selection.pairs) for pair in available
    )
    return SignalsSidebarView(
        kinds,
        kind,
        choice.filtered,
        kind == SignalKind.HB and "filtered" in snapshot.taps,
        tuple(
            MeasureOption(measure, measure_label(measure), measure not in choice.hidden_measures)
            for measure in measures(snapshot.taps[tap].channels)
        ),
        rows,
        f"{sum(row.selected for row in rows)} of {len(rows)}",
        filter_reason=snapshot.unavailable_taps.get("filtered", ""),
    )
