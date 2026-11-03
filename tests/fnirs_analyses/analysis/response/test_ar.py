"""Tests for analysis/response/ar.py: Burg's estimates, the BIC order and prewhitening."""

from __future__ import annotations

import numpy as np
import pytest
from scipy.signal import lfilter

from fnirs_analyses.analysis.response.ar import (
    ArModel,
    bic_model,
    bic_models,
    burg,
    lagged,
    max_order,
    whiten,
    whitened,
)


def ar_noise(coefficients: list[float], n: int, rng: np.random.Generator) -> np.ndarray:
    return lfilter([1.0], [1.0, *(-c for c in coefficients)], rng.standard_normal(n))


@pytest.mark.parametrize("coefficients", [[0.7], [0.5, 0.3], [1.2, -0.5]])
def test_burg_and_bic_recover_a_known_ar_process(
    coefficients: list[float], rng: np.random.Generator
) -> None:
    x = ar_noise(coefficients, 5000, rng)

    model = bic_model(x, 20)

    assert model.order == len(coefficients)
    np.testing.assert_allclose(model.coefficients, coefficients, atol=0.05)
    assert model.variance == pytest.approx(1.0, rel=0.1)


def test_white_noise_gets_order_zero(rng: np.random.Generator) -> None:
    assert bic_model(rng.standard_normal(4000), 20).order == 0


def test_burg_gives_every_order_with_shrinking_variance(rng: np.random.Generator) -> None:
    models = burg(ar_noise([0.6], 1000, rng), 5)

    assert [model.order for model in models] == [0, 1, 2, 3, 4, 5]
    assert all(b.variance <= a.variance for a, b in zip(models, models[1:], strict=False))


def test_whitening_undoes_the_ar_filter_and_drops_the_first_rows(
    rng: np.random.Generator,
) -> None:
    noise = rng.standard_normal(200)
    x = lfilter([1.0], [1.0, -0.5], noise)

    white = whiten(ArModel(np.array([0.5]), 1.0), np.column_stack([x, x]))

    assert white.shape == (199, 2)
    np.testing.assert_allclose(white[:, 0], noise[1:])


def test_bic_models_pick_each_columns_burg_model_by_bic(rng: np.random.Generator) -> None:
    n = 800
    x = np.column_stack(
        [ar_noise([0.7], n, rng), ar_noise([1.2, -0.5], n, rng), rng.standard_normal(n)]
    )
    x = np.column_stack([x, np.zeros(n)])  # stops at once: no variance to explain

    models = bic_models(x, 12)

    for column, model in enumerate(models[:3]):
        each = burg(x[:, column], 12)
        scores = [n * np.log(m.variance) + m.order * np.log(n) for m in each]
        expected = each[int(np.argmin(scores))]
        assert model.order == expected.order
        np.testing.assert_allclose(model.coefficients, expected.coefficients, rtol=1e-10)
        assert model.variance == pytest.approx(expected.variance, rel=1e-10)
    assert models[3].order == 0 and models[3].variance == 0.0


def test_whitening_from_shared_delays_equals_whitening(rng: np.random.Generator) -> None:
    values = rng.standard_normal((300, 3))
    delays = lagged(values, 5)

    for coefficients in ([], [0.5], [0.4, -0.2, 0.1]):
        model = ArModel(np.array(coefficients), 1.0)
        np.testing.assert_allclose(whitened(model, delays), whiten(model, values), atol=1e-12)


def test_the_highest_order_is_10_s_of_samples_at_most_a_quarter_of_the_data() -> None:
    assert max_order(10.1728, 6000) == 101
    assert max_order(10.0, 100) == 25
