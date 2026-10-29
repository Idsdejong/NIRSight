"""Tests for classify/predictions.py: Predictions, PredictionLog and the shared table columns."""

from __future__ import annotations

import numpy as np
import pytest

from fnirs_analyses.classify.predictions import (
    PredictionLog,
    Predictions,
    prediction_columns,
    prediction_rows,
)


def make(ends: list[float], probabilities: list[list[float]]) -> Predictions:
    n = len(ends)
    return Predictions(np.array(ends), np.array(probabilities), np.full(n, np.nan), np.zeros(n))


def test_predicted_takes_the_first_highest_probability() -> None:
    predictions = make([1.0, 2.0, 3.0], [[0.2, 0.8], [0.5, 0.5], [0.9, 0.1]])

    np.testing.assert_array_equal(predictions.predicted, [1, 0, 0])
    assert len(predictions) == 3
    assert predictions.n_classes == 2


def test_up_to_includes_the_given_time() -> None:
    predictions = make([1.0, 2.0, 3.0], [[1, 0], [0, 1], [1, 0]])

    np.testing.assert_array_equal(predictions.up_to(2.0).ends, [1.0, 2.0])
    assert len(predictions.up_to(0.5)) == 0


def test_empty() -> None:
    predictions = Predictions.empty(3)

    assert len(predictions) == 0
    assert predictions.probabilities.shape == (0, 3)
    assert predictions.predicted.shape == (0,)


def test_arrays_are_read_only_views_and_the_input_stays_writable() -> None:
    ends = np.array([1.0, 2.0])

    predictions = Predictions(ends, np.eye(2), np.zeros(2), np.zeros(2))

    assert not predictions.ends.flags.writeable
    assert not predictions.probabilities.flags.writeable
    assert ends.flags.writeable
    assert np.shares_memory(predictions.ends, ends)


@pytest.mark.parametrize(
    ("probabilities", "issued"),
    [(np.ones((3, 2)), np.zeros(2)), (np.ones(2), np.zeros(2)), (np.ones((2, 2)), np.zeros(3))],
)
def test_shapes_are_checked(probabilities: np.ndarray, issued: np.ndarray) -> None:
    with pytest.raises(ValueError, match="Predictions"):
        Predictions(np.array([1.0, 2.0]), probabilities, issued, np.zeros(2))


def test_log_appends_and_views_keep_their_values() -> None:
    log = PredictionLog(2)
    log.append(make([1.0, 2.0], [[1, 0], [0, 1]]))
    first = log.view()

    for start in range(3, 600, 2):
        log.append(make([float(start), start + 1.0], [[0.3, 0.7], [0.6, 0.4]]))

    np.testing.assert_array_equal(first.ends, [1.0, 2.0])
    np.testing.assert_array_equal(first.probabilities, [[1, 0], [0, 1]])
    assert len(log) == 600
    assert log.last_end == 600.0
    assert log.view().probabilities[-1].tolist() == [0.6, 0.4]
    assert not log.view().ends.flags.writeable


def test_log_keeps_issued_times_and_lags() -> None:
    log = PredictionLog(2)
    predictions = Predictions(np.array([5.0]), np.array([[0.5, 0.5]]), np.array([7.0]), [0.25])

    log.append(predictions)

    assert log.view().issued_times.tolist() == [7.0]
    assert log.view().lag_seconds.tolist() == [0.25]


def test_log_refuses_ends_that_go_back_and_other_class_counts() -> None:
    log = PredictionLog(2)
    assert log.last_end is None
    log.append(make([5.0], [[1, 0]]))

    with pytest.raises(ValueError, match="times must increase"):
        log.append(make([5.0], [[1, 0]]))
    with pytest.raises(ValueError, match="3 classes"):
        log.append(make([6.0], [[1, 0, 0]]))


def test_prediction_columns_and_rows() -> None:
    predictions = make([30.5, 31.5], [[0.25, 0.75], [0.5, 0.5]])

    assert prediction_columns(("rest", "task")) == (
        "end_seconds",
        "predicted",
        "P(rest)",
        "P(task)",
    )
    assert prediction_rows(predictions, ("rest", "task")) == [
        (30.5, "task", 0.25, 0.75),
        (31.5, "rest", 0.5, 0.5),
    ]
