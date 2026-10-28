"""Tests for classify/live.py: predictions on the grid, chunk invariance, imputed pairs, lag and
rebuilds."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from fnirs_analyses.classify.bundle import Bundle
from fnirs_analyses.classify.features import extract
from fnirs_analyses.classify.live import LiveModel
from fnirs_analyses.classify.windows import grid_ends, window_bounds
from fnirs_analyses.core.baseline import BaselineWindow
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.processing.base import PipelineContext
from fnirs_analyses.processing.pipeline import Pipeline
from tests.fnirs_analyses import helpers


@pytest.fixture(scope="module")
def recording() -> Recording:
    return helpers.classify_recording(np.random.default_rng(2))


@pytest.fixture(scope="module")
def bundle(recording: Recording) -> Bundle:
    return helpers.synthetic_bundle(recording)


@pytest.fixture
def context(recording: Recording) -> PipelineContext:
    return PipelineContext(
        recording.channels, recording.sfreq, recording.montage, BaselineWindow(0.0, 20.0)
    )


def oracle(
    bundle: Bundle, context: PipelineContext, recording: Recording, imputed: set[str] = frozenset()
) -> tuple[np.ndarray, np.ndarray]:
    """Return the ends and probabilities computed in one go, without the live model."""
    feature_input = bundle.info.feature_input
    pipeline = Pipeline.build(bundle.info.preset, context)
    rows = pipeline.push(recording.times, recording.intensities)[feature_input.tap]
    names = [channel.name for channel in pipeline.tap(feature_input.tap).channels]
    values = rows[:, [names.index(name) for name in feature_input.channels]]
    ends = grid_ends(30.0, 1.0, 0, float(recording.times[-1]))
    starts, stops = window_bounds(recording.times, ends, 10.0)
    features = extract(recording.times, values, starts, stops, feature_input.features)
    features[:, feature_input.pair_mask(imputed)] = np.nan
    return ends, bundle.predict_proba(features)


def test_predictions_are_chunk_invariant(
    bundle: Bundle, context: PipelineContext, recording: Recording
) -> None:
    def make():
        model = LiveModel(bundle, context)

        def step(times: np.ndarray, values: np.ndarray) -> np.ndarray:
            predictions = model.push(times, values)
            return np.column_stack([predictions.ends, predictions.probabilities])

        return step

    rows = helpers.assert_chunk_invariant(make, recording.times, recording.intensities)

    assert len(rows) == 90


def test_predictions_equal_the_oracle_and_go_to_the_log(
    bundle: Bundle, context: PipelineContext, recording: Recording
) -> None:
    model = LiveModel(bundle, context)

    predictions = model.push(recording.times, recording.intensities)

    ends, probabilities = oracle(bundle, context, recording)
    np.testing.assert_array_equal(predictions.ends, ends)
    np.testing.assert_array_equal(predictions.probabilities, probabilities)
    np.testing.assert_array_equal(model.log.view().probabilities, probabilities)
    assert np.all(np.isnan(predictions.lag_seconds))
    assert np.all(np.isnan(predictions.issued_times))


def test_the_first_prediction_is_at_baseline_end_plus_window(
    bundle: Bundle, context: PipelineContext, recording: Recording
) -> None:
    model = LiveModel(bundle, context)
    before = int(np.searchsorted(recording.times, 30.0))

    assert len(model.push(recording.times[:before], recording.intensities[:before])) == 0
    first = model.push(recording.times[before:][:1], recording.intensities[before:][:1])

    np.testing.assert_array_equal(first.ends, [30.0])
    assert model.first_end_seconds == 30.0
    assert model.window == BaselineWindow(0.0, 20.0)
    assert model.bundle is bundle


def test_imputed_pairs_have_nan_features(
    bundle: Bundle, context: PipelineContext, recording: Recording
) -> None:
    model = LiveModel(bundle, context)
    model.set_imputed_pairs({"S2_D2"})

    predictions = model.push(recording.times, recording.intensities)

    _, masked = oracle(bundle, context, recording, {"S2_D2"})
    _, unmasked = oracle(bundle, context, recording)
    np.testing.assert_array_equal(predictions.probabilities, masked)
    assert not np.array_equal(masked, unmasked)


def test_lag_is_now_minus_the_arrival_of_the_completing_sample(
    bundle: Bundle, context: PipelineContext, recording: Recording
) -> None:
    model = LiveModel(bundle, context)
    arrivals = recording.times + 0.5
    lags, ends = [], []
    for start in range(0, len(recording.times), 10):
        stop = start + 10
        now = float(recording.times[min(stop, len(recording.times)) - 1]) + 0.75
        predictions = model.push(
            recording.times[start:stop],
            recording.intensities[start:stop],
            arrival_times=arrivals[start:stop],
            now=now,
        )
        completing = np.searchsorted(recording.times, predictions.ends)
        np.testing.assert_array_equal(predictions.lag_seconds, now - arrivals[completing])
        np.testing.assert_array_equal(predictions.issued_times, np.full(len(predictions), now))
        lags.extend(predictions.lag_seconds)
        ends.extend(predictions.ends)

    assert len(ends) == 90
    assert min(lags) >= 0.25


def test_a_rebuild_with_the_log_issues_only_later_ends(
    bundle: Bundle, context: PipelineContext, recording: Recording
) -> None:
    first = LiveModel(bundle, context)
    half = int(np.searchsorted(recording.times, 70.0))
    first.push(recording.times[:half], recording.intensities[:half])
    issued = first.log.view()
    issued_probabilities = issued.probabilities.copy()
    later_context = replace(context, baseline=BaselineWindow(0.0, 25.0))

    second = LiveModel(bundle, later_context, log=first.log)
    added = second.push(recording.times, recording.intensities)

    assert issued.ends[-1] == 69.0
    assert added.ends[0] == 70.0  # the (0, 25) grid is 35, 36, …; only ends after 69 are new
    assert second.log is first.log
    assert len(second.log) == len(issued) + len(added)
    np.testing.assert_array_equal(
        second.log.view().probabilities[: len(issued)], issued_probabilities
    )
    np.testing.assert_array_equal(issued.probabilities, issued_probabilities)


def test_a_context_without_a_window_is_refused(bundle: Bundle, context: PipelineContext) -> None:
    with pytest.raises(ValueError, match="needs a baseline window"):
        LiveModel(bundle, replace(context, baseline=None))
