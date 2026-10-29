"""Quality tab composition; a future montage map can add another pure view here."""

from __future__ import annotations

from dataclasses import dataclass

from fnirs_analyses.app.views.common import Status, TableView, TileView
from fnirs_analyses.app.views.formatting import baseline_text
from fnirs_analyses.app.views.pairs import PairSelection
from fnirs_analyses.app.views.quality.channels import channels_table
from fnirs_analyses.app.views.quality.sidebar import QualitySidebarView, sidebar_view
from fnirs_analyses.core.channels import pairs
from fnirs_analyses.session.snapshot import Flag, Snapshot

CHANNELS_NOTE = "lowest baseline SCI first · click a row to show the pair in Signals"


@dataclass(frozen=True, slots=True)
class QualityView:
    """The quality sidebar, provenance, frozen counts and selectable channel table."""

    sidebar: QualitySidebarView
    context: str
    counts: tuple[TileView, ...] | None
    table: TableView
    row_pairs: tuple[str, ...]
    note: str = CHANNELS_NOTE


def quality_view(snapshot: Snapshot, selection: PairSelection) -> QualityView:
    """Return fixed baseline flags and changing SCI now, including missing-data states."""
    quality = snapshot.quality
    baseline = quality.baseline
    counts = None
    count = len(pairs(snapshot.source.channels))
    if quality.unavailable:
        context = f"Quality unavailable: {quality.unavailable}"
    elif baseline is None:
        context = (
            f"{count} channels · flags pending until the baseline ends: {baseline_text(snapshot)}"
        )
    else:
        context = (
            f"{count} channels · flags fixed at {baseline.window.end:.1f} s from the "
            f"session baseline ({baseline.metrics.n_samples} samples)"
        )
        values = baseline.counts()
        counts = (
            TileView(str(values[Flag.GOOD]), "good", "", "", Status.GOOD),
            TileView(str(values[Flag.CHECK]), "check · kept", "", "", Status.WARNING),
            TileView(str(values[Flag.BAD]), "bad · excluded", "", "", Status.BAD),
        )
    table, row_pairs = channels_table(snapshot, selection)
    return QualityView(
        sidebar_view(snapshot),
        context,
        counts,
        table,
        row_pairs,
        CHANNELS_NOTE
        if baseline is not None
        else "lowest SCI now first · click a row to show the pair in Signals",
    )
