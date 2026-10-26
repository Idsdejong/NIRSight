"""Exploratory and result visualizations for offline experiments."""

from __future__ import annotations

from collections.abc import Sequence

import matplotlib.pyplot as plt
import numpy as np

from .config import FINGER_NAMES


def plot_raw_signals(
    raw,
    *,
    channels: Sequence[str] | None = None,
    start: float = 0.0,
    duration: float = 60.0,
):
    """Plot a readable selection of raw concentration channels."""

    if channels is None:
        channels = raw.ch_names[: min(6, len(raw.ch_names))]
    picks = [raw.ch_names.index(channel) for channel in channels]
    start_sample, stop_sample = raw.time_as_index([start, min(start + duration, raw.times[-1])])
    values, times = raw[picks, start_sample : stop_sample + 1]
    scale = np.nanmax(np.abs(values))
    offsets = np.arange(len(picks))[::-1] * (scale * 2.5 if scale > 0 else 1.0)

    figure, axis = plt.subplots(figsize=(12, max(4, len(picks) * 0.7)))
    for index, (channel, offset) in enumerate(zip(channels, offsets, strict=True)):
        axis.plot(times, values[index] + offset, linewidth=1, label=channel)
    axis.set_yticks(offsets, labels=list(channels))
    axis.set_xlabel("Time (s)")
    axis.set_title("Filtered fNIRS concentration signals")
    axis.grid(alpha=0.2)
    figure.tight_layout()
    return figure, axis


def _as_epoch_arrays(data, labels=None, ch_names=None):
    if hasattr(data, "events") and hasattr(data, "get_data"):
        from .preprocessing import epochs_to_array

        return epochs_to_array(data)
    array = np.asarray(data)
    if labels is None or ch_names is None:
        raise ValueError("labels and ch_names are required when data is an array")
    return array, np.asarray(labels), list(ch_names)


def _chromophore_indices(ch_names: Sequence[str], chromophore: str) -> list[int]:
    suffix = f" {chromophore.lower()}"
    return [index for index, name in enumerate(ch_names) if name.lower().endswith(suffix)]


def plot_event_averaged_response(
    data,
    labels: np.ndarray | None = None,
    ch_names: Sequence[str] | None = None,
    *,
    finger: int = 0,
    sfreq: float = 3.90625,
):
    """Plot spatially averaged HbO and HbR responses for one finger."""

    array, y, names = _as_epoch_arrays(data, labels, ch_names)
    selected = array[y == finger]
    if not len(selected):
        raise ValueError(f"No epochs found for finger label {finger}")
    times = np.arange(array.shape[-1]) / sfreq
    figure, axis = plt.subplots(figsize=(8, 5))
    for chromophore, color in (("hbo", "#d62728"), ("hbr", "#1f77b4")):
        indices = _chromophore_indices(names, chromophore)
        if indices:
            response = selected[:, indices, :].mean(axis=(0, 1))
            axis.plot(times, response, color=color, linewidth=2, label=chromophore.upper())
    axis.axhline(0, color="black", linewidth=0.7, alpha=0.5)
    axis.set(xlabel="Time after cue (s)", ylabel="Concentration change", title=FINGER_NAMES[finger])
    axis.legend()
    axis.grid(alpha=0.2)
    figure.tight_layout()
    return figure, axis


def plot_all_finger_averages(
    data,
    labels: np.ndarray | None = None,
    ch_names: Sequence[str] | None = None,
    *,
    sfreq: float = 3.90625,
):
    """Overlay the five task averages separately for HbO and HbR."""

    array, y, names = _as_epoch_arrays(data, labels, ch_names)
    times = np.arange(array.shape[-1]) / sfreq
    figure, axes = plt.subplots(1, 2, figsize=(13, 5), sharex=True)
    for axis, chromophore in zip(axes, ("hbo", "hbr"), strict=True):
        indices = _chromophore_indices(names, chromophore)
        for finger, finger_name in enumerate(FINGER_NAMES):
            selected = array[y == finger]
            if len(selected) and indices:
                axis.plot(times, selected[:, indices, :].mean(axis=(0, 1)), label=finger_name)
        axis.set_title(chromophore.upper())
        axis.set_xlabel("Time after cue (s)")
        axis.grid(alpha=0.2)
    axes[0].set_ylabel("Concentration change")
    axes[1].legend(loc="best")
    figure.suptitle("Event-averaged finger responses")
    figure.tight_layout()
    return figure, axes


