"""The latest ten markers, with provenance and raw values alongside their names."""

from __future__ import annotations

from dataclasses import dataclass

from fnirs_analyses.app.views.common import Align, TableCell, TableRow, TableView
from fnirs_analyses.app.views.formatting import seconds
from fnirs_analyses.session.snapshot import Snapshot


@dataclass(frozen=True, slots=True)
class MarkersView:
    """Marker provenance, newest-first table or a short empty state."""

    context: str
    table: TableView | None
    empty: str


def markers_view(snapshot: Snapshot) -> MarkersView:
    """Return the marker card, including the marker source and the marker map."""
    marker = snapshot.source.marker_source
    marker_map = snapshot.settings.markers
    source = "Values from the file" if marker == "file" else f"Values from marker stream {marker}"
    if marker is None:
        source = "No marker stream"
    names = "names from the marker map" if marker_map.entries else "no marker map"
    context = f"{source} · {names} · newest first"
    if not snapshot.markers:
        return MarkersView(
            context, None, "No marker stream: no markers" if marker is None else "None yet"
        )
    rows = []
    for item in reversed(snapshot.markers[-10:]):
        entry = marker_map.entry(item.value)
        cell = (
            TableCell(item.value)
            if entry is None
            else TableCell(entry.name, muted_prefix=f"{item.value} ·")
        )
        rows.append(TableRow((TableCell(seconds(item.time), Align.RIGHT, mono=True), cell)))
    earlier = len(snapshot.markers) - len(rows)
    table = TableView(
        (TableCell("Time", Align.RIGHT), TableCell("Value · name")),
        tuple(rows),
        f"{earlier} earlier" if earlier else "",
    )
    return MarkersView(context, table, "")
