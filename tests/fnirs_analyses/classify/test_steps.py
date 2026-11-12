"""Tests for classify/steps.py: the channel layout and spatial PCA."""

from __future__ import annotations

import io

import joblib
import numpy as np
import pytest

from fnirs_analyses.classify.steps import SpatialPCA, channel_series

N_CHANNELS = 6


def test_channel_series_reads_the_channel_major_layout() -> None:
    features = np.arange(12.0).reshape(1, 12)  # 6 channels × 2 features

    series = channel_series(features, 2)

    assert series.shape == (1, 6, 2)
    np.testing.assert_array_equal(series[0, 1], [2.0, 3.0])


@pytest.mark.parametrize(
    ("count", "match"), [(None, "Set features_per_channel"), (5, "don't hold")]
)
def test_channel_series_needs_a_layout_that_fits(count: int | None, match: str) -> None:
    with pytest.raises(ValueError, match=match):
        channel_series(np.zeros((2, 12)), count)


def shared_pattern(rng: np.random.Generator, n: int) -> np.ndarray:
    """Return windows ``(n, N_CHANNELS)`` that are a channel mean plus one pattern every channel
    shares in its own proportion."""
    mean = rng.normal(size=N_CHANNELS)
    weights = rng.normal(size=N_CHANNELS)
    return mean + rng.normal(size=(n, 1)) * weights


def test_a_pattern_every_channel_shares_is_removed(rng: np.random.Generator) -> None:
    windows = shared_pattern(rng, 40)

    cleaned = SpatialPCA(1, 1).fit(windows).transform(windows)

    # Only the training mean is left.
    np.testing.assert_allclose(cleaned, np.broadcast_to(windows.mean(axis=0), windows.shape))


def test_no_components_change_nothing(rng: np.random.Generator) -> None:
    windows = rng.normal(size=(20, N_CHANNELS))

    np.testing.assert_allclose(SpatialPCA(0, 1).fit(windows).transform(windows), windows)


def test_the_components_come_from_one_class(rng: np.random.Generator) -> None:
    rest = shared_pattern(rng, 30)
    task = rng.normal(size=(30, N_CHANNELS)) * 5
    windows = np.vstack([rest, task])
    classes = np.repeat([0, 1], 30)

    on_rest = SpatialPCA(1, 1, fit_class=0).fit(windows, classes)

    expected = SpatialPCA(1, 1).fit(rest)
    np.testing.assert_allclose(np.abs(on_rest.components_), np.abs(expected.components_))
    with pytest.raises(ValueError, match="give the classes"):
        SpatialPCA(1, 1, fit_class=0).fit(windows)


def test_each_feature_has_its_own_components(rng: np.random.Generator) -> None:
    first = shared_pattern(rng, 30)
    second = rng.normal(size=(30, N_CHANNELS))
    features = np.stack([first, second], axis=2).reshape(30, -1)  # channel-major

    cleaned = channel_series(SpatialPCA(1, 2).fit(features).transform(features), 2)

    alone = SpatialPCA(1, 1).fit(second).transform(second)
    np.testing.assert_allclose(cleaned[:, :, 1], alone)
    assert np.ptp(cleaned[:, :, 0], axis=0).max() < 1e-10


def test_a_row_is_transformed_alone_and_survives_pickling(rng: np.random.Generator) -> None:
    windows = rng.normal(size=(25, 2 * N_CHANNELS))
    step = SpatialPCA(2, 2).fit(windows)
    buffer = io.BytesIO()
    joblib.dump(step, buffer)
    buffer.seek(0)
    loaded = joblib.load(buffer)

    whole = step.transform(windows)

    for row in range(len(windows)):
        np.testing.assert_array_equal(loaded.transform(windows[row : row + 1])[0], whole[row])


def test_too_many_components_are_refused(rng: np.random.Generator) -> None:
    with pytest.raises(ValueError, match="can remove 0 to 5 components"):
        SpatialPCA(6, 1).fit(rng.normal(size=(20, N_CHANNELS)))
