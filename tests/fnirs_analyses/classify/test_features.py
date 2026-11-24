"""Tests for classify/features.py: the feature functions, FeatureInput and extract."""

from __future__ import annotations

import numpy as np
import pytest
from scipy import stats

from fnirs_analyses.classify.features import (
    FEATURES,
    PART_COUNTS,
    SEGMENT_COUNTS,
    SEGMENTED,
    FeatureInput,
    extract,
    segment_feature,
    segment_mean,
    segment_names,
    window_slope,
)
from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.processing.base import TapInfo

TIMES = np.arange(0.0, 5.0, 0.25)
RAMP = np.column_stack([2 * TIMES + 1, -TIMES])
THIRDS = ("mean_first_third", "mean_middle_third", "mean_last_third")
SEGMENTS = THIRDS + tuple(name for count in SEGMENT_COUNTS for name in segment_names(count))
WHOLE_WINDOW = tuple(name for name in FEATURES if name not in THIRDS and "_segment_" not in name)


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
    for name in SEGMENTS:
        assert FEATURES[name](TIMES, values) == pytest.approx([3.0])


def test_skewness_and_kurtosis_are_scipys(rng: np.random.Generator) -> None:
    values = rng.gamma(2.0, size=(40, 3))

    np.testing.assert_allclose(FEATURES["skewness"](TIMES, values), stats.skew(values))
    np.testing.assert_allclose(FEATURES["kurtosis"](TIMES, values), stats.kurtosis(values))


def test_skewness_and_kurtosis_of_a_constant_are_nan() -> None:
    values = np.column_stack([np.full(len(TIMES), 3.0), TIMES])

    row = extract(TIMES, values, np.array([0]), np.array([len(TIMES)]), ("skewness", "kurtosis"))

    assert np.all(np.isnan(row[0, :2]))
    np.testing.assert_allclose(row[0, 2:], [0.0, -1.2], atol=1e-2)  # a ramp is uniform: −6/5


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


@pytest.mark.parametrize("samples", [2, 3, 7, 10, 11, 31])
def test_three_segments_are_the_thirds(samples: int, rng: np.random.Generator) -> None:
    values = rng.standard_normal((samples, 2))
    times = np.arange(float(samples))
    stops = np.array([samples])

    np.testing.assert_array_equal(
        extract(times, values, np.array([0]), stops, segment_names(3)),
        extract(times, values, np.array([0]), stops, THIRDS),
    )


@pytest.mark.parametrize(
    ("samples", "count", "means"),
    [
        (list(range(10)), 5, [0.5, 2.5, 4.5, 6.5, 8.5]),
        (list(range(10)), 2, [2.0, 7.0]),
        ([1, 2, 3], 2, [1.5, 2.5]),  # the middle sample is in both halves
        ([1, 3], 10, [1.0] * 5 + [3.0] * 5),  # more segments than samples: none is empty
    ],
)
def test_segments_are_means_over_equal_parts(
    samples: list[float], count: int, means: list[float]
) -> None:
    values = np.array(samples, dtype=np.float64)[:, np.newaxis]
    times = np.arange(float(len(samples)))

    rows = extract(times, values, np.array([0]), np.array([len(samples)]), segment_names(count))

    np.testing.assert_allclose(rows[0], means)


def test_segment_names_and_bounds() -> None:
    assert segment_names(3) == ("mean_segment_1_of_3", "mean_segment_2_of_3", "mean_segment_3_of_3")
    assert all(name in FEATURES for count in SEGMENT_COUNTS for name in segment_names(count))
    with pytest.raises(ValueError, match="segments 0 to 4"):
        segment_mean(5, 5)


def test_a_nan_channel_gives_nan_and_leaves_the_other_alone() -> None:
    values = RAMP.copy()
    values[3, 1] = np.nan
    features = WHOLE_WINDOW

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


def test_every_segmented_feature_exists_per_part_and_reads_only_its_part() -> None:
    assert all(
        name in FEATURES
        for feature in SEGMENTED
        for count in PART_COUNTS
        for name in segment_names(count, feature)
    )
    assert segment_names(2, "slope") == ("slope_segment_1_of_2", "slope_segment_2_of_2")
    # 20 samples in 4 parts of 5: part 3 is samples 10–14.
    assert FEATURES["slope_segment_3_of_4"](TIMES, RAMP) == pytest.approx([2.0, -1.0])
    assert FEATURES["peak_segment_3_of_4"](TIMES, RAMP) == pytest.approx(
        [2 * TIMES[14] + 1, -TIMES[10]]
    )
    assert FEATURES["variance_segment_1_of_4"](TIMES, RAMP) == pytest.approx(
        np.var(RAMP[:5], axis=0)
    )
    assert FEATURES["mean_segment_2_of_5"](TIMES, RAMP) == pytest.approx(
        segment_mean(1, 5)(TIMES, RAMP)
    )
    assert segment_feature(window_slope, 0, 1)(TIMES, RAMP) == pytest.approx([2.0, -1.0])
