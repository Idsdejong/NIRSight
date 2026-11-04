"""Tests for classify/feature_stream.py: the grid, chunk invariance and equality with batch."""

from __future__ import annotations

import numpy as np
import pytest

from fnirs_analyses.classify.feature_stream import WindowCutter
from fnirs_analyses.classify.features import FEATURES, FeatureInput, extract
from fnirs_analyses.classify.windows import WindowSpec, grid_ends, window_bounds
from fnirs_analyses.core.baseline import BaselineWindow
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.processing.base import PipelineContext, TapInfo
from fnirs_analyses.processing.pipeline import Pipeline
from fnirs_analyses.processing.presets import REFERENCE
from tests.fnirs_analyses import helpers

WINDOW = WindowSpec(10.0, 1.0, 5.0)
BASELINE_END = 20.0


@pytest.fixture(scope="module")
def recording() -> Recording:
    return helpers.as_recording(helpers.synthetic_recording())


@pytest.fixture(scope="module")
def tap(recording: Recording) -> tuple[TapInfo, np.ndarray]:
    """Return the filtered tap's channels and its rows over the whole recording."""
    context = PipelineContext.of(recording, BaselineWindow(0.0, BASELINE_END))
    pipeline = Pipeline.build(REFERENCE, context)
    return pipeline.tap("filtered"), pipeline.push(recording.times, recording.intensities)[
        "filtered"
    ]


@pytest.fixture(scope="module")
def feature_input(tap: tuple[TapInfo, np.ndarray]) -> FeatureInput:
    return FeatureInput.from_tap("filtered", tap[0], ("hbo", "hbr"), tuple(FEATURES))


def cutter(
    tap: tuple[TapInfo, np.ndarray], feature_input: FeatureInput, **options: float
) -> WindowCutter:
    return WindowCutter(feature_input, WINDOW, tap[0].channels, BASELINE_END, **options)


def test_features_are_chunk_invariant(
    recording: Recording, tap: tuple[TapInfo, np.ndarray], feature_input: FeatureInput
) -> None:
    def make():
        found = cutter(tap, feature_input)

        def step(times: np.ndarray, rows: np.ndarray) -> np.ndarray:
            ends, features = found.push(times, rows)
            return np.column_stack([ends, features])

        return step

    rows = helpers.assert_chunk_invariant(make, recording.times, tap[1])

    assert rows[0, 0] == 30.5
    assert np.all(np.isfinite(rows))


def test_the_first_window_completes_with_the_sample_at_its_end(
    recording: Recording, tap: tuple[TapInfo, np.ndarray], feature_input: FeatureInput
) -> None:
    found = cutter(tap, feature_input)
    before = int(np.searchsorted(recording.times, 30.5))

    ends, features = found.push(recording.times[:before], tap[1][:before])
    assert recording.times[before - 1] == 30.25
    assert ends.size == 0
    assert features.shape == (0, len(feature_input.names()))

    ends, _ = found.push(recording.times[before : before + 1], tap[1][before:][:1])
    np.testing.assert_array_equal(ends, [30.5])
    assert found.first_end_seconds == 30.5
    assert found.names == feature_input.names()


def test_features_equal_the_one_chunk_oracle(
    recording: Recording, tap: tuple[TapInfo, np.ndarray], feature_input: FeatureInput
) -> None:
    names = [channel.name for channel in tap[0].channels]
    columns = [names.index(name) for name in feature_input.channels]
    ends = grid_ends(30.5, 1.0, 0, float(recording.times[-1]))
    starts, stops = window_bounds(recording.times, ends, 10.0)
    expected = extract(recording.times, tap[1][:, columns], starts, stops, feature_input.features)

    got_ends, features = cutter(tap, feature_input).push(recording.times, tap[1])

    np.testing.assert_array_equal(got_ends, ends)
    np.testing.assert_array_equal(features, expected)


@pytest.mark.parametrize(("from_seconds", "first"), [(40.0, 40.5), (40.5, 40.5), (40.51, 41.5)])
def test_from_seconds_skips_the_ends_before_it(
    from_seconds: float,
    first: float,
    recording: Recording,
    tap: tuple[TapInfo, np.ndarray],
    feature_input: FeatureInput,
) -> None:
    found = cutter(tap, feature_input, from_seconds=from_seconds)
    ends, features = found.push(recording.times, tap[1])
    all_ends, all_features = cutter(tap, feature_input).push(recording.times, tap[1])

    assert ends[0] == first
    np.testing.assert_array_equal(features, all_features[all_ends >= from_seconds])
    assert found.first_end_seconds == 30.5


def test_a_tap_without_an_input_channel_is_refused(tap: tuple[TapInfo, np.ndarray]) -> None:
    missing = FeatureInput("filtered", ("S9_D9 hbo",), ("mean",))

    with pytest.raises(ValueError, match="filtered tap lacks channels: S9_D9 hbo"):
        WindowCutter(missing, WINDOW, tap[0].channels, BASELINE_END)
