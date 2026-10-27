"""The Textual app: connects a StreamSource, runs the pipeline, refreshes the panels."""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Mapping
from pathlib import Path

import numpy as np
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import Footer, Input

from fnirs_analyses.monitor.messages import MeasureToggled, PairToggled, SignalChosen
from fnirs_analyses.monitor.state import MonitorState, MonitorView, step_window, visible_channels
from fnirs_analyses.monitor.widgets.channel_picker import ChannelPicker
from fnirs_analyses.monitor.widgets.quality_table import QualityTable
from fnirs_analyses.monitor.widgets.signal_plot import SignalPlot
from fnirs_analyses.monitor.widgets.status_bar import StatusBar
from fnirs_analyses.monitor.widgets.trigger_list import TriggerList
from fnirs_analyses.realtime.channels import describe_channels, pairs
from fnirs_analyses.realtime.processing import RAW, SIGNAL_KINDS, Baseline, SignalPipeline
from fnirs_analyses.realtime.source import StreamSource
from fnirs_analyses.realtime.stats import StreamHealth
from fnirs_analyses.realtime.triggers import TriggerLog, rest_block


class MonitorApp(App[None]):
    """Live terminal monitor for one fNIRS stream.

    ``connect`` opens the stream (it may block; it runs in a worker thread) and
    returns a :class:`StreamSource`. It is injected so tests can pass a fake.
    """

    # Absolute, because Textual resolves a relative path against a subclass's module.
    CSS_PATH = Path(__file__).with_name("monitor.tcss")
    TITLE = "fNIRS stream monitor"
    BINDINGS = [
        Binding("p", "toggle_pause", "Pause"),
        Binding("plus,equals_sign", "window(1)", "Longer"),
        Binding("minus", "window(-1)", "Shorter"),
        Binding("o", "next_signal", "Signal"),
        Binding("a", "all_pairs", "All pairs"),
        Binding("n", "no_pairs", "No pairs"),
        Binding("slash", "focus_filter", "Filter"),
        Binding("r", "reconnect", "Reconnect", show=False),
        Binding("q", "quit", "Quit"),
        Binding("ctrl+c", "quit", "Quit", show=False, priority=True),
    ]

    def __init__(
        self,
        connect: Callable[[], StreamSource],
        *,
        refresh_ms: int = 250,
        window_seconds: float = 60,
        max_window_seconds: float = 300,
        initial_pairs: int = 1,
        trigger_labels: Mapping[int, str] | None = None,
    ) -> None:
        super().__init__()
        self._connect = connect
        self.refresh_ms = refresh_ms
        self.max_window_seconds = max_window_seconds
        self.initial_pairs = initial_pairs
        self.state = MonitorState(signal=RAW, window_seconds=window_seconds)
        self.source: StreamSource | None = None
        self.pipeline: SignalPipeline | None = None
        self.health: StreamHealth | None = None
        self.first_time: float | None = None
        self.trigger_labels = dict(trigger_labels or {})
        self.triggers = TriggerLog()
        self._early_markers: list[tuple[np.ndarray, np.ndarray]] = []

    def compose(self) -> ComposeResult:
        yield StatusBar("Starting…", classes="panel")
        with Horizontal(id="body"):
            yield ChannelPicker(list(SIGNAL_KINDS), classes="panel")
            with Vertical(id="main"):
                yield SignalPlot(classes="panel")
                with Horizontal(id="bottom"):
                    yield QualityTable(classes="panel")
                    yield TriggerList(classes="panel")
        yield Footer()

    def on_mount(self) -> None:
        self.connect_stream()

    def on_unmount(self) -> None:
        if self.source is not None:
            self.source.close()

    # -- connection ---------------------------------------------------------

    @work(thread=True, exclusive=True)
    def connect_stream(self) -> None:
        self.call_from_thread(self._show_status, "Connecting to the LSL stream…")
        try:
            source = self._connect()
        except Exception as error:  # any failure belongs in the UI, not a traceback
            self.call_from_thread(self._connection_failed, str(error))
            return
        try:
            self.call_from_thread(self._start, source)
        except RuntimeError:  # the app closed while we were connecting
            source.close()

    def _show_status(self, text: str) -> None:
        self.query_one(StatusBar).show_message(text)

    def _connection_failed(self, message: str) -> None:
        self._show_status("[b $error]Not connected[/] · press r to retry")
        self.notify(message, title="Could not connect", severity="error", timeout=30)

    def _start(self, source: StreamSource) -> None:
        if source.sfreq <= 0:
            source.close()
            self._connection_failed("The stream has no nominal sample rate to size the window")
            return
        self.source = source
        channels = describe_channels(source.channel_names)
        capacity = math.ceil(self.max_window_seconds * source.sfreq)
        self.pipeline = SignalPipeline(channels, capacity)
        self.health = StreamHealth(source.sfreq)
        for pair in pairs(channels)[: self.initial_pairs]:
            self.state.select_pair(pair)
        self.set_interval(self.refresh_ms / 1000, self.tick)
        self.refresh_panels()

    # -- data flow ----------------------------------------------------------

    def tick(self) -> None:
        """Pull new samples (never blocks), process them, redraw."""
        times, values = self.source.poll()
        if len(times):
            if self.first_time is None:
                self.first_time = float(times[0])
            self.health.update(times, time.monotonic())
            self.pipeline.push(times - self.first_time, values)
        self._receive_triggers()
        self.refresh_panels()

    def _receive_triggers(self) -> None:
        """Log new triggers on the data's time axis; the first rest block sets the baseline."""
        times, values = self.source.poll_markers()
        if len(times):
            self._early_markers.append((times, values))
        if self.first_time is None or not self._early_markers:
            return  # keep them until the first sample fixes the time axis
        for times, values in self._early_markers:
            self.triggers.add(times - self.first_time, values)
        self._early_markers.clear()
        block = rest_block(self.triggers.triggers)
        if block is not None and self.pipeline.baseline is None:
            self.pipeline.set_baseline(Baseline(*block))

    def refresh_panels(self) -> None:
        if self.pipeline is None:
            return
        view = self._build_view()
        for panel in self.query(".panel"):
            panel.update_view(view)

    def _build_view(self) -> MonitorView:
        signal = self.pipeline.signals[self.state.signal]
        raw = self.pipeline.signals[RAW]
        seconds, end = self.state.window_seconds, self.state.paused_at
        times, values = signal.window.last(seconds, end)
        raw_times, raw_values = raw.window.last(seconds, end)
        shown_end = end if end is not None else (raw_times[-1] if len(raw_times) else 0.0)
        return MonitorView(
            stream_name=self.source.name,
            stream_type=self.source.stream_type,
            sfreq=self.source.sfreq,
            status=self._status(),
            samples=self.health.samples,
            gaps=self.health.gaps,
            state=self.state,
            channels=signal.channels,
            unit=signal.unit,
            visible=visible_channels(signal.channels, self.state),
            times=times,
            values=values,
            raw_channels=raw.channels,
            raw_times=raw_times,
            raw_values=raw_values,
            marker_stream=self.source.marker_stream,
            triggers=self.triggers.between(shown_end - seconds, shown_end),
            trigger_history=self.triggers.triggers,
            trigger_labels=self.trigger_labels,
            baseline_note=self._baseline_note(),
        )

    def _baseline_note(self) -> str | None:
        if self.pipeline.baseline is not None:
            return None
        if self.source.marker_stream is None:
            return "no trigger stream"
        return "no rest trigger received"

    def _status(self) -> str:
        if self.state.paused:
            return "paused"
        if not self.health.samples:
            return "waiting"
        if self.health.stalled(time.monotonic()):
            return "stalled"
        return "live"

    # -- input --------------------------------------------------------------

    def on_pair_toggled(self, message: PairToggled) -> None:
        if message.selected:
            self.state.select_pair(message.pair)
        else:
            self.state.deselect_pair(message.pair)
        self.refresh_panels()

    def on_measure_toggled(self, message: MeasureToggled) -> None:
        if message.shown:
            self.state.hidden_measures.discard(message.measure)
        else:
            self.state.hidden_measures.add(message.measure)
        self.refresh_panels()

    def on_signal_chosen(self, message: SignalChosen) -> None:
        if message.signal in SIGNAL_KINDS:
            self.state.signal = message.signal
            self.refresh_panels()

    def action_toggle_pause(self) -> None:
        if self.state.paused:
            self.state.paused_at = None
        elif self.health is not None and self.health.last_timestamp is not None:
            self.state.paused_at = self.health.last_timestamp - self.first_time
        self.refresh_panels()

    def action_window(self, step: int) -> None:
        self.state.window_seconds = step_window(
            self.state.window_seconds, step, self.max_window_seconds
        )
        self.refresh_panels()

    def action_next_signal(self) -> None:
        kinds = list(SIGNAL_KINDS)
        self.state.signal = kinds[(kinds.index(self.state.signal) + 1) % len(kinds)]
        self.refresh_panels()

    def action_all_pairs(self) -> None:
        if self.pipeline is not None:
            for pair in pairs(self.pipeline.signals[RAW].channels):
                self.state.select_pair(pair)
            self.refresh_panels()

    def action_no_pairs(self) -> None:
        self.state.pair_colors.clear()
        self.refresh_panels()

    def action_focus_filter(self) -> None:
        self.query_one("#pair-filter", Input).focus()

    def action_reconnect(self) -> None:
        if self.source is None:
            self.connect_stream()
