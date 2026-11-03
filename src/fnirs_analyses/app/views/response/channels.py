"""The Response Channels table: every pair of the signal with its ROI toggle.

The statistic columns (HbO, HbR, HbT) come with the map (M12.5).
"""

from __future__ import annotations

from collections.abc import Sequence

from fnirs_analyses.app.views.common import TableCell, TableRow, TableView
from fnirs_analyses.app.views.pairs import PairSelection, pair_color

CHANNELS_NOTE = (
    "click a row to add or remove the pair from the ROI · shared with Signals and Quality"
)


def channels_table(pairs: Sequence[str], selection: PairSelection) -> TableView:
    """Return a row per pair in stream order: the pair with its colour swatch, and whether it is
    in the ROI; ROI rows are highlighted."""
    rows = tuple(
        TableRow(
            (
                TableCell(pair, mono=True, swatch=pair_color(selection, pair) or ""),
                TableCell("in ROI" if pair in selection.pairs else "–"),
            ),
            highlighted=pair in selection.pairs,
        )
        for pair in pairs
    )
    selected = sum(pair in selection.pairs for pair in pairs)
    return TableView(
        (TableCell("Channel"), TableCell("ROI")),
        rows,
        f"{selected} of {len(pairs)} in the ROI",
    )
