from __future__ import annotations

import math

import numpy as np
from mne_lsl.lsl import StreamInfo

from fnirs_analyses.realtime.channels import (
    ChannelInfo,
    describe_channels,
    measure_label,
    measures,
    pairs,
)
from fnirs_analyses.realtime.processing import (
    RAW,
    RAW_UNIT,
    Baseline,
    OpticalDensity,
    SignalPipeline,
)
from fnirs_analyses.realtime.source import LslSource
from fnirs_analyses.realtime.stats import StreamHealth, channel_stats, observed_rate
from fnirs_analyses.realtime.triggers import Trigger, TriggerLog, rest_block
from fnirs_analyses.realtime.window import SampleWindow

NAMES = ["S1_D1 760", "S1_D3 760", "S1_D1 850", "S1_D3 850"]

# ---------------------------------------------------------------------------
# channels
# ---------------------------------------------------------------------------


def test_describe_channels_splits_pair_and_measure() -> None:
    channels = describe_channels(NAMES + ["S2_D1 hbo", "aux-1"])

    assert channels[2] == ChannelInfo(2, "S1_D1 850", "S1_D1", "850")
    assert channels[4] == ChannelInfo(4, "S2_D1 hbo", "S2_D1", "hbo")
    assert channels[5] == ChannelInfo(5, "aux-1", "aux-1", "")


def test_pairs_and_measures_keep_stream_order() -> None:
    channels = describe_channels(NAMES)

    assert pairs(channels) == ["S1_D1", "S1_D3"]
    assert measures(channels) == ["760", "850"]


def test_measure_label() -> None:
    assert [measure_label(m) for m in ["760", "hbo", ""]] == ["760 nm", "hbo", "other"]


# ---------------------------------------------------------------------------
# window
# ---------------------------------------------------------------------------


def test_sample_window_keeps_newest_and_slices_by_time() -> None:
    window = SampleWindow(capacity=5, n_channels=2)
    times = np.arange(7.0)
    window.push(times, np.column_stack((times, -times)))

    last_times, last_values = window.last(seconds=2.5)

    assert len(window) == 5
    np.testing.assert_array_equal(last_times, [4.0, 5.0, 6.0])
    np.testing.assert_array_equal(last_values[:, 1], [-4.0, -5.0, -6.0])


def test_sample_window_last_with_end_freezes_the_view() -> None:
    window = SampleWindow(capacity=10, n_channels=1)
    window.push(np.arange(10.0), np.arange(10.0)[:, None])

    times, _ = window.last(seconds=3, end=5.0)

    np.testing.assert_array_equal(times, [3.0, 4.0, 5.0])


def test_sample_window_empty() -> None:
    times, values = SampleWindow(capacity=3, n_channels=2).last(seconds=10)

    assert times.shape == (0,)
    assert values.shape == (0, 2)


# ---------------------------------------------------------------------------
# processing
# ---------------------------------------------------------------------------


def _intensity(times: np.ndarray) -> np.ndarray:
    return np.column_stack((np.full_like(times, 2.0), 2.0 * np.exp(-times / 20.0)))


def test_optical_density_is_nan_until_the_baseline_ends_then_relative_to_it() -> None:
    times = np.arange(0.0, 4.0, 0.5)
    values = np.column_stack((np.full_like(times, 2.0), np.full_like(times, 3.0)))
    values[times >= 2.0, 1] = 3.0 * math.exp(-1.0)
    density = OpticalDensity(baseline_seconds=2.0)

    during = density.process(times[times < 2.0], values[times < 2.0])
    after = density.process(times[times >= 2.0], values[times >= 2.0])

    assert np.isnan(during).all()
    np.testing.assert_allclose(after[:, 0], 0.0)
    np.testing.assert_allclose(after[:, 1], 1.0)


def test_optical_density_after_the_baseline_does_not_depend_on_chunking() -> None:
    times = np.arange(0.0, 30.0, 0.25)
    values = _intensity(times)
    whole = OpticalDensity(baseline_seconds=10.0).process(times, values)

    chunked = OpticalDensity(baseline_seconds=10.0)
    pieces = [
        chunked.process(times[start:stop], values[start:stop])
        for start, stop in [(0, 7), (7, 7), (7, 41), (41, 90), (90, len(times))]
    ]

    assert np.isfinite(whole).all()  # one chunk past the baseline: every sample has a value
    after = times >= 10.0
    np.testing.assert_allclose(np.concatenate(pieces)[after], whole[after])


def test_optical_density_uses_the_given_baseline_window() -> None:
    times = np.arange(0.0, 10.0, 1.0)
    values = np.where(times < 5.0, 1.0, 2.0)[:, None]

    density = OpticalDensity(window=Baseline(5.0, 8.0))

    np.testing.assert_allclose(density.process(times, values)[:, 0], -np.log(values[:, 0] / 2.0))
    assert density.output_unit(RAW_UNIT) == "absorption vs rest block 5–8 s"


def test_signal_pipeline_keeps_raw_and_derived_windows() -> None:
    channels = describe_channels(["S1_D1 760", "S1_D1 850"])
    pipeline = SignalPipeline(channels, capacity=100)
    times = np.arange(0.0, 40.0, 0.5)

    for chunk in (times < 20.0, times >= 20.0):
        pipeline.push(times[chunk], _intensity(times[chunk]))

    raw_times, raw_values = pipeline.signals[RAW].window.last(seconds=100)
    od_times, od_values = pipeline.signals["Optical density"].window.last(seconds=100)
    assert pipeline.signals["Optical density"].channels == channels
    assert pipeline.signals[RAW].unit == RAW_UNIT
    assert pipeline.signals["Optical density"].unit == "absorption vs first 20 s"
    np.testing.assert_array_equal(raw_values, _intensity(times))
    assert np.isnan(od_values[od_times < 20.0]).all()
    assert np.isfinite(od_values[od_times >= 20.0]).all()


