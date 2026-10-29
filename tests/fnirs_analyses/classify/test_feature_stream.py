"""Tests for classify/feature_stream.py: the grid, chunk invariance and equality with batch."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from fnirs_analyses.classify.feature_stream import FeatureStream
from fnirs_analyses.classify.features import FeatureInput, extract
from fnirs_analyses.classify.windows import WindowSpec, grid_ends, window_bounds
from fnirs_analyses.core.baseline import BaselineWindow
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.processing.base import PipelineContext, StageUnavailable
from fnirs_analyses.processing.pipeline import Pipeline
from fnirs_analyses.processing.presets import REFERENCE, Preset
from tests.fnirs_analyses import helpers

WINDOW = WindowSpec(10.0, 1.0, 5.0)


@pytest.fixture
def recording() -> Recording:
    return helpers.as_recording(helpers.synthetic_recording())


@pytest.fixture
def context(recording: Recording) -> PipelineContext:
    return PipelineContext(
        recording.channels, recording.sfreq, recording.montage, BaselineWindow(0.0, 20.0)
    )


@pytest.fixture
def feature_input(context: PipelineContext) -> FeatureInput:
    info = Pipeline.build(REFERENCE, context).tap("filtered")
    return FeatureInput.from_tap("filtered", info, ("hbo", "hbr"), ("mean", "slope", "peak"))


def stream_step(context: PipelineContext, feature_input: FeatureInput):
    stream = FeatureStream(REFERENCE, feature_input, WINDOW, context)

    def step(times: np.ndarray, values: np.ndarray) -> np.ndarray:
        ends, features = stream.push(times, values)
        return np.column_stack([ends, features])

    return step


def test_features_are_chunk_invariant(
    recording: Recording, context: PipelineContext, feature_input: FeatureInput
) -> None:
    rows = helpers.assert_chunk_invariant(
        lambda: stream_step(context, feature_input), recording.times, recording.intensities
    )

    assert rows[0, 0] == 30.5
    assert np.all(np.isfinite(rows))


def test_the_first_window_completes_with_the_sample_at_its_end(
    recording: Recording, context: PipelineContext, feature_input: FeatureInput
) -> None:
    stream = FeatureStream(REFERENCE, feature_input, WINDOW, context)
    before = int(np.searchsorted(recording.times, 30.5))

    ends, features = stream.push(recording.times[:before], recording.intensities[:before])
    assert recording.times[before - 1] == 30.25
    assert ends.size == 0
    assert features.shape == (0, len(feature_input.names()))

    ends, _ = stream.push(recording.times[before : before + 1], recording.intensities[before:][:1])
    np.testing.assert_array_equal(ends, [30.5])
    assert stream.first_end_seconds == 30.5
    assert stream.baseline == BaselineWindow(0.0, 20.0)
    assert stream.names == feature_input.names()


def test_features_equal_the_one_chunk_oracle(
    recording: Recording, context: PipelineContext, feature_input: FeatureInput
) -> None:
    pipeline = Pipeline.build(REFERENCE, context)
    filtered = pipeline.push(recording.times, recording.intensities)["filtered"]
    names = [channel.name for channel in pipeline.tap("filtered").channels]
    columns = [names.index(name) for name in feature_input.channels]
    ends = grid_ends(30.5, 1.0, 0, float(recording.times[-1]))
    starts, stops = window_bounds(recording.times, ends, 10.0)
    expected = extract(recording.times, filtered[:, columns], starts, stops, feature_input.features)

    got_ends, features = FeatureStream(REFERENCE, feature_input, WINDOW, context).push(
        recording.times, recording.intensities
    )

    np.testing.assert_array_equal(got_ends, ends)
    np.testing.assert_array_equal(features, expected)


def test_after_seconds_skips_issued_ends(
    recording: Recording, context: PipelineContext, feature_input: FeatureInput
) -> None:
    stream = FeatureStream(REFERENCE, feature_input, WINDOW, context, after_seconds=40.0)
    whole = FeatureStream(REFERENCE, feature_input, WINDOW, context)

    ends, features = stream.push(recording.times, recording.intensities)
    all_ends, all_features = whole.push(recording.times, recording.intensities)

    assert ends[0] == 40.5
    np.testing.assert_array_equal(features, all_features[all_ends > 40.0])


def test_errors(
    recording: Recording,
    context: PipelineContext,
    feature_input: FeatureInput,
    placeholder_preset: Preset,
) -> None:
    with pytest.raises(ValueError, match="needs a baseline window"):
        FeatureStream(REFERENCE, feature_input, WINDOW, replace(context, baseline=None))
    with pytest.raises(StageUnavailable):
        FeatureStream(REFERENCE, feature_input, WINDOW, replace(context, montage=None))
    missing = FeatureInput("filtered", ("S9_D9 hbo",), ("mean",))
    with pytest.raises(ValueError, match="filtered tap lacks channels: S9_D9 hbo"):
        FeatureStream(REFERENCE, missing, WINDOW, context)
    with pytest.raises(NotImplementedError):
        FeatureStream(placeholder_preset, feature_input, WINDOW, context)
