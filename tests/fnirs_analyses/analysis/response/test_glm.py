"""Tests for analysis/response/glm.py: known betas, the false positive rate under AR null noise,
contrasts and channels that can't be fitted."""

from __future__ import annotations

import numpy as np
import pytest
from scipy.signal import lfilter

from fnirs_analyses.analysis.response.design import design
from fnirs_analyses.analysis.response.glm import contrast, fit
from fnirs_analyses.analysis.response.hrf import two_gamma
from fnirs_analyses.analysis.response.settings import ResponseSettings
from fnirs_analyses.core.events import Block

SFREQ = 5.0
TIMES = np.arange(0, 600, 1 / SFREQ)
BLOCKS = {
    "3": [Block(start, start + 15.0, "3") for start in range(30, 560, 80)],
    "4": [Block(start, start + 15.0, "4") for start in range(70, 560, 80)],
}
DESIGN = design(TIMES, BLOCKS, two_gamma(SFREQ), ResponseSettings())
K = DESIGN.matrix.shape[1]


def first(*weights: float) -> list[float]:
    """Return contrast weights for the first columns, the rest off."""
    return [*weights, *[0.0] * (K - len(weights))]


def test_known_betas_are_recovered_under_ar_noise(rng: np.random.Generator) -> None:
    noise = lfilter([1.0], [1.0, -0.8], 0.2 * rng.standard_normal((len(TIMES), 3)), axis=0)
    expected = np.array([[1.0, 0.0, -0.5], [0.5, 0.0, 0.0]])
    values = DESIGN.matrix[:, :2] @ expected + noise + 3.0

    result = fit(DESIGN.matrix, values, SFREQ, serial_correlation=True)

    np.testing.assert_allclose(result.betas[:2], expected, atol=0.15)
    assert (result.ar_orders >= 1).all()
    assert result.dof[0] == len(TIMES) - result.ar_orders[0] - K


@pytest.mark.parametrize("coefficients", [[0.9], [1.2, -0.4]])
def test_ar_null_noise_passes_p_005_about_5_percent_of_the_time(
    coefficients: list[float], rng: np.random.Generator
) -> None:
    noise = lfilter(
        [1.0],
        [1.0, *(-c for c in coefficients)],
        rng.standard_normal((len(TIMES), 400)),
        axis=0,
    )

    result = fit(DESIGN.matrix, noise, SFREQ, serial_correlation=True)

    assert 0.02 <= np.mean(contrast(result, first(1.0)).p < 0.05) <= 0.09


def test_without_serial_correlation_ar_noise_gives_too_many_positives(
    rng: np.random.Generator,
) -> None:
    noise = lfilter([1.0], [1.0, -0.9], rng.standard_normal((len(TIMES), 200)), axis=0)

    result = fit(DESIGN.matrix, noise, SFREQ, serial_correlation=False)

    assert np.mean(contrast(result, first(1.0)).p < 0.05) > 0.15
    assert (result.ar_orders == 0).all()


def test_a_contrast_page_averages_signed_betas(rng: np.random.Generator) -> None:
    signal = DESIGN.matrix[:, :2] @ np.array([[2.0], [1.0]])
    values = signal + 0.01 * rng.standard_normal((len(TIMES), 1))
    result = fit(DESIGN.matrix, values, SFREQ, serial_correlation=False)

    difference = contrast(result, first(1.0, -1.0))
    both = contrast(result, first(1.0, 1.0))

    assert difference.effect[0] == pytest.approx(0.5, abs=0.01)
    assert both.effect[0] == pytest.approx(1.5, abs=0.01)
    assert difference.t[0] > 10 and difference.p[0] < 1e-6
    assert np.isnan(contrast(result, first()).t).all()


def test_early_in_a_run_a_nearly_collinear_design_still_fits(rng: np.random.Generator) -> None:
    times = TIMES[: int(45 * SFREQ)]  # the high-pass set spans 600 s: nearly collinear here
    early = design(times, BLOCKS, two_gamma(SFREQ), ResponseSettings())
    noise = lfilter([1.0], [1.0, -0.8], rng.standard_normal((len(times), 20)), axis=0)

    result = fit(early.matrix, noise, SFREQ, serial_correlation=True)

    variances = np.diagonal(result.covariances, axis1=1, axis2=2)
    assert np.isfinite(result.betas).all()
    assert (variances > 0).all()
    weights = np.eye(early.matrix.shape[1])[0]
    assert (np.abs(contrast(result, weights).t) < 10).all()


def test_nan_rows_are_skipped_and_too_few_rows_give_no_fit(rng: np.random.Generator) -> None:
    values = rng.standard_normal((len(TIMES), 2))
    values[:100, 0] = np.nan  # before the baseline ended
    values[5:, 1] = np.nan

    result = fit(DESIGN.matrix, values, SFREQ, serial_correlation=True)

    assert np.isfinite(result.betas[:, 0]).all()
    assert np.isnan(result.betas[:, 1]).all() and result.ar_orders[1] == -1
    assert not result.betas.flags.writeable
