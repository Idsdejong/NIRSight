"""The trial-averaged signal per class and channel around onset, from the processed signal.

Used to check onset alignment and for response figures. Each trial's samples are interpolated onto
one grid of times since onset, since a marker falls between samples. NaN means "no value": before
the baseline's end, beyond the recording, and for the pairs the run's flags call bad, as in a
model's input.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from fnirs_analyses.analysis.quality import Flag
from fnirs_analyses.classify.model import NO_CLASS, Classes
from fnirs_analyses.core.channels import ChannelInfo
from fnirs_analyses.processing.pipeline import Tap
from fnirs_analyses.session.preparation import PreparedRun
from fnirs_analyses.session.view_pipeline import ViewPipeline

AVERAGE_START_SECONDS = -5.0
AVERAGE_STOP_SECONDS = 20.0


@dataclass(frozen=True, slots=True, eq=False)
class TrialAverage:
    """A run's signal averaged over each class's trials.

    - ``times_seconds``: ``(m,)``, since onset.
    - ``classes``: the class names, in the order of the arrays.
    - ``channels``: the tap's channels, in the order of the arrays.
    - ``mean``: ``(m, k, c)``, in the tap's unit; NaN where no trial has a value.
    - ``n_trials``: ``(m, k)``, the trials with a value for some channel at that time.
    - ``unit``: the tap's unit.
    """

    times_seconds: np.ndarray
    classes: tuple[str, ...]
    channels: tuple[ChannelInfo, ...]
    mean: np.ndarray
    n_trials: np.ndarray
    unit: str


def trial_average(
    prepared: PreparedRun,
    signal: ViewPipeline,
    classes: Classes,
    tap: Tap = "filtered",
    *,
    start_seconds: float = AVERAGE_START_SECONDS,
    stop_seconds: float = AVERAGE_STOP_SECONDS,
) -> TrialAverage:
    """Return the processed ``signal`` of ``prepared`` averaged per class and channel of ``tap``.

    A trial is a marker whose name is in a class. The grid runs from ``start_seconds`` to
    ``stop_seconds`` at the recording's sample period.
    """
    info = signal.pipeline.tap(tap)
    history = signal.history(tap)
    period = 1.0 / prepared.recording.sfreq
    times = start_seconds + np.arange(round((stop_seconds - start_seconds) / period) + 1) * period
    values = _without_bad_pairs(history.values, info.channels, prepared)
    n_classes, n_channels = len(classes), len(info.channels)
    totals = np.zeros((len(times), n_classes, n_channels))
    counts = np.zeros((len(times), n_classes, n_channels), dtype=np.int64)
    n_trials = np.zeros((len(times), n_classes), dtype=np.int64)
    for marker in prepared.translated_markers:
        index = classes.index_of(marker.value)
        if index == NO_CLASS:
            continue
        trial = _interpolate(history.times, values, marker.time + times)
        known = np.isfinite(trial)
        totals[:, index] += np.where(known, trial, 0.0)
        counts[:, index] += known
        n_trials[:, index] += known.any(axis=1)
    mean = np.full(totals.shape, np.nan)
    present = counts > 0
    mean[present] = totals[present] / counts[present]
    return TrialAverage(times, classes.names, info.channels, mean, n_trials, info.unit)


def _without_bad_pairs(
    values: np.ndarray, channels: Sequence[ChannelInfo], prepared: PreparedRun
) -> np.ndarray:
    """Return ``values`` with the columns of the pairs flagged bad as NaN."""
    if prepared.flags is None:
        return values
    bad = set(prepared.flags.pairs_with(Flag.BAD))
    mask = np.array([channel.pair in bad for channel in channels], dtype=bool)
    if not mask.any():
        return values
    cleared = values.copy()
    cleared[:, mask] = np.nan
    return cleared


def _interpolate(times: np.ndarray, values: np.ndarray, moments: np.ndarray) -> np.ndarray:
    """Return ``values (n, c)`` linearly interpolated at ``moments (m,)``; NaN outside ``times``
    and next to a NaN sample."""
    after = np.searchsorted(times, moments, side="left")
    inside = (after > 0) & (after < len(times)) | (moments == times[0])
    result = np.full((len(moments), values.shape[1]), np.nan)
    exact_first = moments == times[0]
    result[exact_first] = values[0]
    between = inside & ~exact_first
    upper = after[between]
    lower = upper - 1
    weight = (moments[between] - times[lower]) / (times[upper] - times[lower])
    result[between] = values[lower] * (1 - weight[:, None]) + values[upper] * weight[:, None]
    return result