def plot_confusion_matrix(
    matrix: np.ndarray,
    *,
    class_names: Sequence[str] = FINGER_NAMES,
    normalize: bool = False,
    title: str = "Confusion matrix",
):
    """Plot a count or row-normalized confusion matrix."""

    import seaborn as sns

    values = np.asarray(matrix)
    display = values
    annotation_format = "d"
    if normalize:
        float_values = values.astype(float)
        display = np.divide(
            float_values,
            float_values.sum(axis=1, keepdims=True),
            out=np.zeros_like(float_values),
            where=float_values.sum(axis=1, keepdims=True) > 0,
        )
        annotation_format = ".2f"
    figure, axis = plt.subplots(figsize=(7, 6))
    sns.heatmap(
        display,
        annot=True,
        fmt=annotation_format,
        cmap="Blues",
        xticklabels=class_names,
        yticklabels=class_names,
        ax=axis,
    )
    axis.set(xlabel="Predicted", ylabel="True", title=title)
    figure.tight_layout()
    return figure, axis


def plot_cv_results(result):
    """Plot accuracy and macro-F1 for each subject-level fold."""

    folds = [fold.fold for fold in result.folds]
    x = np.arange(len(folds))
    figure, axis = plt.subplots(figsize=(8, 5))
    axis.plot(x, [fold.accuracy for fold in result.folds], marker="o", label="Accuracy")
    axis.plot(x, [fold.f1 for fold in result.folds], marker="s", label="Macro F1")
    axis.axhline(0.2, linestyle="--", color="gray", label="Chance")
    axis.set(xticks=x, xticklabels=folds, xlabel="Fold", ylabel="Score", ylim=(0, 1))
    axis.set_title(f"{result.model_name}: subject-level cross-validation")
    axis.legend()
    axis.grid(alpha=0.2)
    figure.tight_layout()
    return figure, axis


def plot_model_comparison(results):
    """Compare CV mean accuracy with separately marked S25 accuracy."""

    names = [result.model_name for result in results]
    x = np.arange(len(names))
    width = 0.36
    cv_scores = [result.mean_accuracy for result in results]
    cv_errors = [result.std_accuracy for result in results]
    s25_scores = [
        result.s25_result.accuracy if result.s25_result is not None else np.nan
        for result in results
    ]
    figure, axis = plt.subplots(figsize=(9, 5))
    axis.bar(x - width / 2, cv_scores, width, yerr=cv_errors, capsize=4, label="S01-S24 CV")
    axis.bar(x + width / 2, s25_scores, width, label="S25 OOD")
    axis.axhline(0.2, linestyle="--", color="gray", label="Chance")
    axis.set(xticks=x, xticklabels=names, ylabel="Accuracy", ylim=(0, 1))
    axis.set_title("Model comparison")
    axis.legend()
    figure.tight_layout()
    return figure, axis


def plot_feature_importance(
    importance: np.ndarray,
    names: Sequence[str],
    *,
    top_n: int = 20,
):
    """Plot the strongest XGBoost feature importances."""

    values = np.asarray(importance)
    if len(values) != len(names):
        raise ValueError("importance and names must have equal length")
    top_n = min(top_n, len(values))
    selected = np.argsort(values)[-top_n:]
    figure, axis = plt.subplots(figsize=(10, max(5, top_n * 0.3)))
    axis.barh(np.arange(top_n), values[selected])
    axis.set_yticks(np.arange(top_n), labels=[names[index] for index in selected])
    axis.set(xlabel="Importance", title=f"Top {top_n} features")
    figure.tight_layout()
    return figure, axis
