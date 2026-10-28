"""Channel quality: per-pair metrics over one window of raw intensities, and the flags from them.

Every metric is a pure function of one window: the baseline window for the frozen flags, the last
60 s for "now" (``quality_tracker.py``). Filters run with zero phase inside the window, which is
still causal: a metric exists only once its window is complete, so it never uses a later sample.

To add a metric: a pure function of one window here, a field in ``QualityMetrics`` and a line in
``measure_quality()``; then a column in the snapshot and the Quality view.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

import numpy as np
from scipy.signal import butter, sosfiltfilt, welch

from fnirs_analyses.core.channels import WavelengthColumns
from fnirs_analyses.core.json_files import check_keys, require_number

SCI_BAND_HZ = (0.5, 1.5)
SCI_ORDER = 2  # butter N: N sections, 2·N poles
MIN_SAMPLES = 3 * (2 * SCI_ORDER + 1) + 1  # sosfiltfilt pads 3 · (2 · sections + 1) samples: 16
CARDIAC_BAND_HZ = (0.7, 1.5)  # resting heart rates, 42–90 beats per minute
CARDIAC_SEGMENT_SECONDS = 16.0  # Welch segments: the shortest power of two covering this


class Flag(StrEnum):
    """A pair's quality at the end of the baseline; ``counts()`` lists them in this order."""

    GOOD = "good"
    CHECK = "check"
    BAD = "bad"


_THRESHOLD_NAMES = {
    "sci_good": "SCI good threshold",
    "sci_bad": "SCI bad threshold",
    "cv_check_percent": "CV check threshold",
    "cv_bad_percent": "CV bad threshold",
}


@dataclass(frozen=True, slots=True)
class QualityThresholds:
    """When a pair is flagged: bad if SCI < ``sci_bad`` or its highest CV > ``cv_bad_percent``;
    check if SCI < ``sci_good`` or its highest CV > ``cv_check_percent``; else good. A NaN SCI or
    CV is bad.

    Thresholds sit inside session settings, so they have no file header of their own.
    """

    sci_good: float = 0.8
    sci_bad: float = 0.6
    cv_check_percent: float = 7.5
    cv_bad_percent: float = 15.0

    def __post_init__(self) -> None:
        for name, what in _THRESHOLD_NAMES.items():
            object.__setattr__(self, name, require_number(getattr(self, name), what))
        if not -1 <= self.sci_bad <= self.sci_good <= 1:
            raise ValueError(
                f"SCI thresholds need −1 ≤ bad ≤ good ≤ 1; got bad {self.sci_bad:g} and good "
                f"{self.sci_good:g}"
            )
        if not 0 < self.cv_check_percent <= self.cv_bad_percent:
            raise ValueError(
                f"CV thresholds need 0 < check ≤ bad; got check {self.cv_check_percent:g} % and "
                f"bad {self.cv_bad_percent:g} %"
            )

    def to_dict(self) -> dict[str, float]:
        """Return the four thresholds by field name."""
        return {name: getattr(self, name) for name in _THRESHOLD_NAMES}

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> QualityThresholds:
        """Return the thresholds stored by ``to_dict()``; every key is required."""
        check_keys(data, _THRESHOLD_NAMES, "Quality thresholds")
        return cls(
            **{name: require_number(data[name], what) for name, what in _THRESHOLD_NAMES.items()}
        )


DEFAULT_THRESHOLDS = QualityThresholds()


@dataclass(frozen=True, slots=True, eq=False)
class QualityMetrics:
    """Quality per pair over one window of raw samples; arrays are read-only, NaN where unknown.

    - ``pairs``, ``wavelengths_nm``: in stream order, as ``WavelengthColumns`` gives them.
    - ``n_samples``: the rows in the window.
    - ``cv_percent``: ``(n_pairs, n_wavelengths)``, SD / mean of the raw intensity · 100.
    - ``sci``: ``(n_pairs,)``, the scalp-coupling index.
    - ``cardiac_percent``: ``(n_pairs, n_wavelengths)``, the OD's share of power in the cardiac
      band, in %.
    """

    pairs: tuple[str, ...]
    wavelengths_nm: tuple[float, ...]
    n_samples: int
    cv_percent: np.ndarray
    sci: np.ndarray
    cardiac_percent: np.ndarray

    def __post_init__(self) -> None:
        object.__setattr__(self, "pairs", tuple(self.pairs))
        object.__setattr__(self, "wavelengths_nm", tuple(self.wavelengths_nm))
        per_wavelength = (len(self.pairs), len(self.wavelengths_nm))
        for name, shape in (
            ("cv_percent", per_wavelength),
            ("sci", (len(self.pairs),)),
            ("cardiac_percent", per_wavelength),
        ):
            array = np.array(getattr(self, name), dtype=np.float64)
            if array.shape != shape:
                raise ValueError(f"QualityMetrics: {name} must be {shape}; got {array.shape}")
            array.flags.writeable = False
            object.__setattr__(self, name, array)


