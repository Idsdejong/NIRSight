"""Log of the triggers received this session, newest first."""

from __future__ import annotations

from rich.text import Text
from textual.widgets import DataTable

from fnirs_analyses.monitor.state import MonitorView, trigger_text


class TriggerList(DataTable):
    """Time and value (with label) of every trigger; rebuilt only when one arrives."""

    def __init__(self, **kwargs) -> None:
        super().__init__(cursor_type="none", zebra_stripes=True, **kwargs)
        self._shown = -1

    def on_mount(self) -> None:
        self.add_column("Time (s)", key="time")
        self.add_column("Trigger", key="trigger")

    def update_view(self, view: MonitorView) -> None:
        if view.marker_stream is None:
            self.border_title = "Triggers · no trigger stream"
        else:
            self.border_title = f"Triggers · {view.marker_stream}"
        history = view.trigger_history
        if len(history) == self._shown:
            return
        self._shown = len(history)
        self.clear()
        for trigger in reversed(history):
            self.add_row(
                Text(f"{trigger.time:.1f}", justify="right"),
                trigger_text(trigger.value, view.trigger_labels),
            )
