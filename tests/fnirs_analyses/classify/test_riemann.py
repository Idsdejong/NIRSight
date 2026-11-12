"""Tests for classify/riemann.py: block covariances in the tangent space (needs pyriemann)."""

from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("pyriemann", reason="the riemann extra isn't installed")

from fnirs_analyses.classify.riemann import TangentSpaceFeatures  # noqa: E402

N_CHANNELS = 6  # per block
LENGTH = 5


def windows(rng: np.random.Generator, n: int, blocks: int = 2) -> np.ndarray:
    return rng.normal(size=(n, blocks * N_CHANNELS * LENGTH))


def test_each_block_gives_its_upper_triangle(rng: np.random.Generator) -> None:
    training = windows(rng, 20)

    found = TangentSpaceFeatures(LENGTH, 2).fit(training).transform(training)

    assert found.shape == (20, 2 * N_CHANNELS * (N_CHANNELS + 1) // 2)
    assert np.isfinite(found).all()


def test_the_blocks_are_apart(rng: np.random.Generator) -> None:
    training = windows(rng, 20)
    changed = training.copy()
    changed[:, N_CHANNELS * LENGTH :] = rng.normal(size=(20, N_CHANNELS * LENGTH))
    half = N_CHANNELS * (N_CHANNELS + 1) // 2

    first = TangentSpaceFeatures(LENGTH, 2).fit(training).transform(training)
    second = TangentSpaceFeatures(LENGTH, 2).fit(changed).transform(changed)

    np.testing.assert_allclose(first[:, :half], second[:, :half])
    assert not np.allclose(first[:, half:], second[:, half:])


def test_windows_like_the_mean_sit_at_the_origin(rng: np.random.Generator) -> None:
    one = windows(rng, 1, blocks=1)

    found = TangentSpaceFeatures(LENGTH, 1, 0.5).fit(np.repeat(one, 5, axis=0)).transform(one)

    np.testing.assert_allclose(found, 0.0, atol=1e-8)


@pytest.mark.parametrize("shrinkage", ["auto", 0.0, 0.3])
def test_a_row_is_transformed_alone(shrinkage: str | float, rng: np.random.Generator) -> None:
    training = rng.normal(size=(15, N_CHANNELS * 12))
    step = TangentSpaceFeatures(12, 1, shrinkage).fit(training)

    whole = step.transform(training)

    for row in range(len(training)):
        np.testing.assert_allclose(step.transform(training[row : row + 1])[0], whole[row])


@pytest.mark.parametrize(
    ("blocks", "shrinkage", "match"),
    [(5, "auto", "don't split into 5 equal blocks"), (1, 1.5, "a weight in")],
)
def test_bad_settings_are_refused(
    blocks: int, shrinkage: float | str, match: str, rng: np.random.Generator
) -> None:
    with pytest.raises(ValueError, match=match):
        TangentSpaceFeatures(LENGTH, blocks, shrinkage).fit(windows(rng, 10))
