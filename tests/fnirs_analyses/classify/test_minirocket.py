"""Tests for classify/minirocket.py: kernels, dilations, quantiles, the convolution and the
features."""

from __future__ import annotations

import numpy as np
import pytest
from sklearn.linear_model import RidgeClassifier

from fnirs_analyses.classify.minirocket import (
    KERNELS,
    MiniRocket,
    convolve,
    fit_dilations,
    kernel_weights,
    quantiles,
)

LENGTH = 10  # a window's 10 segment means


def test_the_84_kernels_weigh_minus_one_and_two_and_sum_to_zero() -> None:
    weights = np.array([kernel_weights(kernel) for kernel in range(len(KERNELS))])

    assert weights.shape == (84, 9)
    assert set(np.unique(weights)) == {-1.0, 2.0}
    np.testing.assert_array_equal(weights.sum(axis=1), 0.0)
    assert len({tuple(row) for row in weights}) == 84


@pytest.mark.parametrize(("length", "dilations"), [(10, [1]), (9, [1]), (100, None)])
def test_each_kernel_gets_its_share_of_the_features(length: int, dilations: list | None) -> None:
    found, per_dilation = fit_dilations(length, 10_000, 32)

    assert per_dilation.sum() == 10_000 // 84
    assert found[0] == 1 and np.all(np.diff(found) > 0)
    assert found[-1] <= (length - 1) / 8
    if dilations is not None:
        np.testing.assert_array_equal(found, dilations)


def test_the_quantiles_are_the_golden_ratio_sequence() -> None:
    golden = (np.sqrt(5) + 1) / 2

    np.testing.assert_allclose(quantiles(3), [golden % 1, 2 * golden % 1, 3 * golden % 1])
    assert np.all((quantiles(500) >= 0) & (quantiles(500) < 1))


@pytest.mark.parametrize("dilation", [1, 2])
def test_the_convolution_is_zero_padded_and_dilated(
    dilation: int, rng: np.random.Generator
) -> None:
    series = rng.normal(size=(3, 30))
    weights = kernel_weights(5)

    found = convolve(series, weights, dilation)

    padding = 4 * dilation
    padded = np.pad(series, ((0, 0), (padding, padding)))
    for position in range(30):
        taps = padded[:, position : position + 8 * dilation + 1 : dilation]
        np.testing.assert_allclose(found[:, position], taps @ weights)


def windows(rng: np.random.Generator, n: int, n_channels: int = 4) -> np.ndarray:
    return rng.normal(size=(n, n_channels * LENGTH))


def test_the_features_are_proportions_and_seeded(rng: np.random.Generator) -> None:
    training = windows(rng, 30)

    found = MiniRocket(LENGTH, random_state=1).fit(training).transform(training)
    again = MiniRocket(LENGTH, random_state=1).fit(training).transform(training)
    other = MiniRocket(LENGTH, random_state=2).fit(training).transform(training)

    assert found.shape == (30, 84 * (10_000 // 84))
    assert np.all((found >= 0) & (found <= 1))
    np.testing.assert_array_equal(found, again)
    assert not np.array_equal(found, other)


def test_a_row_is_transformed_alone(rng: np.random.Generator) -> None:
    training = windows(rng, 12)
    step = MiniRocket(LENGTH, n_features=840).fit(training)

    whole = step.transform(training)

    for row in range(len(training)):
        np.testing.assert_array_equal(step.transform(training[row : row + 1])[0], whole[row])


def test_shapes_in_time_are_told_apart(rng: np.random.Generator) -> None:
    rising, falling = np.linspace(-1, 1, LENGTH), np.linspace(1, -1, LENGTH)
    classes = np.repeat([0, 1], 40)
    shapes = np.where(classes[:, None, None] == 0, rising, falling)
    features = (np.repeat(shapes, 3, axis=1) + 0.3 * rng.normal(size=(80, 3, LENGTH))).reshape(
        80, -1
    )
    step = MiniRocket(LENGTH, n_features=840).fit(features[::2])

    model = RidgeClassifier().fit(step.transform(features[::2]), classes[::2])

    assert model.score(step.transform(features[1::2]), classes[1::2]) > 0.9


def test_a_series_under_nine_values_is_refused(rng: np.random.Generator) -> None:
    with pytest.raises(ValueError, match="9 or more values per channel; got 5"):
        MiniRocket(5).fit(rng.normal(size=(10, 20)))
