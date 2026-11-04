"""Tests for classify/features.py: the feature functions, FeatureInput and extract."""

from __future__ import annotations

import numpy as np
import pytest

from fnirs_analyses.classify.features import FEATURES, FeatureInput, extract
from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.processing.base import TapInfo

TIMES = np.arange(0.0, 5.0, 0.25)
RAMP = np.column_stack([2 * TIMES + 1, -TIMES])
THIRDS = ("mean_first_third", "mean_middle_third", "mean_last_third")


def test_features_of_a_ramp() -> None:
    assert FEATURES["mean"](TIMES, RAMP) == pytest.approx([2 * TIMES.mean() + 1, -TIMES.mean()])
    assert FEATURES["slope"](TIMES, RAMP) == pytest.approx([2.0, -1.0])
    assert FEATURES["peak"](TIMES, RAMP) == pytest.approx([2 * TIMES[-1] + 1, 0.0])
    assert FEATURES["minimum"](TIMES, RAMP) == pytest.approx([1.0, -TIMES[-1]])
    assert FEATURES["variance"](TIMES, RAMP) == pytest.approx([4 * np.var(TIMES), np.var(TIMES)])


def test_features_of_a_constant() -> None:
    values = np.full((len(TIMES), 1), 3.0)

    assert FEATURES["slope"](TIMES, values) == pytest.approx([0.0])
    assert FEATURES["variance"](TIMES, values) == pytest.approx([0.0])
    for third in THIRDS:
        assert FEATURES[third](TIMES, values) == pytest.approx([3.0])


@pytest.mark.parametrize(
    ("samples", "means"),
    [
        ([1, 1, 1, 2, 2, 2, 3, 3, 3], [1.0, 2.0, 3.0]),
        ([1, 2, 3, 4], [1.5, 2.5, 3.5]),  # the thirds share the samples at their boundaries
        ([1, 3], [1.0, 2.0, 3.0]),  # the shortest window: no third is empty
    ],
)
def test_the_thirds_are_means_over_the_windows_samples(
    samples: list[float], means: list[float]
) -> None:
    values = np.array(samples, dtype=np.float64)[:, np.newaxis]
    times = np.arange(float(len(samples)))

    rows = extract(times, values, np.array([0]), np.array([len(samples)]), THIRDS)

    np.testing.assert_allclose(rows[0], means)


def test_a_nan_channel_gives_nan_and_leaves_the_other_alone() -> None:
    values = RAMP.copy()
    values[3, 1] = np.nan
    features = tuple(name for name in FEATURES if name not in THIRDS)

    row = extract(TIMES, values, np.array([0]), np.array([len(TIMES)]), features)

    assert np.all(np.isfinite(row[0, : len(features)]))
    assert np.all(np.isnan(row[0, len(features) :]))


def test_a_nan_sample_reaches_only_the_thirds_that_read_it() -> None:
    values = RAMP.copy()
    values[3, 1] = np.nan

    row = extract(TIMES, values, np.array([0]), np.array([len(TIMES)]), THIRDS)

    assert np.all(np.isfinite(row[0, :3]))
    np.testing.assert_array_equal(np.isnan(row[0, 3:]), [True, False, False])


def test_a_window_under_two_samples_gives_a_nan_row() -> None:
    rows = extract(TIMES, RAMP, np.array([0, 3, 5]), np.array([4, 4, 5]), ("mean", "slope"))

    assert np.all(np.isfinite(rows[0]))
    assert np.all(np.isnan(rows[1:]))


def test_extract_is_channel_major() -> None:
    rows = extract(TIMES, RAMP, np.array([0]), np.array([len(TIMES)]), ("mean", "slope"))

    expected = [RAMP[:, 0].mean(), 2.0, RAMP[:, 1].mean(), -1.0]
    np.testing.assert_allclose(rows[0], expected)


def test_extract_does_not_depend_on_memory_layout(rng: np.random.Generator) -> None:
    values = rng.standard_normal((len(TIMES), 8))
    fortran = np.asfortranarray(values)
    starts, stops = np.array([0, 3]), np.array([len(TIMES), 19])

    np.testing.assert_array_equal(
        extract(TIMES, fortran, starts, stops, tuple(FEATURES)),
        extract(TIMES, values, starts, stops, tuple(FEATURES)),
    )


def test_names_are_channel_major() -> None:
    feature_input = FeatureInput("filtered", ("S1_D1 hbo", "S1_D1 hbr"), ("mean", "slope"))

    assert feature_input.names() == (
        "S1_D1 hbo mean",
        "S1_D1 hbo slope",
        "S1_D1 hbr mean",
        "S1_D1 hbr slope",
    )
    assert FeatureInput("filtered", ("S1_D1 hbr",), ("minimum", "mean_last_third")).names() == (
        "S1_D1 hbr minimum",
        "S1_D1 hbr mean_last_third",
    )


def test_pairs_and_pair_mask() -> None:
    feature_input = FeatureInput("hb", ("S1_D1 hbo", "S2_D2 hbo", "S1_D1 hbr"), ("mean", "slope"))

    assert feature_input.pairs() == ("S1_D1", "S2_D2")
    np.testing.assert_array_equal(
        feature_input.pair_mask({"S2_D2"}), [False, False, True, True, False, False]
    )
    assert not feature_input.pair_mask(set()).any()


@pytest.mark.parametrize(
    ("tap", "channels", "features", "match"),
    [
        ("filtered", ("S1_D1 hbo",), ("median",), "Unknown feature"),
        ("smoothed", ("S1_D1 hbo",), ("mean",), "Unknown tap"),
        ("filtered", (), ("mean",), "one or more channels"),
        ("filtered", ("S1_D1 hbo",), (), "one or more features"),
        ("filtered", ("S1_D1 hbo", "S1_D1 hbo"), ("mean",), "twice"),
    ],
)
def test_invalid_inputs_are_refused(
    tap: str, channels: tuple[str, ...], features: tuple[str, ...], match: str
) -> None:
    with pytest.raises(ValueError, match=match):
        FeatureInput(tap, channels, features)  # type: ignore[arg-type]


def test_from_tap_picks_the_measures_in_tap_order() -> None:
    names = ["S1_D1 hbo", "S2_D2 hbo", "S1_D1 hbr", "S2_D2 hbr", "S1_D1 hbt", "S2_D2 hbt"]
    info = TapInfo(describe_channels(names), "µM")

    feature_input = FeatureInput.from_tap("filtered", info, ("hbo", "hbr"), ("mean",))

    assert feature_input.channels == tuple(names[:4])
    with pytest.raises(ValueError, match="no 760 channels"):
        FeatureInput.from_tap("filtered", info, ("760",), ("mean",))


def test_dict_round_trips() -> None:
    feature_input = FeatureInput("filtered", ("S1_D1 hbo", "S1_D1 hbr"), ("peak", "variance"))

    assert FeatureInput.from_dict(feature_input.to_dict()) == feature_input
    with pytest.raises(ValueError, match="missing features"):
        FeatureInput.from_dict({"tap": "filtered", "channels": ["S1_D1 hbo"]})
