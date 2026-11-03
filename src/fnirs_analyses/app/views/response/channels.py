"""The Response Channels table and map: every pair of the signal with its ROI toggle and the
statistic per measure, colored as on the map."""

from __future__ import annotations

from collections.abc import Sequence

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.common import Align, LegendItem, TableCell, TableRow, TableView
from fnirs_analyses.app.views.montage import ChannelMark, MapView, montage_layout
from fnirs_analyses.app.views.pairs import PairSelection, pair_color
from fnirs_analyses.app.views.response.statistics import (
    STATISTIC_NAMES,
    Statistic,
    Statistics,
    formatted,
)
from fnirs_analyses.core.channels import measure_label
from fnirs_analyses.core.montage import Montage

CHANNELS_NOTE = (
    "click a row or a channel on the map to add or remove it from the ROI · shared with Signals "
    "and Quality"
)
NO_POSITIONS = "Needs optode positions: set them in Session"


def channels_table(
    pairs: Sequence[str],
    measures: Sequence[str],
    selection: PairSelection,
    values: Statistics,
    statistic: Statistic,
) -> TableView:
    """Return a row per pair in stream order: the pair with its colour swatch, whether it is in
    the ROI, and the statistic per measure of ``measures`` with its map colour; ROI rows are
    highlighted."""
    rows = tuple(
        TableRow(
            (
                TableCell(pair, mono=True, swatch=pair_color(selection, pair) or ""),
                TableCell("in ROI" if pair in selection.pairs else "–"),
                *(_value_cell(values, measure, pair, statistic) for measure in measures),
            ),
            highlighted=pair in selection.pairs,
        )
        for pair in pairs
    )
    selected = sum(pair in selection.pairs for pair in pairs)
    return TableView(
        (
            TableCell("Channel"),
            TableCell("ROI"),
            *(TableCell(measure_label(measure), align=Align.RIGHT) for measure in measures),
        ),
        rows,
        f"{selected} of {len(pairs)} in the ROI",
    )


def channels_map(
    montage: Montage | None,
    pairs: Sequence[str],
    selection: PairSelection,
    values: Statistics,
    statistic: Statistic,
    measure: str,
) -> MapView:
    """Return the map of ``pairs``: each channel in its colour for ``measure``, ROI channels
    outlined, the value on hover."""
    if montage is None or not set(pairs) & set(montage.pairs):
        return MapView(None, (), NO_POSITIONS)
    layout = montage_layout(montage, tuple(pairs))
    name = STATISTIC_NAMES[statistic]
    marks = tuple(
        ChannelMark(
            segment.pair,
            values.color(measure, segment.pair),
            outlined=segment.pair in selection.pairs,
            tooltip=(
                f"{segment.pair} · {measure_label(measure)} {name} "
                f"{formatted(values.value(measure, segment.pair), statistic)}"
            ),
        )
        for segment in layout.segments
    )
    return MapView(layout, marks)


def scale_legend(values: Statistics, measure: str) -> tuple[LegendItem, ...]:
    """Return the colour scale's legend: negative, below the threshold, positive, then the
    threshold in words."""
    return (
        LegendItem("gradient", (TOKENS.map_negative_high, TOKENS.map_negative_low), "negative"),
        LegendItem("swatch", (TOKENS.map_neutral,), "below"),
        LegendItem(
            "gradient",
            (TOKENS.map_positive_low, TOKENS.map_positive_high),
            values.legend.get(measure, "positive"),
        ),
    )


def _value_cell(values: Statistics, measure: str, pair: str, statistic: Statistic) -> TableCell:
    color = values.color(measure, pair)
    return TableCell(
        formatted(values.value(measure, pair), statistic),
        align=Align.RIGHT,
        mono=True,
        swatch="" if color == TOKENS.map_neutral else color,
    )
