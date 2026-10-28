"""Tests for analysis/quality.py: the metrics on known signals, NaN rules, flags and S01."""

from __future__ import annotations

import math
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.analysis.quality import (
    DEFAULT_THRESHOLDS,
    MIN_SAMPLES,
    Flag,
    QualityMetrics,
    QualityThresholds,
    cardiac_percent,
    cv_percent,
    flag_pairs,
    measure_quality,
    scalp_coupling_index,
)
from fnirs_analyses.core.baseline import ProtocolBaseline, resolve
from fnirs_analyses.core.channels import wavelength_columns
from fnirs_analyses.core.protocol import load_protocol
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.formats.nirs import read_nirs
from tests.fnirs_analyses import helpers

SFREQ = 4.0
TIMES = np.arange(240) / SFREQ


def sine(hz: float) -> np.ndarray:
    return np.sin(2 * np.pi * hz * TIMES)[:, None]


def measure(recording: Recording, rows: slice = slice(None)) -> QualityMetrics:
    layout = wavelength_columns(recording.channels)
    return measure_quality(recording.intensities[rows], layout, recording.sfreq)


# ---------------------------------------------------------------------------
# metrics on known signals
# ---------------------------------------------------------------------------


def test_cv_of_an_alternating_column_is_ten_percent() -> None:
    values = np.array([[0.9], [1.1]] * 40)

    np.testing.assert_allclose(cv_percent(values), [10.0], rtol=0, atol=1e-12)


@pytest.mark.parametrize(
    ("signal", "low", "high"),
    [
        (sine(1.1), 95, 100),
        (sine(0.2), 0, 5),
        (sine(1.0) + sine(0.1), 40, 60),
    ],
    ids=["cardiac sine", "slow sine", "half and half"],
)
def test_cardiac_percent_of_known_signals(signal: np.ndarray, low: float, high: float) -> None:
    (share,) = cardiac_percent(signal, SFREQ)

    assert low < share <= high


def test_coupled_pairs_have_a_high_sci_and_uncoupled_ones_a_low_one(
    rng: np.random.Generator,
) -> None:
    recording = helpers.pulse_recording([True, True, False, False], rng=rng)

    metrics = measure(recording)

    assert np.all(metrics.sci[:2] > 0.95)
    assert np.all(np.abs(metrics.sci[2:]) < 0.5)


def test_metrics_have_their_shapes_and_are_read_only(rng: np.random.Generator) -> None:
    recording = helpers.pulse_recording([True, True, False, False], rng=rng)

    metrics = measure(recording)

    assert metrics.pairs == ("S1_D1", "S2_D2", "S3_D3", "S4_D4")
    assert metrics.wavelengths_nm == (760.0, 850.0)
    assert metrics.n_samples == 240
    assert metrics.cv_percent.shape == (4, 2)
    assert metrics.sci.shape == (4,)
    assert metrics.cardiac_percent.shape == (4, 2)
    for array in (metrics.cv_percent, metrics.sci, metrics.cardiac_percent):
        assert not array.flags.writeable


def test_three_wavelengths_take_the_lowest_correlation(rng: np.random.Generator) -> None:
    coupled = helpers.pulse_recording([True, True], rng=rng, wavelengths_nm=(760, 810, 850))
    intensities = coupled.intensities.copy()
    intensities[:, 2:4] = 1 + 0.01 * rng.standard_normal((len(intensities), 2))
    one_uncoupled = Recording("pulse", coupled.times, intensities, coupled.channels, SFREQ)

    assert np.all(measure(coupled).sci > 0.95)
    assert np.all(np.abs(measure(one_uncoupled).sci) < 0.5)


def test_scalp_coupling_index_needs_two_wavelengths_and_enough_samples() -> None:
    with pytest.raises(ValueError, match="two or more wavelengths"):
        scalp_coupling_index([np.zeros((40, 2))], SFREQ)
    with pytest.raises(ValueError, match=f"{MIN_SAMPLES} or more samples"):
        scalp_coupling_index([np.zeros((15, 2))] * 2, SFREQ)


# ---------------------------------------------------------------------------
# NaN
# ---------------------------------------------------------------------------


