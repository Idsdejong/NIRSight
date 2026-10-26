"""One-line stream health summary."""

from __future__ import annotations

from textual.markup import escape
from textual.widgets import Static

from fnirs_analyses.monitor.state import MonitorView, trigger_text
from fnirs_analyses.realtime.stats import observed_rate

_STATUS_MARKUP = {
    "live": "[b $success]● live[/]",
    "paused": "[b $warning]‖ paused[/]",
    "stalled": "[b $error]! stalled: no data for 2 s[/]",
    "waiting": "[b]… waiting for data[/]",
}


class StatusBar(Static):
    """Stream identity, nominal vs received rate, sample and gap counts, status, triggers."""

    def show_message(self, text: str) -> None:
        self.update(text)

    def update_view(self, view: MonitorView) -> None:
        rate = observed_rate(view.raw_times)
        received = f"{rate:.2f} Hz received" if rate else "– Hz received"
        self.update(
            f"[b]{escape(view.stream_name)}[/b] · {escape(view.stream_type)} · "
            f"{len(view.raw_channels)} ch · {view.sfreq:g} Hz nominal │ {received} │ "
            f"{view.samples:,} samples │ {view.gaps} gaps │ {_STATUS_MARKUP[view.status]}"
            f" │ {_trigger_status(view)}"
        )


def _trigger_status(view: MonitorView) -> str:
    if view.marker_stream is None:
        return "no trigger stream"
    if not view.trigger_history:
        return "no triggers yet"
    last = view.trigger_history[-1]
    text = escape(trigger_text(last.value, view.trigger_labels))
    if not len(view.raw_times):
        return f"last trigger {text}"
    return f"last trigger {text} · {view.raw_times[-1] - last.time:.0f} s ago"
