"""Tests for core/epochs.py: trials around onsets, the baseline correction, the live trial,
pooling and the average with its band."""

from __future__ import annotations

import numpy as np
import pytest

from fnirs_analyses.core.epochs import (
    EpochWindow,
    Exclusion,
    Spread,
    average,
    epochs,
    pooled,
)

SFREQ = 10.0
WINDOW = EpochWindow(pre_seconds=2.0, full_seconds=6.0)


def response(times: np.ndarray, onsets: list[float], amplitude: float) -> np.ndarray:
    """Return a box of ``amplitude`` lasting 3 s from each onset, on an offset of 5."""
    signal = np.full(len(times), 5.0)
    for onset in onsets:
        signal[(times >= onset) & (times < onset + 3.0)] += amplitude
    return signal


def test_a_known_response_is_recovered_after_the_baseline_correction() -> None:
    times = np.arange(0, 60, 1 / SFREQ)
    onsets = [10.0, 25.0, 40.0]
    values = np.column_stack([response(times, onsets, 2.0), response(times, onsets, -1.0)])

    result = epochs(times, values, onsets, WINDOW, SFREQ)
    mean = average(result, Spread.SD)

    assert result.n_trials == 3
    assert result.trials.shape == (3, 60, 2)
    np.testing.assert_allclose(result.offsets[[0, 20]], [-2.0, 0.0])
    np.testing.assert_allclose(mean.mean[:20], 0.0)
    np.testing.assert_allclose(mean.mean[20:50], [[2.0, -1.0]] * 30)
    np.testing.assert_allclose(mean.spread, 0.0, atol=1e-12)
    assert not result.trials.flags.writeable


def test_an_onset_off_the_sample_grid_starts_at_the_nearest_sample() -> None:
    times = np.arange(0, 30, 1 / SFREQ)
    values = times[:, None].copy()

    result = epochs(times, values, [10.04, 15.06], EpochWindow(0.0, 3.0), SFREQ)

    # Without a pre-onset window nothing is subtracted, so a trial starts at its first time.
    np.testing.assert_allclose(result.trials[:, 0, 0], [10.0, 15.1])
    assert result.onsets == (10.04, 15.06)


def test_trials_with_nan_or_before_the_first_sample_are_excluded_with_a_reason() -> None:
    times = np.arange(5, 60, 1 / SFREQ)
    values = np.ones((len(times), 1))
    values[times < 20] = np.nan

    result = epochs(times, values, [4.0, 15.0, 30.0], WINDOW, SFREQ)

    assert result.onsets == (30.0,)
    assert result.excluded == ((4.0, Exclusion.BEFORE_DATA), (15.0, Exclusion.MISSING_VALUES))


def test_a_window_starting_within_half_a_sample_of_the_first_counts() -> None:
    times = np.arange(0, 20, 1 / SFREQ)

    result = epochs(times, np.ones((len(times), 1)), [1.96], WINDOW, SFREQ)

    assert result.n_trials == 1


def test_the_newest_unfinished_trial_is_live_up_to_the_newest_sample() -> None:
    times = np.arange(0, 33, 1 / SFREQ)
    values = response(times, [10.0, 30.0], 2.0)[:, None]

    result = epochs(times, values, [30.0, 10.0], WINDOW, SFREQ)

    assert result.onsets == (10.0,)
    assert result.pending == 1
    assert result.live_onset == 30.0
    live = result.live[:, 0]
    assert np.isfinite(live[:50]).all() and np.isnan(live[50:]).all()
    np.testing.assert_allclose(live[20:50], 2.0)


def test_a_live_trial_waits_for_its_pre_onset_samples() -> None:
    times = np.arange(0, 11, 1 / SFREQ)

    result = epochs(times, np.ones((len(times), 1)), [12.5], WINDOW, SFREQ)

    assert result.pending == 1
    assert result.live is None and result.live_onset is None


def test_a_late_marker_adds_its_trial_when_the_onsets_are_cut_again() -> None:
    times = np.arange(0, 60, 1 / SFREQ)
    values = response(times, [10.0, 30.0], 1.0)[:, None]

    before = epochs(times, values, [10.0], WINDOW, SFREQ)
    after = epochs(times, values, [10.0, 30.0], WINDOW, SFREQ)

    assert (before.n_trials, after.n_trials) == (1, 2)


def test_pooling_averages_each_group_and_an_empty_group_is_nan() -> None:
    times = np.arange(0, 30, 1 / SFREQ)
    values = np.column_stack(
        [response(times, [10.0], 1.0), response(times, [10.0], 3.0), np.zeros(len(times))]
    )

    result = pooled(epochs(times, values, [10.0, 26.5], WINDOW, SFREQ), [(0, 1), ()])

    assert result.trials.shape == (1, 60, 2)
    np.testing.assert_allclose(result.trials[0, 20:50, 0], 2.0)
    assert np.isnan(result.trials[..., 1]).all()
    assert result.live is not None and result.live.shape == (60, 2)


@pytest.mark.parametrize(("spread", "expected"), [(Spread.SD, np.sqrt(2)), (Spread.SE, 1.0)])
def test_the_band_is_the_sd_or_the_se_over_trials(spread: Spread, expected: float) -> None:
    times = np.arange(0, 60, 1 / SFREQ)
    values = response(times, [10.0], 1.0) + response(times, [30.0], 3.0) - 5.0

    result = average(epochs(times, values[:, None], [10.0, 30.0], WINDOW, SFREQ), spread)

    np.testing.assert_allclose(result.mean[30, 0], 2.0)
    np.testing.assert_allclose(result.spread[30, 0], expected)
    np.testing.assert_allclose(result.upper[30, 0] - result.lower[30, 0], 2 * result.spread[30, 0])


def test_one_trial_has_no_spread_and_none_has_no_mean() -> None:
    times = np.arange(0, 30, 1 / SFREQ)
    one = epochs(times, np.ones((len(times), 1)), [10.0], WINDOW, SFREQ)
    none = epochs(times, np.ones((len(times), 1)), [], WINDOW, SFREQ)

    assert np.isnan(average(one, Spread.SD).spread).all()
    assert (average(one, Spread.NONE).spread == 0).all()
    assert average(none, Spread.SD).n_trials == 0
    assert np.isnan(average(none, Spread.SD).mean).all()


def test_epochs_leave_their_inputs_unchanged() -> None:
    times = np.arange(0, 30, 1 / SFREQ)
    values = np.ones((len(times), 2))
    values.flags.writeable = False

    epochs(times, values, [10.0], WINDOW, SFREQ)


@pytest.mark.parametrize(("pre", "full"), [(-1.0, 5.0), (5.0, 5.0), (0.0, float("nan"))])
def test_a_window_needs_pre_at_least_zero_and_full_longer(pre: float, full: float) -> None:
    with pytest.raises(ValueError, match="window"):
        EpochWindow(pre, full)