def test_set_baseline_recomputes_the_derived_history() -> None:
    pipeline = SignalPipeline(describe_channels(["S1_D1 760", "S1_D1 850"]), capacity=100)
    times = np.arange(0.0, 30.0, 0.5)
    pipeline.push(times, _intensity(times))

    pipeline.set_baseline(Baseline(10.0, 15.0))

    od = pipeline.signals["Optical density"]
    od_times, od_values = od.window.last(seconds=100)
    expected = _intensity(times[(times >= 10.0) & (times < 15.0)]).mean(axis=0)
    assert od.unit == "absorption vs rest block 10–15 s"
    np.testing.assert_array_equal(od_times, times)
    np.testing.assert_allclose(od_values, -np.log(_intensity(times) / expected))
    np.testing.assert_array_equal(pipeline.signals[RAW].window.last(100)[0], times)


# ---------------------------------------------------------------------------
# stats
# ---------------------------------------------------------------------------


def test_channel_stats_cv_and_nan_channels() -> None:
    values = np.array([[1.0, np.nan], [3.0, np.nan]])

    stats = channel_stats(values)

    assert stats.mean[0] == 2.0
    assert stats.cv_percent[0] == 50.0
    assert stats.last[0] == 3.0
    assert np.isnan(stats.mean[1])


def test_observed_rate() -> None:
    assert observed_rate(np.arange(11) / 4.0) == 4.0
    assert observed_rate(np.array([1.0])) is None


def test_stream_health_counts_gaps_across_chunks_and_stalls() -> None:
    health = StreamHealth(sfreq=10.0)
    health.update(np.array([0.0, 0.1, 0.2]), now=100.0)
    health.update(np.array([0.5, 0.6]), now=100.5)  # 0.3 s gap at the chunk boundary

    assert health.samples == 5
    assert health.gaps == 1
    assert not health.stalled(now=101.0)
    assert health.stalled(now=103.0)


# ---------------------------------------------------------------------------
# triggers
# ---------------------------------------------------------------------------


def test_rest_block_runs_from_the_first_rest_trigger_to_the_next_trigger() -> None:
    log = TriggerLog()
    log.add(np.array([3.0, 5.0, 25.0, 35.0]), np.array([2, 1, 2, 1]))

    assert rest_block(log.triggers) == (5.0, 25.0)
    assert rest_block(log.triggers[:2]) is None  # rest block not finished yet
    assert rest_block([Trigger(0.0, 2)]) is None


def test_trigger_log_between_and_last() -> None:
    log = TriggerLog()
    log.add(np.array([0.0, 20.0, 30.0]), np.array([1, 2, 3]))

    assert [t.value for t in log.between(0.0, 30.0)] == [2, 3]  # start excluded, end included
    assert log.last == Trigger(30.0, 3)
    assert TriggerLog().last is None


# ---------------------------------------------------------------------------
# source
# ---------------------------------------------------------------------------


class _ChunkInlet:
    """Stands in for an LSL inlet: returns queued chunks, then nothing."""

    def __init__(
        self, chunks: list[tuple[object, np.ndarray]], info: StreamInfo | None = None
    ) -> None:
        self.chunks = chunks
        self.info = info
        self.closed = False

    def pull_chunk(self, timeout: float, max_samples: int = 1024) -> tuple[object, np.ndarray]:
        assert timeout == 0.0
        if self.chunks:
            return self.chunks.pop(0)
        return np.empty((0, 3), dtype=np.float32), np.empty(0)

    def get_sinfo(self) -> StreamInfo | None:
        return self.info

    def close_stream(self) -> None:
        self.closed = True


def test_lsl_source_poll_handles_empty_and_full_chunks() -> None:
    info = StreamInfo("Aurora", "NIRS", 3, 4.0, "float32", "test-source")
    info.set_channel_names(["S1_D1 760", "S1_D1 850", "S2_D1 760"])
    samples = np.arange(6, dtype=np.float32).reshape(2, 3)
    inlet = _ChunkInlet([(samples, np.array([1.0, 1.25]))])
    source = LslSource(inlet, info)

    times, values = source.poll()
    empty_times, empty_values = source.poll()
    source.close()

    assert source.channel_names == ["S1_D1 760", "S1_D1 850", "S2_D1 760"]
    np.testing.assert_array_equal(values, samples)
    assert values.dtype == np.float64
    assert empty_times.shape == (0,)
    assert empty_values.shape == (0, 3)
    assert inlet.closed
    assert source.marker_stream is None
    assert source.poll_markers()[0].shape == (0,)


def test_lsl_source_reads_numeric_and_string_triggers() -> None:
    info = StreamInfo("Aurora", "NIRS", 1, 4.0, "float32", "test-source")
    marker_info = StreamInfo("Aurora Triggers", "Markers", 1, 0.0, "string", "test-markers")
    markers = _ChunkInlet(
        [
            (np.array([[1], [2]], dtype=np.int32), np.array([1.0, 2.0])),
            ([["3"], ["start"]], np.array([3.0, 4.0])),
        ],
        marker_info,
    )
    source = LslSource(_ChunkInlet([]), info, markers)

    first, second = source.poll_markers(), source.poll_markers()
    source.close()

    assert source.marker_stream == "Aurora Triggers"
    np.testing.assert_array_equal(first[0], [1.0, 2.0])
    np.testing.assert_array_equal(first[1], [1, 2])
    np.testing.assert_array_equal(second[0], [3.0])  # non-numeric marker skipped
    np.testing.assert_array_equal(second[1], [3])
    assert markers.closed
