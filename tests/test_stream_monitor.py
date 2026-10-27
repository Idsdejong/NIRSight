from __future__ import annotations

import asyncio
import math
from collections.abc import Awaitable, Callable

import numpy as np
import pytest
from textual.pilot import Pilot
from textual.widgets import Checkbox, SelectionList

from fnirs_analyses.monitor.app import MonitorApp
from fnirs_analyses.monitor.state import MonitorState, step_window, visible_channels
from fnirs_analyses.monitor.widgets.quality_table import QualityTable
from fnirs_analyses.monitor.widgets.signal_plot import SignalPlot, decimate, nice_ticks
from fnirs_analyses.monitor.widgets.status_bar import StatusBar
from fnirs_analyses.monitor.widgets.trigger_list import TriggerList
from fnirs_analyses.realtime import processing
from fnirs_analyses.realtime.channels import describe_channels
from fnirs_analyses.realtime.processing import Baseline

# ---------------------------------------------------------------------------
# state
# ---------------------------------------------------------------------------


def test_select_pair_reuses_lowest_free_color() -> None:
    state = MonitorState(signal="Raw intensity", window_seconds=60)
    for pair in ["S1_D1", "S2_D1", "S3_D1"]:
        state.select_pair(pair)
    state.deselect_pair("S1_D1")
    state.select_pair("S4_D1")
    state.select_pair("S2_D1")  # already selected: keeps its color

    assert state.pair_colors == {"S2_D1": 1, "S3_D1": 2, "S4_D1": 0}


def test_visible_channels_filters_pairs_and_hidden_measures() -> None:
    channels = describe_channels(["S1_D1 760", "S1_D1 850", "S2_D1 760", "S2_D1 850"])
    state = MonitorState(signal="Raw intensity", window_seconds=60, hidden_measures={"850"})
    state.select_pair("S2_D1")

    assert [channel.name for channel in visible_channels(channels, state)] == ["S2_D1 760"]


def test_step_window_moves_through_choices_within_maximum() -> None:
    assert step_window(60, 1, maximum=300) == 120
    assert step_window(60, -1, maximum=300) == 30
    assert step_window(10, -1, maximum=300) == 10
    assert step_window(120, 1, maximum=120) == 120


def test_decimate_keeps_extremes() -> None:
    times = np.arange(1000.0)
    values = np.zeros(1000)
    values[500] = 9.0

    kept_times, kept_values = decimate(times, values, bins=50)

    assert len(kept_times) <= 100
    assert 9.0 in kept_values
    assert np.all(np.diff(kept_times) > 0)


def test_nice_ticks_are_round_and_inside_the_range() -> None:
    assert nice_ticks(423.3, 483.3, count=6) == [430, 440, 450, 460, 470, 480]
    np.testing.assert_allclose(nice_ticks(0.189, 0.27, count=6), [0.2, 0.22, 0.24, 0.26])
    assert nice_ticks(0.5, 0.5, count=6) == [0.5]
    assert nice_ticks(0.0, math.inf, count=6) == []


# ---------------------------------------------------------------------------
# app (headless, fake stream)
# ---------------------------------------------------------------------------


class FakeSource:
    """Four channels at 10 Hz; polls alternate between nothing and the next 0.5 s."""

    name = "Fake"
    stream_type = "NIRS"
    sfreq = 10.0
    channel_names = ["S1_D1 760", "S1_D1 850", "S2_D1 760", "S2_D1 850"]
    marker_stream: str | None = None

    def __init__(self, triggers: list[tuple[float, int]] | None = None) -> None:
        self.next_time = 0.0
        self.polls = 0
        self.closed = False
        self.pending_triggers = list(triggers or [])
        if triggers is not None:
            self.marker_stream = "Fake Triggers"

    def poll(self) -> tuple[np.ndarray, np.ndarray]:
        self.polls += 1
        if self.polls % 2:
            return np.empty(0), np.empty((0, len(self.channel_names)))
        times = self.next_time + np.arange(5) / self.sfreq
        self.next_time += 0.5
        return times, 1.0 + 0.05 * np.sin(times)[:, None] * np.arange(1, 5)

    def poll_markers(self) -> tuple[np.ndarray, np.ndarray]:
        """Release each trigger once the data has passed its time."""
        due = [trigger for trigger in self.pending_triggers if trigger[0] < self.next_time]
        self.pending_triggers = self.pending_triggers[len(due) :]
        return np.array([t for t, _ in due]), np.array([v for _, v in due], dtype=np.int64)

    def close(self) -> None:
        self.closed = True