def measure_quality(
    intensities: np.ndarray, layout: WavelengthColumns, sfreq: float
) -> QualityMetrics:
    """Return the quality of one window of raw ``intensities (n, n_channels)``.

    ``layout`` describes the columns (``wavelength_columns(channels)``) and must hold two or more
    wavelengths; the rate ``sfreq`` must be above 3 Hz. A window of fewer than ``MIN_SAMPLES`` rows
    gives NaN everywhere.
    """
    by_wavelength = [intensities[:, columns] for columns in layout.columns]
    n_pairs, n_wavelengths = len(layout.pairs), len(layout.wavelengths_nm)
    if len(intensities) < MIN_SAMPLES:
        unknown = np.full((n_pairs, n_wavelengths), np.nan)
        return QualityMetrics(
            layout.pairs, layout.wavelengths_nm, len(intensities), unknown, unknown[:, 0], unknown
        )
    od = [_window_od(values) for values in by_wavelength]
    return QualityMetrics(
        pairs=layout.pairs,
        wavelengths_nm=layout.wavelengths_nm,
        n_samples=len(intensities),
        cv_percent=np.column_stack([cv_percent(values) for values in by_wavelength]),
        sci=scalp_coupling_index(od, sfreq),
        cardiac_percent=np.column_stack([cardiac_percent(values, sfreq) for values in od]),
    )


def cv_percent(intensities: np.ndarray) -> np.ndarray:
    """Return the coefficient of variation in % per column of ``(n, c)``: ``(c,)``.

    ``100 · SD / mean`` with SD at ddof 0; NaN for a column with a non-finite or non-positive value.
    """
    valid = _valid(intensities)
    safe = np.where(valid, intensities, 1.0)
    return np.where(valid, 100 * safe.std(axis=0) / safe.mean(axis=0), np.nan)


def scalp_coupling_index(od_by_wavelength: Sequence[np.ndarray], sfreq: float) -> np.ndarray:
    """Return the scalp-coupling index per pair: ``(n_pairs,)`` from OD ``(n, n_pairs)`` per
    wavelength.

    Each wavelength's OD is band-passed to ``SCI_BAND_HZ`` with a zero-phase Butterworth filter;
    the index is the Pearson correlation between two wavelengths, the lowest over all wavelength
    pairs when there are more. NaN in any input column, or a flat one, gives NaN. Needs ``sfreq``
    above 3 Hz and at least ``MIN_SAMPLES`` rows.
    """
    if len(od_by_wavelength) < 2:
        raise ValueError("The scalp-coupling index needs two or more wavelengths per pair")
    n_samples = len(od_by_wavelength[0])
    if n_samples < MIN_SAMPLES:
        raise ValueError(
            f"The scalp-coupling index needs {MIN_SAMPLES} or more samples; got {n_samples}"
        )
    sos = butter(SCI_ORDER, SCI_BAND_HZ, btype="bandpass", fs=sfreq, output="sos")
    cardiac = [sosfiltfilt(sos, od, axis=0) for od in od_by_wavelength]
    correlations = [
        _correlation(cardiac[first], cardiac[second])
        for first, second in itertools.combinations(range(len(cardiac)), 2)
    ]
    return np.min(correlations, axis=0)


def cardiac_percent(od: np.ndarray, sfreq: float) -> np.ndarray:
    """Return the share of power in ``CARDIAC_BAND_HZ`` in % per column of OD ``(n, c)``: ``(c,)``.

    A Welch spectrum (Hann segments of the shortest power of two covering
    ``CARDIAC_SEGMENT_SECONDS``, at most ``n``; half overlap; constant detrend); the power in the
    band divided by the power above 0 Hz. NaN for a column with NaN or no power.
    """
    segment = min(len(od), 2 ** math.ceil(math.log2(CARDIAC_SEGMENT_SECONDS * sfreq)))
    frequencies, power = welch(od, fs=sfreq, axis=0, nperseg=segment)
    low, high = CARDIAC_BAND_HZ
    in_band = (frequencies >= low) & (frequencies <= high)
    with np.errstate(invalid="ignore", divide="ignore"):
        return 100 * power[in_band].sum(axis=0) / power[frequencies > 0].sum(axis=0)


def flag_pairs(metrics: QualityMetrics, thresholds: QualityThresholds) -> tuple[Flag, ...]:
    """Return each pair's flag, in ``metrics.pairs`` order (see ``QualityThresholds``)."""
    sci = metrics.sci
    cv = metrics.cv_percent.max(axis=1)
    unknown = ~np.isfinite(sci) | ~np.isfinite(cv)
    with np.errstate(invalid="ignore"):
        bad = unknown | (sci < thresholds.sci_bad) | (cv > thresholds.cv_bad_percent)
        check = (sci < thresholds.sci_good) | (cv > thresholds.cv_check_percent)
    return tuple(
        Flag.BAD if is_bad else Flag.CHECK if is_check else Flag.GOOD
        for is_bad, is_check in zip(bad.tolist(), check.tolist(), strict=True)
    )


def _valid(intensities: np.ndarray) -> np.ndarray:
    """Return ``(c,)`` bool: the columns whose values are all finite and > 0."""
    return np.all(np.isfinite(intensities) & (intensities > 0), axis=0)


def _window_od(intensities: np.ndarray) -> np.ndarray:
    """Return ``−ln(I / mean of I over the window)``; NaN columns where not ``_valid``."""
    valid = _valid(intensities)
    safe = np.where(valid, intensities, 1.0)
    return np.where(valid, -np.log(safe / safe.mean(axis=0)), np.nan)


def _correlation(first: np.ndarray, second: np.ndarray) -> np.ndarray:
    """Return the Pearson correlation per column of two ``(n, c)`` arrays; NaN for a flat column."""
    first = first - first.mean(axis=0)
    second = second - second.mean(axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):
        return (first * second).sum(axis=0) / np.sqrt(
            (first * first).sum(axis=0) * (second * second).sum(axis=0)
        )