def test_a_zero_intensity_makes_only_its_pair_nan(rng: np.random.Generator) -> None:
    recording = helpers.pulse_recording([True, True, True], rng=rng)
    intensities = recording.intensities.copy()
    intensities[100, 1] = 0.0  # S2_D2 760
    broken = Recording("pulse", recording.times, intensities, recording.channels, SFREQ)

    clean, metrics = measure(recording), measure(broken)

    assert np.isnan(metrics.cv_percent[1, 0])
    assert np.isfinite(metrics.cv_percent[1, 1])
    assert np.isnan(metrics.sci[1])
    assert np.isnan(metrics.cardiac_percent[1, 0])
    for name in ("cv_percent", "sci", "cardiac_percent"):
        np.testing.assert_array_equal(getattr(metrics, name)[[0, 2]], getattr(clean, name)[[0, 2]])


def test_a_constant_channel_has_cv_zero_and_no_sci(rng: np.random.Generator) -> None:
    recording = helpers.pulse_recording([True, True], rng=rng)
    intensities = recording.intensities.copy()
    intensities[:, 0] = 1.0
    flat = Recording("pulse", recording.times, intensities, recording.channels, SFREQ)

    metrics = measure(flat)

    assert metrics.cv_percent[0, 0] == 0.0
    assert np.isnan(metrics.sci[0])
    assert np.isfinite(metrics.sci[1])


def test_too_few_samples_give_nan_everywhere(rng: np.random.Generator) -> None:
    recording = helpers.pulse_recording([True, False], rng=rng)

    short = measure(recording, slice(0, MIN_SAMPLES - 1))
    enough = measure(recording, slice(0, MIN_SAMPLES))

    assert short.n_samples == 15
    for array in (short.cv_percent, short.sci, short.cardiac_percent):
        assert np.isnan(array).all()
    for array in (enough.cv_percent, enough.sci, enough.cardiac_percent):
        assert np.isfinite(array).all()


# ---------------------------------------------------------------------------
# flags
# ---------------------------------------------------------------------------


FLAG_CASES = [
    (0.8, 7.5, 7.5, Flag.GOOD),
    (0.7999, 1.0, 1.0, Flag.CHECK),
    (0.6, 1.0, 1.0, Flag.CHECK),
    (0.5999, 1.0, 1.0, Flag.BAD),
    (0.9, 1.0, 7.51, Flag.CHECK),
    (0.9, 15.01, 1.0, Flag.BAD),
    (math.nan, 1.0, 1.0, Flag.BAD),
    (0.9, math.nan, 1.0, Flag.BAD),
]


def metrics_of(rows: list[tuple[float, float, float]]) -> QualityMetrics:
    """Return hand-built metrics with one pair per ``(sci, cv_760, cv_850)``."""
    n = len(rows)
    return QualityMetrics(
        pairs=tuple(f"S{i}_D{i}" for i in range(1, n + 1)),
        wavelengths_nm=(760.0, 850.0),
        n_samples=80,
        cv_percent=[[cv_760, cv_850] for _, cv_760, cv_850 in rows],
        sci=[sci for sci, _, _ in rows],
        cardiac_percent=np.full((n, 2), 50.0),
    )


def test_flags_follow_the_thresholds() -> None:
    metrics = metrics_of([case[:3] for case in FLAG_CASES])

    flags = flag_pairs(metrics, DEFAULT_THRESHOLDS)

    assert flags == tuple(case[3] for case in FLAG_CASES)


def test_custom_thresholds_move_the_boundary() -> None:
    metrics = metrics_of([(0.85, 1.0, 1.0), (0.9, 5.0, 1.0)])
    strict = QualityThresholds(sci_good=0.9, cv_check_percent=4.0)

    assert flag_pairs(metrics, DEFAULT_THRESHOLDS) == (Flag.GOOD, Flag.GOOD)
    assert flag_pairs(metrics, strict) == (Flag.CHECK, Flag.CHECK)


def test_default_thresholds_are_the_specs() -> None:
    assert DEFAULT_THRESHOLDS.to_dict() == {
        "sci_good": 0.8,
        "sci_bad": 0.6,
        "cv_check_percent": 7.5,
        "cv_bad_percent": 15.0,
    }


