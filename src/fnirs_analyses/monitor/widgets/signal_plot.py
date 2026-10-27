"""Time-series plot of the visible channels. The only module that knows plotext."""

from __future__ import annotations

import math

import numpy as np
from textual_plotext import PlotextPlot

from fnirs_analyses.monitor.state import PALETTE, MonitorView, trigger_text
from fnirs_analyses.realtime.channels import ChannelInfo, measure_label, measures
from fnirs_analyses.realtime.processing import RAW

MAX_PAIRS = len(PALETTE)
X_LABEL = "seconds since the monitor's first sample"
TRIGGER_COLOR = (128, 128, 128)  # neutral: not a pair color, not a status color


def nice_ticks(lower: float, upper: float, count: int) -> list[float]:
    """Return round tick positions (steps of 1, 2 or 5 x 10^k), about ``count`` of them."""
    span = upper - lower
    if not math.isfinite(span):
        return []
    if span <= 0:
        return [lower]
    magnitude = 10.0 ** math.floor(math.log10(span / count))
    step = next(m * magnitude for m in (1, 2, 5, 10) if m * magnitude >= span / count)
    first = math.ceil(lower / step) * step
    return [first + i * step for i in range(math.floor((upper - first) / step + 1e-9) + 1)]


def _tick_labels(ticks: list[float]) -> list[str]:
    return [f"{tick:.6g}" for tick in ticks]


def decimate(times: np.ndarray, values: np.ndarray, bins: int) -> tuple[np.ndarray, np.ndarray]:
    """Reduce a finite series to at most ``2 * bins`` points, keeping each bin's extremes.

    Keeps the plot fast for long windows without hiding spikes.
    """
    if len(times) <= 2 * bins:
        return times, values
    edges = np.linspace(0, len(times), bins + 1).astype(int)
    keep = []
    for start, stop in zip(edges[:-1], edges[1:], strict=True):
        segment = values[start:stop]
        keep.extend(sorted({start + int(np.argmin(segment)), start + int(np.argmax(segment))}))
    return times[keep], values[keep]


class SignalPlot(PlotextPlot):
    """The selected pairs over the current window, one stacked panel per measure.

    Each measure (wavelength) gets its own panel and y axis because their levels
    differ: 850 nm light reaches the detector more strongly than 760 nm. A pair
    has the same color in every panel. At most ``MAX_PAIRS`` pairs are drawn, so
    no two share a color.
    """

    series: tuple[str, ...] = ()
    """Names of the channels in the latest draw."""
    panels: tuple[str, ...] = ()
    """Measures with a panel in the latest draw, top to bottom."""
    triggers: tuple[int, ...] = ()
    """Values of the triggers marked in the latest draw."""
    _rows = 1

    def update_view(self, view: MonitorView) -> None:
        drawn = [c for c in view.visible if view.state.pair_colors[c.pair] < MAX_PAIRS]
        groups = {m: [c for c in drawn if c.measure == m] for m in measures(view.channels)}
        self.panels = tuple(measure for measure, channels in groups.items() if channels)
        rows = max(len(self.panels), 1)
        if rows != self._rows:
            self._rows = rows
            self.plt.clear_figure()
            if rows > 1:
                self.plt.subplots(rows, 1)
        else:
            self.plt.clear_data()

        window = view.state.window_seconds
        end = float(view.times[-1]) if len(view.times) else 0.0
        left, right = max(0.0, end - window), max(window, end)
        series = []
        for row in range(rows):
            panel = self.plt.subplot(row + 1, 1) if rows > 1 else self.plt
            measure = self.panels[row] if self.panels else None
            drawn_here, bottom = self._draw(panel, view, groups.get(measure, []))
            series += drawn_here
            for trigger in view.triggers:
                panel.vline(trigger.time, color=TRIGGER_COLOR)
                if row == 0 and bottom is not None:  # bottom edge: the legend is top-left
                    label = trigger_text(trigger.value, view.trigger_labels)
                    panel.text(
                        label, x=trigger.time, y=bottom, color=TRIGGER_COLOR, alignment="left"
                    )
            xticks = nice_ticks(left, right, count=6)
            panel.xlim(left, right)
            panel.xticks(xticks, _tick_labels(xticks))
            panel.xlabel(X_LABEL if row == rows - 1 else None)
            panel.title(measure_label(measure) if measure is not None else None)
        self.series = tuple(series)
        self.triggers = tuple(trigger.value for trigger in view.triggers)
        self.border_title = _title(view, drawn, series)
        self.refresh()

    def _draw(
        self, panel, view: MonitorView, channels: list[ChannelInfo]
    ) -> tuple[list[str], float | None]:
        """Plot ``channels`` into one panel.

        Returns the names of the channels with data and the panel's lowest value
        (None if nothing was drawn).
        """
        bins = max(self.size.width, 10)
        drawn, lows, highs = [], [], []
        for channel in channels:
            column = view.values[:, channel.index]
            finite = np.isfinite(column)
            if not finite.any():
                continue
            times, values = decimate(view.times[finite], column[finite], bins)
            panel.plot(
                times.tolist(),
                values.tolist(),
                marker="braille",
                color=PALETTE[view.state.pair_colors[channel.pair]],
                label=channel.pair,
            )
            drawn.append(channel.name)
            lows.append(float(values.min()))
            highs.append(float(values.max()))
        yticks = nice_ticks(min(lows), max(highs), count=6) if drawn else []
        panel.yticks(yticks, _tick_labels(yticks))
        return drawn, min(lows) if drawn else None


def _title(view: MonitorView, drawn: list[ChannelInfo], series: list[str]) -> str:
    title = f"{view.state.signal} ({view.unit}) · last {view.state.window_seconds:g} s"
    if view.state.signal != RAW and view.baseline_note:
        title = f"{title} · {view.baseline_note}"
    if not view.visible:
        return f"{title} · no channels selected: pick pairs on the left"
    if not series:
        return f"{title} · no data yet"
    shown = {channel.pair for channel in drawn}
    selected = {channel.pair for channel in view.visible}
    if len(shown) < len(selected):
        return f"{title} · showing {len(shown)} of {len(selected)} selected pairs"
    return title
