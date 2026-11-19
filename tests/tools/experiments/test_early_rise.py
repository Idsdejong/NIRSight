"""The early-rise tool: trial-locked values, the pre-onset trend and the onset rules."""

from __future__ import annotations

import numpy as np

from tools.experiments.early_rise import (
    DEPARTURE_LIMIT_SECONDS,
    class_means,
    first_above,
    first_departure,
    residuals,
    responsive_pairs,
    sample_grid,
    slopes_at_onset,
    trial_values,
)


def test_trial_values_take_the_latest_value_up_to_each_moment() -> None:
    ends = np.array([1.0, 2.0, 3.0])
    values = np.array([0.1, 0.2, 0.3])
    found = trial_values(ends, values, np.array([2.0]), np.array([-1.5, -1.0, 0.0, 0.5, 1.0, 2.0]))
    # Before the first end and past the last there is nothing yet.
    assert np.allclose(found, [[np.nan, 0.1, 0.2, 0.2, 0.3, np.nan]], equal_nan=True)


def test_class_means_average_each_classs_trials() -> None:
    per_trial = np.array([[1.0, 2.0], [3.0, np.nan], [10.0, 20.0]])
    means = class_means(per_trial, np.array([0, 0, 1]), 2)
    assert np.allclose(means, [[2.0, 10.0], [2.0, 20.0]])


def test_sample_grid_holds_both_ends() -> None:
    grid = sample_grid((-1.0, 1.0), 0.5)
    assert np.allclose(grid, [-1.0, -0.5, 0.0, 0.5, 1.0])


def test_a_curve_on_its_pre_onset_trend_has_no_residual_and_no_departure() -> None:
    times = sample_grid((-5.0, 5.0), 0.25)
    curves = np.vstack([0.1 * times**2 + 0.3 * times + 1.0, -0.2 * times**2 + times])
    assert np.allclose(residuals(times, curves), 0.0, atol=1e-9)
    assert np.allclose(slopes_at_onset(times, curves), [0.3, 1.0])
    assert np.isnan(first_departure(times, residuals(times, curves)))


def test_a_step_after_onset_departs_where_it_starts() -> None:
    times = sample_grid((-5.0, 5.0), 0.25)
    rng = np.random.default_rng(0)
    trend = 0.5 * times
    step = np.where(times >= 1.0, 1.0, 0.0)
    curves = trend + step + rng.normal(0.0, 0.01, (8, len(times)))
    assert first_departure(times, residuals(times, curves)) == 1.0


def test_a_departure_starting_too_late_to_hold_within_the_limit_is_not_found() -> None:
    times = sample_grid((-5.0, 5.0), 0.25)
    rng = np.random.default_rng(1)
    late = np.where(times >= DEPARTURE_LIMIT_SECONDS - 0.5, 1.0, 0.0)
    curves = late + rng.normal(0.0, 0.01, (8, len(times)))
    assert np.isnan(first_departure(times, residuals(times, curves)))


def test_first_above_is_the_first_time_whose_paired_rise_is_above_zero() -> None:
    times = np.array([-1.0, 0.0, 1.0, 2.0])
    curves = np.array([[0.5, 0.5, 0.5, 0.7], [0.4, 0.5, 0.6, 0.8], [0.5, 0.5, 0.4, 0.75]])
    assert first_above(times, curves, 0.0) == 2.0
    assert np.isnan(first_above(times, curves, 2.0))


def test_responsive_pairs_rank_by_the_signed_rise_and_skip_missing_pairs() -> None:
    times = np.array([-2.0, -1.0, 0.0, 5.0, 8.0])
    tapping = np.array(
        [
            [0.0, 0.0, 0.0, np.nan],
            [0.0, 0.0, 0.0, np.nan],
            [0.0, 0.0, 0.0, np.nan],
            [1.0, -1.0, 2.0, np.nan],
            [1.0, -1.0, 2.0, np.nan],
        ]
    )
    pairs = ["a", "b", "c", "bad"]
    assert responsive_pairs(times, tapping, pairs, 1.0, 2) == ("c", "a")
    assert responsive_pairs(times, tapping, pairs, -1.0, 1) == ("b",)
    assert responsive_pairs(times, tapping, pairs, 1.0, 10) == ("c", "a", "b")
