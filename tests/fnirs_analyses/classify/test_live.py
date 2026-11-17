"""Tests for classify/live.py: predictions on the grid, chunk invariance, imputed pairs, lag and
rebuilds, gating by trial markers."""

from __future__ import annotations

import numpy as np
import pytest

from fnirs_analyses.classify.features import extract
from fnirs_analyses.classify.live import LiveModel
from fnirs_analyses.classify.model import Model
from fnirs_analyses.classify.windows import grid_ends, window_bounds
from fnirs_analyses.core.baseline import BaselineWindow
from fnirs_analyses.core.events import Marker
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.processing.base import PipelineContext, TapInfo
from fnirs_analyses.processing.pipeline import Pipeline
from tests.fnirs_analyses import helpers


@pytest.fixture(scope="module")
def recording() -> Recording:
    return helpers.classify_recording(np.random.default_rng(2))


@pytest.fixture(scope="module")
def fitted(recording: Recording) -> Model:
    return helpers.synthetic_model(recording)


def tap_of(
    fitted: Model, recording: Recording, baseline_end: float = 20.0
) -> tuple[TapInfo, np.ndarray]:
    """Return the model's tap and its rows over the whole recording, as a session computes it."""
    context = PipelineContext.of(recording, BaselineWindow(0.0, baseline_end))
    pipeline = Pipeline.build(fitted.info.preset, context)
    tap = fitted.info.feature_input.tap
    return pipeline.tap(tap), pipeline.push(recording.times, recording.intensities)[tap]


@pytest.fixture(scope="module")
def tap(fitted: Model, recording: Recording) -> tuple[TapInfo, np.ndarray]:
    return tap_of(fitted, recording)


def live(fitted: Model, tap: tuple[TapInfo, np.ndarray]) -> LiveModel:
    return LiveModel(fitted, tap[0].channels, 20.0)


def oracle(
    fitted: Model,
    tap: tuple[TapInfo, np.ndarray],
    recording: Recording,
    imputed: set[str] = frozenset(),
) -> tuple[np.ndarray, np.ndarray]:
    """Return the ends and probabilities computed in one go, without the live model."""
    feature_input = fitted.info.feature_input
    names = [channel.name for channel in tap[0].channels]
    values = tap[1][:, [names.index(name) for name in feature_input.channels]]
    ends = grid_ends(30.5, 1.0, 0, float(recording.times[-1]))
    starts, stops = window_bounds(recording.times, ends, 10.0)
    features = extract(recording.times, values, starts, stops, feature_input.features)
    features[:, feature_input.pair_mask(imputed)] = np.nan
    return ends, fitted.predict_proba(features)


def test_predictions_are_chunk_invariant(
    fitted: Model, tap: tuple[TapInfo, np.ndarray], recording: Recording
) -> None:
    def make():
        model = live(fitted, tap)

        def step(times: np.ndarray, rows: np.ndarray) -> np.ndarray:
            predictions = model.push(times, rows)
            return np.column_stack([predictions.ends, predictions.probabilities])

        return step

    rows = helpers.assert_chunk_invariant(make, recording.times, tap[1])

    assert len(rows) == 90


def test_predictions_equal_the_oracle_and_go_to_the_log(
    fitted: Model, tap: tuple[TapInfo, np.ndarray], recording: Recording
) -> None:
    model = live(fitted, tap)

    predictions = model.push(recording.times, tap[1])

    ends, probabilities = oracle(fitted, tap, recording)
    np.testing.assert_array_equal(predictions.ends, ends)
    np.testing.assert_array_equal(predictions.probabilities, probabilities)
    np.testing.assert_array_equal(model.log.view().probabilities, probabilities)
    assert np.all(np.isnan(predictions.lag_seconds))
    assert np.all(np.isnan(predictions.issued_times))


def test_the_first_prediction_is_at_the_first_grid_end(
    fitted: Model, tap: tuple[TapInfo, np.ndarray], recording: Recording
) -> None:
    model = live(fitted, tap)
    before = int(np.searchsorted(recording.times, 30.5))

    assert len(model.push(recording.times[:before], tap[1][:before])) == 0
    first = model.push(recording.times[before:][:1], tap[1][before:][:1])

    np.testing.assert_array_equal(first.ends, [30.5])
    assert model.first_end_seconds == 30.5
    assert model.model is fitted


