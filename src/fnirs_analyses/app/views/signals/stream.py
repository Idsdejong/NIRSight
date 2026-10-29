"""Stream diagnostics; add a definition here to add a line to the card."""

from __future__ import annotations

from fnirs_analyses.app.views.common import Definition
from fnirs_analyses.app.views.formatting import baseline_text, number, seconds
from fnirs_analyses.session.snapshot import Snapshot


def stream_definitions(snapshot: Snapshot) -> tuple[Definition, ...]:
    """Return samples, rates, gaps, backlog, queue and baseline, already formatted."""
    stream = snapshot.stream
    return (
        Definition("Samples", f"{stream.n_samples:,}"),
        Definition(
            "Rate",
            f"{snapshot.source.sfreq:.2f} Hz nominal · {number(stream.received_rate_hz)} received",
        ),
        Definition("Gaps", str(stream.gaps)),
        Definition("Backlog", seconds(stream.backlog_seconds)),
        Definition("Queue", f"{stream.queue_length} chunks"),
        Definition("Baseline", baseline_text(snapshot)),
    )
