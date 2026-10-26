"""Per-channel raw-intensity quality over the window, noisiest channels first."""

from __future__ import annotations

import math
import time

from rich.text import Text
from textual.widgets import DataTable

from fnirs_analyses.monitor.messages import PairToggled
from fnirs_analyses.monitor.state import MonitorView
from fnirs_analyses.realtime.stats import channel_stats

CV_FLAG_PERCENT = 10.0
# Fixed widths for the changing columns: re-measuring 96 rows every refresh stalls the UI.
_COLUMNS = {"Channel": None, "✓": 1, "Last": 9, "Mean": 9, "SD": 9, "CV %": 7, "Flag": 7}


def _number(value: float) -> Text:
    return Text(f"{value:.4g}" if math.isfinite(value) else "–", justify="right")


def _cv_sort_key(cell: object) -> float:
    return cell if isinstance(cell, float) else -math.inf


class QualityTable(DataTable):
    """Raw-intensity statistics for every channel; Enter toggles the row's pair.

    Always describes raw intensity, whatever signal is plotted, because CV % is
    only meaningful there. Values refresh at most once per ``refresh_seconds``.
    """

    refresh_seconds = 1.0

    def __init__(self, **kwargs) -> None:
        super().__init__(cursor_type="row", zebra_stripes=True, **kwargs)
        self._pairs: dict[str, str] = {}
        self._selected: set[str] = set()
        self._last_refresh = -math.inf

    def on_mount(self) -> None:
        for label, width in _COLUMNS.items():
            self.add_column(label, width=width, key=label)

    def update_view(self, view: MonitorView) -> None:
        self.border_title = (
            f"Raw-intensity quality · last {view.state.window_seconds:g} s · noisiest first"
        )
        if not self._pairs:
            for channel in view.raw_channels:
                key = str(channel.index)
                self._pairs[key] = channel.pair
                self.add_row(channel.name, "", *[Text("–")] * 4, "", key=key)

        selected = set(view.state.pair_colors)
        if selected != self._selected:
            self._selected = selected
            for key, pair in self._pairs.items():
                self.update_cell(key, "✓", "✓" if pair in selected else "")

        now = time.monotonic()
        if now - self._last_refresh < self.refresh_seconds:
            return
        self._last_refresh = now
        stats = channel_stats(view.raw_values)
        for channel in view.raw_channels:
            key, index = str(channel.index), channel.index
            cv = float(stats.cv_percent[index])
            cells = {
                "Last": _number(stats.last[index]),
                "Mean": _number(stats.mean[index]),
                "SD": _number(stats.sd[index]),
                "CV %": cv if math.isfinite(cv) else "–",
                "Flag": "! noisy" if cv > CV_FLAG_PERCENT else "",
            }
            for column, value in cells.items():
                self.update_cell(key, column, value)

        cursor_key = self.coordinate_to_cell_key(self.cursor_coordinate).row_key
        self.sort("CV %", key=_cv_sort_key, reverse=True)
        if self.has_focus:
            self.move_cursor(row=self.get_row_index(cursor_key), animate=False)

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        event.stop()
        pair = self._pairs[str(event.row_key.value)]
        self.post_message(PairToggled(pair, pair not in self._selected))