def test_imputed_pairs_have_nan_features(
    fitted: Model, tap: tuple[TapInfo, np.ndarray], recording: Recording
) -> None:
    model = live(fitted, tap)
    model.set_imputed_pairs({"S2_D2"})

    predictions = model.push(recording.times, tap[1])

    _, masked = oracle(fitted, tap, recording, {"S2_D2"})
    _, unmasked = oracle(fitted, tap, recording)
    np.testing.assert_array_equal(predictions.probabilities, masked)
    assert not np.array_equal(masked, unmasked)


def test_lag_is_now_minus_the_arrival_of_the_completing_sample(
    fitted: Model, tap: tuple[TapInfo, np.ndarray], recording: Recording
) -> None:
    model = live(fitted, tap)
    arrivals = recording.times + 0.5
    lags, ends = [], []
    for start in range(0, len(recording.times), 10):
        stop = start + 10
        now = float(recording.times[min(stop, len(recording.times)) - 1]) + 0.75
        predictions = model.push(
            recording.times[start:stop],
            tap[1][start:stop],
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
    fitted: Model, tap: tuple[TapInfo, np.ndarray], recording: Recording
) -> None:
    first = live(fitted, tap)
    half = int(np.searchsorted(recording.times, 70.0))
    first.push(recording.times[:half], tap[1][:half])
    issued = first.log.view()
    issued_probabilities = issued.probabilities.copy()
    later_tap, later_rows = tap_of(fitted, recording, baseline_end=25.0)

    second = LiveModel(fitted, later_tap.channels, 25.0, log=first.log)
    added = second.push(recording.times, later_rows)

    assert issued.ends[-1] == 69.5
    assert added.ends[0] == 70.5  # the (0, 25) grid is 35.5, 36.5, …; only ends after 69.5 are new
    assert second.log is first.log
    assert len(second.log) == len(issued) + len(added)
    np.testing.assert_array_equal(
        second.log.view().probabilities[: len(issued)], issued_probabilities
    )
    np.testing.assert_array_equal(issued.probabilities, issued_probabilities)


def test_from_seconds_holds_out_the_ends_before_it(
    fitted: Model, tap: tuple[TapInfo, np.ndarray], recording: Recording
) -> None:
    model = LiveModel(fitted, tap[0].channels, 20.0, from_seconds=60.5)

    predictions = model.push(recording.times, tap[1])

    ends, probabilities = oracle(fitted, tap, recording)
    assert predictions.ends[0] == 60.5
    np.testing.assert_array_equal(predictions.probabilities, probabilities[ends >= 60.5])
    assert model.first_end_seconds == 30.5


@pytest.mark.parametrize(("from_seconds", "first"), [(50.0, 70.5), (80.0, 80.5)])
def test_a_rebuild_takes_the_later_of_the_held_out_start_and_the_log(
    from_seconds: float,
    first: float,
    fitted: Model,
    tap: tuple[TapInfo, np.ndarray],
    recording: Recording,
) -> None:
    before = LiveModel(fitted, tap[0].channels, 20.0, from_seconds=from_seconds)
    half = int(np.searchsorted(recording.times, 70.0))
    before.push(recording.times[:half], tap[1][:half])
    later_tap, later_rows = tap_of(fitted, recording, baseline_end=25.0)

    after = LiveModel(fitted, later_tap.channels, 25.0, log=before.log, from_seconds=from_seconds)
    added = after.push(recording.times, later_rows)

    assert added.ends[0] == first
    assert np.all(np.diff(after.log.view().ends) > 0)


def test_with_markers_only_the_ends_in_a_trial_are_predicted(
    fitted: Model, tap: tuple[TapInfo, np.ndarray], recording: Recording
) -> None:
    # A task trial 40–50 s and a rest trial 70–80 s; "pause" is in no class.
    markers = (
        Marker(40.0, "task"),
        Marker(50.0, "pause"),
        Marker(70.0, "rest"),
        Marker(80.0, "pause"),
    )
    model = live(fitted, tap)

    predictions = model.push(recording.times, tap[1], markers=markers)

    ends, probabilities = oracle(fitted, tap, recording)
    kept = ((ends >= 40) & (ends < 50)) | ((ends >= 70) & (ends < 80))
    np.testing.assert_array_equal(predictions.ends, ends[kept])
    np.testing.assert_array_equal(predictions.probabilities, probabilities[kept])
    np.testing.assert_array_equal(model.log.view().ends, ends[kept])


def test_without_a_trial_marker_nothing_is_predicted(
    fitted: Model, tap: tuple[TapInfo, np.ndarray], recording: Recording
) -> None:
    model = live(fitted, tap)

    predictions = model.push(recording.times, tap[1], markers=(Marker(0.0, "pause"),))

    assert len(predictions) == 0
    assert len(model.log) == 0
