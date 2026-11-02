"""LSL specs, launcher discovery and session opening."""

from __future__ import annotations

import numpy as np
import pytest

from fnirs_analyses.session import factory
from fnirs_analyses.session.factory import LslSpec, LslStream, find_lsl_spec, open_session
from fnirs_analyses.session.settings import SessionSettings
from tests.fnirs_analyses import helpers


def test_labels_and_discovery_errors(monkeypatch) -> None:
    first = LslStream("data", "NIRS", "first", "one", 2, 4.0)
    second = LslStream("data", "NIRS", "second", "two", 2, 4.0)
    marker = LslStream("events", "Markers", "marker", "one", 1, 0.0)
    assert LslSpec(first).label == "LSL stream data on host one"
    monkeypatch.setattr(factory, "discover_streams", lambda timeout: (first, second))
    with pytest.raises(ConnectionError, match="hosts: one, two"):
        find_lsl_spec("data")
    with pytest.raises(ConnectionError, match="hosts: none"):
        find_lsl_spec("missing")
    monkeypatch.setattr(factory, "discover_streams", lambda timeout: (first, marker))
    assert find_lsl_spec("data") == LslSpec(first, marker)


@pytest.mark.lsl
def test_open_session_gets_samples_and_markers(tmp_path) -> None:
    from uuid import uuid4

    from mne_lsl.lsl import StreamInfo, StreamOutlet, local_clock

    key = uuid4().hex
    data_info = StreamInfo(f"factory-{key}", "NIRS", 2, 4.0, "float64", key)
    data_info.set_channel_names(["S1_D1 760", "S1_D1 850"])
    marker_info = StreamInfo(f"factory-markers-{key}", "Markers", 1, 0.0, "int32", key + "m")
    data, markers = StreamOutlet(data_info), StreamOutlet(marker_info)
    streams = []

    def found():
        streams[:] = factory.discover_streams(1.0)
        return {data.name, markers.name} <= {s.name for s in streams}

    helpers.wait_for(found, timeout_seconds=10.0)
    spec = LslSpec(
        next(s for s in streams if s.name == data.name),
        next(s for s in streams if s.name == markers.name),
        str(tmp_path / "recordings"),
    )
    with open_session(spec, SessionSettings()) as runner:
        assert data.wait_for_consumers(2.0) and markers.wait_for_consumers(2.0)
        origin = local_clock()
        markers.push_sample(np.array([3], dtype=np.int32), origin)
        data.push_chunk(
            np.array([[1.0, 2.0], [2.0, 3.0], [3.0, 4.0]]),
            np.array([origin, origin + 0.25, origin + 0.5]),
        )
        helpers.wait_for(
            lambda: (
                runner.latest is not None
                and runner.latest.stream.n_samples == 3
                and len(runner.latest.markers) == 1
            )
        )
        assert runner.error is None
        assert runner.latest.source.kind == "lsl"
        assert runner.latest.recording.samples == 3
        assert runner.latest.markers[0].value == "3"
