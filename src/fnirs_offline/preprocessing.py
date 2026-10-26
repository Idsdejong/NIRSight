"""Epoch construction, resampling, array conversion, and signal checks."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import mne
import numpy as np

from .config import TARGET_SFREQ


def resample_to_target(raw, target_sfreq: float = TARGET_SFREQ, *, copy: bool = True):
    """Return raw data at the cohort sampling rate."""

    result = raw.copy() if copy else raw
    current_sfreq = result.info["sfreq"]
    # MNE requires exactly equal sampling metadata when concatenating epochs.
    # Published standard runs differ at ~1e-13 Hz due to timestamp estimation;
    # changing that metadata is more faithful than filtering the signal again.
    if np.isclose(current_sfreq, target_sfreq, rtol=0.0, atol=1e-6):
        with result.info._unlock():  # MNE has no public setter for sfreq metadata.
            result.info["sfreq"] = float(target_sfreq)
    else:
        result.load_data().resample(target_sfreq, npad="auto", verbose="ERROR")
    return result


def create_epochs(
    raw,
    trigger_map: Mapping[int, int],
    *,
    tmin: float = 0.0,
    tmax: float = 10.0,
):
    """Create fixed task epochs from a raw recording's annotations."""

    from .loading import extract_task_annotations

    events, event_id = extract_task_annotations(raw, trigger_map)
    if not len(events):
        raise ValueError("Recording contains no recognized finger-task annotations")
    return mne.Epochs(
        raw,
        events,
        event_id=event_id,
        tmin=tmin,
        tmax=tmax,
        baseline=None,
        preload=True,
        picks=mne.pick_types(raw.info, fnirs=True),
        reject_by_annotation=False,
        event_repeated="error",
        verbose="ERROR",
    )


def epochs_to_array(epochs) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Convert MNE epochs to ``(epochs, channels, time)`` and zero-based labels."""

    data = epochs.get_data(copy=True)
    labels = epochs.events[:, 2].astype(np.int64, copy=True) - 1
    return data, labels, list(epochs.ch_names)


def check_signal_quality(
    data,
    ch_names: Sequence[str] | None = None,
    *,
    variance_threshold: float = 1e-20,
) -> dict[str, object]:
    """Report finite-value, variance, and paired HbO/HbR quality diagnostics."""

    if hasattr(data, "get_data"):
        ch_names = list(data.ch_names) if ch_names is None else list(ch_names)
        array = data.get_data()
    else:
        array = np.asarray(data)
    if array.ndim == 2:
        array = array[np.newaxis, ...]
    if array.ndim != 3:
        raise ValueError("data must have shape (epochs, channels, times) or (channels, times)")
    if ch_names is not None and len(ch_names) != array.shape[1]:
        raise ValueError("ch_names length does not match the channel dimension")

    finite = np.isfinite(array)
    variances = np.nanvar(np.where(finite, array, np.nan), axis=(0, 2))
    flat_indices = np.flatnonzero((variances <= variance_threshold) | ~np.isfinite(variances))
    flat_channels = (
        [ch_names[index] for index in flat_indices] if ch_names else flat_indices.tolist()
    )

    paired_correlations: dict[str, float] = {}
    if ch_names:
        lookup = {name.lower(): index for index, name in enumerate(ch_names)}
        for index, name in enumerate(ch_names):
            lower = name.lower()
            if not lower.endswith(" hbo"):
                continue
            pair_name = f"{name[:-4]} hbr"
            pair_index = lookup.get(pair_name.lower())
            if pair_index is None:
                continue
            hbo = array[:, index, :].reshape(-1)
            hbr = array[:, pair_index, :].reshape(-1)
            valid = np.isfinite(hbo) & np.isfinite(hbr)
            if valid.sum() > 1 and np.std(hbo[valid]) > 0 and np.std(hbr[valid]) > 0:
                paired_correlations[name[:-4]] = float(np.corrcoef(hbo[valid], hbr[valid])[0, 1])

    correlation_values = np.asarray(list(paired_correlations.values()), dtype=float)
    return {
        "n_epochs": int(array.shape[0]),
        "n_channels": int(array.shape[1]),
        "n_times": int(array.shape[2]),
        "nan_count": int(np.isnan(array).sum()),
        "inf_count": int(np.isinf(array).sum()),
        "all_finite": bool(finite.all()),
        "flat_channels": flat_channels,
        "channel_variance": variances,
        "hbo_hbr_correlations": paired_correlations,
        "mean_hbo_hbr_correlation": (
            float(np.mean(correlation_values)) if correlation_values.size else None
        ),
        "fraction_anticorrelated": (
            float(np.mean(correlation_values < 0)) if correlation_values.size else None
        ),
    }
