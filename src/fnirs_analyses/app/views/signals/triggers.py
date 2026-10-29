"""The latest ten triggers, with provenance and raw values alongside protocol names."""

from __future__ import annotations

from dataclasses import dataclass

from fnirs_analyses.app.views.common import Align, TableCell, TableRow, TableView
from fnirs_analyses.app.views.formatting import seconds
from fnirs_analyses.session.snapshot import Snapshot


@dataclass(frozen=True, slots=True)
class TriggersView:
    """Trigger provenance, newest-first table or a short empty state."""

    context: str
    table: TableView | None
    empty: str


def triggers_view(snapshot: Snapshot) -> TriggersView:
    """Return the trigger card, including marker-stream and protocol provenance."""
    marker = snapshot.source.marker_source
    protocol = snapshot.settings.protocol
    source = "Values from the file" if marker == "file" else f"Values from marker stream {marker}"
    if marker is None:
        source = "No marker stream"
    names = "no protocol" if protocol is None else f"names from protocol {protocol.name}"
    context = f"{source} · {names} · newest first"
    if not snapshot.triggers:
        return TriggersView(
            context, None, "No marker stream: no triggers" if marker is None else "None yet"
        )
    rows = []
    for trigger in reversed(snapshot.triggers[-10:]):
        entry = None if protocol is None else protocol.entry(trigger.value)
        cell = (
            TableCell(str(trigger.value))
            if entry is None
            else TableCell(entry.name, muted_prefix=f"{trigger.value} ·")
        )
        rows.append(TableRow((TableCell(seconds(trigger.time), Align.RIGHT, mono=True), cell)))
    earlier = len(snapshot.triggers) - len(rows)
    table = TableView(
        (TableCell("Time", Align.RIGHT), TableCell("Value · name")),
        tuple(rows),
        f"{earlier} earlier" if earlier else "",
    )
    return TriggersView(context, table, "")