Scenario = Callable[[MonitorApp, Pilot], Awaitable[None]]


async def _until(pilot: Pilot, condition: Callable[[], bool], timeout: float = 5.0) -> None:
    for _ in range(int(timeout / 0.05)):
        if condition():
            return
        await pilot.pause(0.05)
    raise AssertionError("condition not reached")


def _run(
    scenario: Scenario, connect: Callable[[], FakeSource] | None = None, **options
) -> MonitorApp:
    source = FakeSource()
    app = MonitorApp(connect or (lambda: source), refresh_ms=50, **options)

    async def main() -> None:
        async with app.run_test(size=(140, 40)) as pilot:
            await _until(pilot, lambda: app.source is not None and app.health.samples > 0)
            await scenario(app, pilot)

    asyncio.run(main())
    return app


def test_monitor_starts_with_first_pair_and_reports_status() -> None:
    async def scenario(app: MonitorApp, pilot: Pilot) -> None:
        await pilot.pause(0.2)
        plot = app.query_one(SignalPlot)
        assert plot.series == ("S1_D1 760", "S1_D1 850")
        assert plot.panels == ("760", "850")
        assert "Raw intensity (detected light, device units)" in str(plot.border_title)
        status = str(app.query_one(StatusBar).render())
        assert "Fake" in status and "10 Hz nominal" in status and "live" in status
        assert "no trigger stream" in status
        assert app.query_one(TriggerList).row_count == 0
        await pilot.press("o")
        await pilot.pause(0.1)
        assert "· no trigger stream" in str(plot.border_title)

    _run(scenario)


def test_triggers_are_shown_and_the_rest_block_sets_the_baseline() -> None:
    source = FakeSource(triggers=[(0.0, 2), (0.5, 1), (2.0, 2), (3.0, 3)])

    async def scenario(app: MonitorApp, pilot: Pilot) -> None:
        plot = app.query_one(SignalPlot)
        await pilot.press("o")
        await _until(pilot, lambda: len(app.triggers) >= 1)  # panels refresh in the same tick
        assert app.pipeline.baseline is None
        assert "no rest trigger received" in str(plot.border_title)
        await _until(pilot, lambda: len(app.triggers) == 4)
        await pilot.pause(0.2)
        trigger_list = app.query_one(TriggerList)
        status = str(app.query_one(StatusBar).render())
        assert app.pipeline.baseline == Baseline(0.5, 2.0)
        assert "rest block 0–2 s" in str(plot.border_title)
        assert "no rest trigger" not in str(plot.border_title)
        assert plot.triggers == (2, 1, 2, 3)
        assert "last trigger 3" in status
        rows = [str(trigger_list.get_row_at(i)[1]) for i in range(4)]
        assert rows == ["3", "2", "1 rest", "2"]
        assert "Fake Triggers" in str(trigger_list.border_title)

    _run(scenario, connect=lambda: source, trigger_labels={1: "rest"})


