"""The live-path check's comparisons: nearest samples, completing samples, prediction matching by
sample index, marker rows and latency summaries."""

from __future__ import annotations

import numpy as np
import pytest

from fnirs_analyses.classify.predictions import Predictions
from fnirs_analyses.core.events import Marker
from tools.experiments.live_path_check import (
    compare,
    completing,
    marker_rows,
    nearest_samples,
    percentiles_ms,
    prediction_rows,
)

TIMES = np.arange(20) * 0.2


def predictions(ends: list[float], p_rest: list[float]) -> Predictions:
    probabilities = np.column_stack([p_rest, 1 - np.asarray(p_rest)])
    n = len(ends)
    return Predictions(np.asarray(ends), probabilities, np.zeros(n), np.zeros(n))


def test_nearest_samples_picks_the_closer_neighbour_and_clips_at_the_ends() -> None:
    at = np.array([-1.0, 0.09, 0.11, 0.5, 9.0])

    assert nearest_samples(TIMES, at).tolist() == [0, 0, 1, 2, 19]


def test_a_window_is_completed_by_the_first_sample_at_or_after_its_end() -> None:
    assert completing(TIMES, predictions([1.0, 1.05, 2.5], [0.5, 0.5, 0.5])).tolist() == [5, 6, 13]


def test_two_predictions_completed_by_one_sample_are_refused() -> None:
    with pytest.raises(ValueError, match="one sample"):
        completing(TIMES, predictions([1.01, 1.1], [0.5, 0.5]))


def test_identical_predictions_compare_exact() -> None:
    a = predictions([1.0, 2.0], [0.2, 0.7])

    result = compare(a, TIMES, a, TIMES)

    assert result["exact"] is True
    assert result["matched"] == 2 and result["same_class"] == 2
    assert result["max_probability_difference"] == 0.0


def test_predictions_are_matched_by_completing_sample_not_by_end() -> None:
    a = predictions([1.0, 2.0, 3.0], [0.2, 0.7, 0.4])
    # The first end moves within one sample period (same sample), the second to the next sample.
    b = predictions([0.9, 2.1, 3.0], [0.2, 0.3, 0.45])

    result = compare(a, TIMES, b, TIMES)

    assert result["exact"] is False
    assert result["matched"] == 2
    assert result["same_class"] == 2
    assert result["max_probability_difference"] == pytest.approx(0.05)
    assert result["max_end_difference_seconds"] == pytest.approx(0.1)


def test_prediction_rows_leave_a_session_empty_where_it_issued_none() -> None:
    rows = prediction_rows(
        {
            "live": (predictions([1.0], [0.2]), TIMES),
            "source, markers moved": (predictions([1.0, 2.0], [0.2, 0.6]), TIMES),
        }
    )

    assert [row["sample_index"] for row in rows] == [5, 10]
    assert rows[1]["live_class"] == ""
    assert rows[1]["source_markers_moved_class"] == 0
    assert rows[0]["live_p_rest"] == repr(0.2)


def test_marker_rows_give_each_markers_nearest_sample_in_both() -> None:
    source = (Marker(0.29, "1"), Marker(1.02, "3"))
    live = (Marker(0.2, "1"), Marker(1.0, "3"))

    rows = marker_rows(source, TIMES, live, TIMES)

    assert [(row["source_sample"], row["live_sample"]) for row in rows] == [(1, 1), (5, 5)]
    with pytest.raises(ValueError, match="markers"):
        marker_rows(source, TIMES, live[:1], TIMES)


def test_percentiles_are_in_milliseconds() -> None:
    result = percentiles_ms(np.array([0.001, 0.002, 0.003]))

    assert result["median"] == pytest.approx(2.0)
    assert result["max"] == pytest.approx(3.0)
