"""LSL specs, and a real stream captured into a dataset, finalized and replayed."""

from __future__ import annotations

import numpy as np
import pytest

from fnirs_analyses.formats.bids.paths import capture_path, recording_path
from fnirs_analyses.formats.bids.read import read_bids_recording
from fnirs_analyses.session import factory
from fnirs_analyses.session.dataset import finish_capture, new_dataset
from fnirs_analyses.session.factory import LslSpec, LslStream, open_session
from fnirs_analyses.session.settings import SessionSettings
from tests.fnirs_analyses import helpers


def test_the_label_names_the_stream_and_host() -> None:
    first = LslStream("data", "NIRS", "first", "one", 2, 4.0)

    spec = LslSpec(first, None, "bids/study/sub-01/nirs/sub-01_task-motor_run-01_nirs.snirf")

    assert spec.label == "LSL stream data on host one"


@pytest.mark.lsl
def test_a_stream_is_captured_finalized_and_replayed(tmp_path) -> None:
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
    dataset = new_dataset(tmp_path / "bids", "study", "motor")
    target = recording_path(dataset, "01", "motor", 1)
    spec = LslSpec(
        next(s for s in streams if s.name == data.name),
        next(s for s in streams if s.name == markers.name),
        str(target),
        age=30,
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
        live = runner.latest
    assert live.source.kind == "lsl"
    assert live.capture.samples == 3 and live.capture.markers == 1
    assert live.source.participant_age_years == 30
    assert capture_path(target).is_file()

    finish_capture(target, age=30)

    replayed = read_bids_recording(target)
    np.testing.assert_array_equal(replayed.times, live.taps["raw"].times)
    np.testing.assert_array_equal(replayed.intensities, live.taps["raw"].values)
    assert replayed.markers == live.markers
    assert replayed.participant_age_years == 30