def test_space_in_pair_list_toggles_and_shows_the_color_swatch() -> None:
    async def scenario(app: MonitorApp, pilot: Pilot) -> None:
        pair_list = app.query_one("#pairs", SelectionList)
        pair_list.focus()
        pair_list.highlighted = 1
        await pilot.press("space")
        await pilot.pause(0.1)
        assert set(app.state.pair_colors) == {"S1_D1", "S2_D1"}
        assert pair_list.highlighted == 1
        assert str(pair_list.get_option_at_index(1).prompt) == "■ S2_D1"
        await pilot.press("space")
        await pilot.pause(0.1)
        assert str(pair_list.get_option_at_index(1).prompt) == "  S2_D1"

    _run(scenario)


def test_all_and_no_pair_keys() -> None:
    async def scenario(app: MonitorApp, pilot: Pilot) -> None:
        plot = app.query_one(SignalPlot)
        await pilot.press("a")
        await pilot.pause(0.1)
        assert len(plot.series) == 4
        await pilot.press("n")
        await pilot.pause(0.1)
        assert plot.series == ()

    _run(scenario)


def test_unchecking_a_measure_hides_its_channels() -> None:
    async def scenario(app: MonitorApp, pilot: Pilot) -> None:
        checkbox = next(box for box in app.query(Checkbox) if box.name == "850")
        checkbox.value = False
        await pilot.pause(0.2)
        assert app.state.hidden_measures == {"850"}
        assert app.query_one(SignalPlot).series == ("S1_D1 760",)
        assert app.query_one(SignalPlot).panels == ("760",)

    _run(scenario)


def test_signal_key_switches_to_optical_density_after_baseline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(processing, "OD_BASELINE_SECONDS", 2.0)

    async def scenario(app: MonitorApp, pilot: Pilot) -> None:
        await pilot.press("o")
        assert app.state.signal == "Optical density"
        await _until(pilot, lambda: app.query_one(SignalPlot).series != ())

    _run(scenario)


def test_pause_freezes_the_view_but_keeps_receiving() -> None:
    async def scenario(app: MonitorApp, pilot: Pilot) -> None:
        await pilot.press("p")
        paused_at, samples = app.state.paused_at, app.health.samples
        await pilot.pause(0.3)
        assert app.health.samples > samples
        assert app._build_view().times[-1] == paused_at
        assert "paused" in str(app.query_one(StatusBar).render())
        await pilot.press("p")
        assert not app.state.paused

    _run(scenario)


def test_window_keys() -> None:
    async def scenario(app: MonitorApp, pilot: Pilot) -> None:
        await pilot.press("plus")
        assert app.state.window_seconds == 120
        await pilot.press("minus", "minus")
        assert app.state.window_seconds == 30

    _run(scenario)


def test_enter_in_quality_table_toggles_the_pair(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(QualityTable, "refresh_seconds", 0.0)

    async def scenario(app: MonitorApp, pilot: Pilot) -> None:
        table = app.query_one(QualityTable)
        await pilot.pause(0.1)
        table.focus()
        table.move_cursor(row=0)
        pair = table.get_row_at(0)[0].split()[0]
        selected_before = pair in app.state.pair_colors
        await pilot.press("enter")
        await pilot.pause(0.1)
        assert (pair in app.state.pair_colors) != selected_before

    _run(scenario)


def test_quitting_closes_the_source() -> None:
    source = FakeSource()

    async def scenario(app: MonitorApp, pilot: Pilot) -> None:
        await pilot.press("q")

    _run(scenario, connect=lambda: source)
    assert source.closed


def test_failed_connection_can_be_retried() -> None:
    attempts = []
    source = FakeSource()

    def connect() -> FakeSource:
        attempts.append(1)
        if len(attempts) == 1:
            raise RuntimeError("No matching LSL stream was found")
        return source

    app = MonitorApp(connect, refresh_ms=50)

    async def main() -> None:
        async with app.run_test(size=(140, 40)) as pilot:
            await _until(pilot, lambda: "Not connected" in str(app.query_one(StatusBar).render()))
            await pilot.press("r")
            await _until(pilot, lambda: app.source is source)

    asyncio.run(main())
    assert len(attempts) == 2
