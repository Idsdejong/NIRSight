"""Tests for sources/trigger_outlet.py: a trigger sent comes back through the session's own
marker inlet, at the time the outlet returned."""

from __future__ import annotations

import time
from uuid import uuid4

import numpy as np
import pytest
from mne_lsl.lsl import StreamInfo, StreamOutlet, local_clock

from fnirs_analyses.sources.lsl import LslSource, discover
from fnirs_analyses.sources.trigger_outlet import TriggerOutlet
from tests.fnirs_analyses import helpers


def test_a_closed_outlet_refuses_to_send_and_closes_once() -> None:
    outlet = TriggerOutlet(f"test-trigger-{uuid4().hex}")
    outlet.close()
    outlet.close()

    assert outlet.closed
    assert not outlet.has_consumers
    with pytest.raises(RuntimeError, match="closed"):
        outlet.send(3)


def test_a_value_outside_1_to_255_is_refused() -> None:
    outlet = TriggerOutlet(f"test-trigger-{uuid4().hex}")
    try:
        with pytest.raises(ValueError, match="1–255"):
            outlet.send(256)
    finally:
        outlet.close()


@pytest.mark.lsl
def test_its_stream_is_what_discovery_finds() -> None:
    trigger = TriggerOutlet(f"test-trigger-{uuid4().hex}")
    try:
        found = []

        def listed() -> bool:
            found[:] = [s for s in discover(1.0) if s.name == trigger.name]
            return bool(found)

        helpers.wait_for(listed, timeout_seconds=10.0)
        assert found == [trigger.stream]
    finally:
        trigger.close()


@pytest.mark.lsl
def test_a_trigger_loops_back_through_the_marker_inlet() -> None:
    key = uuid4().hex
    data_info = StreamInfo(f"test-data-{key}", "NIRS", 2, 4.0, "float64", f"data-{key}")
    data_info.set_channel_names(["S1_D1 760", "S1_D1 850"])
    data_outlet = StreamOutlet(data_info)
    trigger = TriggerOutlet(f"test-trigger-{key}")
    streams = []

    def both_found() -> bool:
        streams[:] = discover(1.0)
        return {data_outlet.name, trigger.name} <= {s.name for s in streams}

    try:
        helpers.wait_for(both_found, timeout_seconds=10.0)
        data = next(s for s in streams if s.name == data_outlet.name)
        markers = next(s for s in streams if s.name == trigger.name)
        assert markers.source_id == f"nirsight-test-trigger-{key}"
        assert markers.n_channels == 1 and markers.irregular
        source = LslSource.open(data, markers)
        try:
            helpers.wait_for(lambda: trigger.has_consumers, timeout_seconds=2.0)
            time.sleep(0.05)
            data_outlet.push_sample(np.array([1.0, 2.0]), local_clock())
            sent = trigger.send(9)
            events, times = [], []

            def arrived() -> bool:
                chunk = source.poll()
                events.extend(chunk.marker_values)
                times.extend(chunk.marker_times)
                return bool(events)

            helpers.wait_for(arrived)
            assert events == ["9"]
            # the inlet's clock correction moves a same-host stamp by microseconds
            assert times[0] == pytest.approx(sent, abs=1e-3)
        finally:
            source.close()
    finally:
        trigger.close()
