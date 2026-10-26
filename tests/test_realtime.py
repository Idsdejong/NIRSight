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
from fnirs_analyses.realtime.processing import RAW, RAW_UNIT, OpticalDensity, SignalPipeline
from fnirs_analyses.realtime.source import LslSource
from fnirs_analyses.realtime.stats import StreamHealth, channel_stats, observed_rate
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


def test_optical_density_is_nan_during_baseline_then_relative_to_it() -> None:
    times = np.arange(0.0, 4.0, 0.5)
    values = np.column_stack((np.full_like(times, 2.0), np.full_like(times, 3.0)))
    values[times >= 2.0, 1] = 3.0 * math.exp(-1.0)

    density = OpticalDensity(baseline_seconds=2.0).process(times, values)

    assert np.isnan(density[times < 2.0]).all()
    np.testing.assert_allclose(density[times >= 2.0, 0], 0.0)
    np.testing.assert_allclose(density[times >= 2.0, 1], 1.0)


def test_optical_density_does_not_depend_on_chunking() -> None:
    times = np.arange(0.0, 30.0, 0.25)
    values = _intensity(times)
    whole = OpticalDensity(baseline_seconds=10.0).process(times, values)

    chunked = OpticalDensity(baseline_seconds=10.0)
    pieces = [
        chunked.process(times[start:stop], values[start:stop])
        for start, stop in [(0, 7), (7, 7), (7, 41), (41, 90), (90, len(times))]
    ]

    np.testing.assert_allclose(np.concatenate(pieces), whole)


def test_signal_pipeline_keeps_raw_and_derived_windows() -> None:
    channels = describe_channels(["S1_D1 760", "S1_D1 850"])
    pipeline = SignalPipeline(channels, capacity=100)
    times = np.arange(0.0, 40.0, 0.5)

    pipeline.push(times, _intensity(times))

    raw_times, raw_values = pipeline.signals[RAW].window.last(seconds=100)
    od_times, od_values = pipeline.signals["Optical density"].window.last(seconds=100)
    assert pipeline.signals["Optical density"].channels == channels
    assert pipeline.signals[RAW].unit == RAW_UNIT
    assert pipeline.signals["Optical density"].unit == "absorption vs first 20 s"
    np.testing.assert_array_equal(raw_values, _intensity(times))
    assert np.isnan(od_values[od_times < 20.0]).all()
    assert np.isfinite(od_values[od_times >= 20.0]).all()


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
# source
# ---------------------------------------------------------------------------


class _ChunkInlet:
    """Stands in for an LSL inlet: returns queued chunks, then nothing."""

    def __init__(self, chunks: list[tuple[np.ndarray, np.ndarray]]) -> None:
        self.chunks = chunks
        self.closed = False

    def pull_chunk(self, timeout: float, max_samples: int) -> tuple[np.ndarray, np.ndarray]:
        assert timeout == 0.0
        if self.chunks:
            return self.chunks.pop(0)
        return np.empty((0, 3), dtype=np.float32), np.empty(0)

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
