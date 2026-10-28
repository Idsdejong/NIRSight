"""Tests for sources/file.py: pacing, pause, speed and completeness, with a fake clock.

The synthetic recording runs at 4 Hz from 0 s, so with 0.25 s packets each sample is its own
packet, and a sample at ``t`` is out once the replay position has passed ``t + 0.25``.
"""

from __future__ import annotations

import numpy as np
import pytest

from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.core.triggers import Trigger
from fnirs_analyses.sources.base import Chunk
from fnirs_analyses.sources.file import MAX_SPEED, FileSource, Progress
from tests.fnirs_analyses import helpers


@pytest.fixture
def recording() -> Recording:
    return helpers.as_recording(helpers.synthetic_recording(n_pairs=2), "run.nirs")


def released_times(chunks: list[Chunk]) -> np.ndarray:
    return np.concatenate([chunk.times for chunk in chunks])


def test_the_first_poll_starts_the_clock_and_is_empty(recording: Recording) -> None:
    clock = helpers.FakeClock(100.0)
    source = FileSource(recording, clock=clock)
    clock.advance(50.0)

    assert source.poll().is_empty
    clock.advance(0.25)
    np.testing.assert_array_equal(source.poll().times, [0.0])


@pytest.mark.parametrize(("speed", "end"), [(1.0, 10.0), (2.0, 20.0), (0.5, 5.0)])
def test_after_10_s_the_samples_before_speed_times_10_s_are_out(
    recording: Recording, speed: float, end: float
) -> None:
    clock = helpers.FakeClock()
    source = FileSource(recording, speed=speed, clock=clock)
    chunks = [source.poll()]

    clock.advance(10.0)
    chunks.append(source.poll())

    np.testing.assert_array_equal(released_times(chunks), recording.times[recording.times < end])
    assert source.progress == Progress(end, recording.duration_seconds, speed, False)


def test_pause_stops_time_and_resume_continues(recording: Recording) -> None:
    clock = helpers.FakeClock()
    source = FileSource(recording, clock=clock)
    source.poll()
    clock.advance(5.0)
    source.pause()

    clock.advance(100.0)
    while_paused = source.poll()
    source.resume()
    clock.advance(5.0)
    after = source.poll()

    np.testing.assert_array_equal(while_paused.times, recording.times[recording.times < 5.0])
    assert after.times[0] == 5.0
    assert after.times[-1] == 9.75
    assert source.progress.position_seconds == 10.0
    assert not source.progress.paused


def test_set_speed_mid_run_keeps_the_time_already_played(recording: Recording) -> None:
    clock = helpers.FakeClock()
    source = FileSource(recording, clock=clock)
    chunks = [source.poll()]
    clock.advance(5.0)

    source.set_speed(2.0)
    clock.advance(5.0)
    chunks.append(source.poll())

    np.testing.assert_array_equal(released_times(chunks), recording.times[recording.times < 15.0])


def test_max_speed_gives_everything_in_one_poll(recording: Recording) -> None:
    source = FileSource(recording, speed=MAX_SPEED, clock=helpers.FakeClock())

    chunk = source.poll()

    np.testing.assert_array_equal(chunk.times, recording.times)
    np.testing.assert_array_equal(chunk.values, recording.intensities)
    assert len(chunk.marker_times) == len(recording.triggers)
    assert source.exhausted
    assert source.poll().is_empty
    assert source.progress.position_seconds == recording.duration_seconds


def test_switching_to_max_speed_releases_the_rest(recording: Recording) -> None:
    clock = helpers.FakeClock()
    source = FileSource(recording, clock=clock)
    first = source.poll()

    source.set_speed(MAX_SPEED)
    rest = source.poll()

    np.testing.assert_array_equal(released_times([first, rest]), recording.times)
    assert source.exhausted


def test_random_pacing_releases_every_sample_and_marker_once_in_order(
    recording: Recording, rng: np.random.Generator
) -> None:
    clock = helpers.FakeClock()
    source = FileSource(recording, chunk_seconds=0.6, clock=clock)
    chunks = []
    while not source.exhausted:
        chunks.append(source.poll())
        clock.advance(float(rng.uniform(0.0, 3.0)))
        if rng.random() < 0.2:
            source.set_speed(float(rng.choice([0.5, 1.0, 3.0])))
        if rng.random() < 0.1 and source.progress.paused:
            source.resume()
        elif rng.random() < 0.1:
            source.pause()

    np.testing.assert_array_equal(released_times(chunks), recording.times)
    np.testing.assert_array_equal(
        np.concatenate([chunk.values for chunk in chunks]), recording.intensities
    )
    markers = [
        Trigger(float(time), int(value))
        for chunk in chunks
        for time, value in zip(chunk.marker_times, chunk.marker_values, strict=True)
    ]
    assert markers == list(recording.triggers)


def test_a_marker_comes_with_its_packet(recording: Recording) -> None:
    clock = helpers.FakeClock()
    source = FileSource(recording, clock=clock)
    source.poll()
    clock.advance(20.0)
    before = source.poll()

    clock.advance(0.25)
    with_marker = source.poll()

    assert before.marker_times.tolist() == [0.0]
    np.testing.assert_array_equal(with_marker.times, [20.0])
    assert with_marker.marker_times.tolist() == [20.0]
    assert with_marker.marker_values.tolist() == [3]


def test_chunks_are_read_only(recording: Recording) -> None:
    chunk = FileSource(recording, speed=MAX_SPEED, clock=helpers.FakeClock()).poll()

    for array in [chunk.times, chunk.values, chunk.marker_times, chunk.marker_values]:
        assert not array.flags.writeable


def test_info(recording: Recording) -> None:
    info = FileSource(recording).info

    assert info.name == "run.nirs"
    assert info.kind == "file"
    assert info.channels == recording.channels
    assert info.sfreq == 4.0
    assert info.montage is recording.montage
    assert info.marker_source == "file"
    assert info.length_seconds == recording.duration_seconds


def test_a_recording_without_triggers_has_no_marker_source() -> None:
    synthetic = helpers.synthetic_recording(n_pairs=1)
    channels = describe_channels(synthetic.channel_names)
    recording = Recording("plain", synthetic.times, synthetic.intensities, channels, 4.0)

    source = FileSource(recording, speed=MAX_SPEED, clock=helpers.FakeClock())

    assert source.info.marker_source is None
    assert len(source.poll().times) == len(synthetic.times)
    assert source.exhausted


@pytest.mark.parametrize("speed", [0.0, -1.0, float("nan")])
def test_an_invalid_speed_raises(recording: Recording, speed: float) -> None:
    with pytest.raises(ValueError, match="speed must be > 0"):
        FileSource(recording, speed=speed)
    with pytest.raises(ValueError, match="speed must be > 0"):
        FileSource(recording).set_speed(speed)


def test_an_invalid_chunk_length_raises(recording: Recording) -> None:
    with pytest.raises(ValueError, match="chunk_seconds must be > 0"):
        FileSource(recording, chunk_seconds=0.0)
