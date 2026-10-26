"""Temporal features for classical finger-tapping classifiers."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from scipy.stats import kurtosis, skew

FEATURE_NAMES = (
    "mean",
    "std",
    "min",
    "max",
    "peak_to_peak",
    "skewness",
    "kurtosis",
    "slope",
    "auc",
    "zero_crossing_rate",
    "median",
    "variance",
)


def extract_temporal_features(
    data: np.ndarray,
    *,
    sfreq: float = 3.90625,
) -> np.ndarray:
    """Extract 12 features per channel from epoched time series.

    Parameters
    ----------
    data
        Array shaped ``(n_epochs, n_channels, n_times)``.
    sfreq
        Sampling frequency used for slope and area-under-curve calculations.
    """

    array = np.asarray(data, dtype=float)
    if array.ndim != 3:
        raise ValueError("data must have shape (epochs, channels, times)")
    if array.shape[-1] < 2:
        raise ValueError("at least two time samples are required")
    if sfreq <= 0:
        raise ValueError("sfreq must be positive")

    with np.errstate(all="ignore"):
        means = np.nanmean(array, axis=-1)
        stds = np.nanstd(array, axis=-1)
        minima = np.nanmin(array, axis=-1)
        maxima = np.nanmax(array, axis=-1)
        peak_to_peak = maxima - minima
        skewness = skew(array, axis=-1, nan_policy="omit", bias=False)
        kurtoses = kurtosis(array, axis=-1, nan_policy="omit", bias=False)

        times = np.arange(array.shape[-1], dtype=float) / sfreq
        valid = np.isfinite(array)
        valid_count = valid.sum(axis=-1)
        time_means = np.divide(
            np.sum(valid * times, axis=-1),
            valid_count,
            out=np.zeros_like(means),
            where=valid_count > 0,
        )
        centered_values = np.where(valid, array - means[..., np.newaxis], 0.0)
        centered_valid_times = np.where(
            valid,
            times - time_means[..., np.newaxis],
            0.0,
        )
        slope_denominator = np.sum(centered_valid_times**2, axis=-1)
        slopes = np.divide(
            np.sum(centered_valid_times * centered_values, axis=-1),
            slope_denominator,
            out=np.zeros_like(means),
            where=slope_denominator > 0,
        )

        # Interpolate a missing value to the channel mean for two-point temporal features.
        filled = np.where(valid, array, means[..., np.newaxis])
        auc = np.trapezoid(filled, dx=1.0 / sfreq, axis=-1)
        signs = np.signbit(filled)
        zero_crossing_rate = np.mean(signs[..., 1:] != signs[..., :-1], axis=-1)
        medians = np.nanmedian(array, axis=-1)
        variances = np.nanvar(array, axis=-1)

    # Channel-major layout: all 12 features for channel 1, then channel 2, etc.
    stacked = np.stack(
        (
            means,
            stds,
            minima,
            maxima,
            peak_to_peak,
            skewness,
            kurtoses,
            slopes,
            auc,
            zero_crossing_rate,
            medians,
            variances,
        ),
        axis=-1,
    )
    return np.nan_to_num(stacked, nan=0.0, posinf=0.0, neginf=0.0).reshape(array.shape[0], -1)


def feature_names(ch_names: Sequence[str]) -> list[str]:
    """Return names matching :func:`extract_temporal_features` column order."""

    return [f"{channel}__{feature}" for channel in ch_names for feature in FEATURE_NAMES]


# A concise alias for notebooks and callers that use the plan's module terminology.
extract_features = extract_temporal_features