def test_thresholds_round_trip() -> None:
    thresholds = QualityThresholds(0.75, 0.5, 5, 10)

    assert QualityThresholds.from_dict(thresholds.to_dict()) == thresholds
    assert isinstance(thresholds.cv_check_percent, float)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"sci_bad": 0.9}, "SCI thresholds need −1 ≤ bad ≤ good ≤ 1; got bad 0.9 and good 0.8"),
        (
            {"cv_check_percent": 20},
            "CV thresholds need 0 < check ≤ bad; got check 20 % and bad 15 %",
        ),
        ({"cv_check_percent": 0}, "CV thresholds need 0 < check"),
        ({"sci_good": True}, "SCI good threshold must be a number"),
    ],
)
def test_thresholds_reject_bad_values(changes: dict[str, object], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        QualityThresholds(**changes)


def test_thresholds_from_dict_is_strict() -> None:
    data = DEFAULT_THRESHOLDS.to_dict()

    with pytest.raises(ValueError, match="unknown keys"):
        QualityThresholds.from_dict({**data, "sci_now": 0.5})
    del data["cv_bad_percent"]
    with pytest.raises(ValueError, match="missing cv_bad_percent"):
        QualityThresholds.from_dict(data)


def test_metrics_reject_a_wrong_shape() -> None:
    with pytest.raises(ValueError, match=r"QualityMetrics: sci must be \(2,\); got \(1,\)"):
        QualityMetrics(
            ("S1_D1", "S2_D2"), (760.0, 850.0), 80, np.ones((2, 2)), [1.0], np.ones((2, 2))
        )


# ---------------------------------------------------------------------------
# S01
# ---------------------------------------------------------------------------


def baseline_metrics(path: Path) -> QualityMetrics:
    recording = read_nirs(path)
    protocol = load_protocol(helpers.REPO_ROOT / "protocols" / "finger_tapping_2025.json")
    window = resolve(ProtocolBaseline(), recording.times[0], recording.triggers, protocol)
    inside = (recording.times >= window.start) & (recording.times < window.end)
    assert inside.sum() == 78
    layout = wavelength_columns(recording.channels)
    return measure_quality(recording.intensities[inside], layout, recording.sfreq)


@pytest.mark.data
def test_s01r1_baseline_flags_one_pair_to_check(s01_nirs: Callable[[int], Path]) -> None:
    metrics = baseline_metrics(s01_nirs(1))

    flags = flag_pairs(metrics, DEFAULT_THRESHOLDS)

    assert (flags.count(Flag.GOOD), flags.count(Flag.CHECK), flags.count(Flag.BAD)) == (47, 1, 0)
    assert [pair for pair, flag in zip(metrics.pairs, flags, strict=True) if flag != Flag.GOOD] == [
        "S3_D3"
    ]
    s3_d3, s13_d13 = metrics.pairs.index("S3_D3"), metrics.pairs.index("S13_D13")
    np.testing.assert_allclose(metrics.sci[s3_d3], 0.6895262607903512, rtol=1e-9)
    np.testing.assert_allclose(
        metrics.cv_percent[s3_d3], [0.7650202836767377, 1.1191614424516583], rtol=1e-9
    )
    np.testing.assert_allclose(
        metrics.cardiac_percent[s3_d3], [70.9615242581195, 43.87277922343305], rtol=1e-9
    )
    np.testing.assert_allclose(metrics.cardiac_percent[s13_d13, 0], 83.81154848972147, rtol=1e-9)
    assert 0.6895 <= metrics.sci.min() and metrics.sci.max() <= 0.9994
    assert metrics.cv_percent.max() < 3.76


@pytest.mark.data
def test_s01r2_baseline_flags_only_s3_d3_to_check(s01_nirs: Callable[[int], Path]) -> None:
    metrics = baseline_metrics(s01_nirs(2))

    flags = flag_pairs(metrics, DEFAULT_THRESHOLDS)

    assert Flag.BAD not in flags
    assert [pair for pair, flag in zip(metrics.pairs, flags, strict=True) if flag != Flag.GOOD] == [
        "S3_D3"
    ]
    np.testing.assert_allclose(
        metrics.sci[metrics.pairs.index("S3_D3")], 0.7961751021441105, rtol=1e-9
    )
