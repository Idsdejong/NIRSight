"""Epochs: one condition's trials cut from a signal around its onsets, and their average.

A trial's window runs from ``onset − pre`` to ``onset − pre + full`` and starts at the sample
nearest ``onset − pre``; every trial has the same number of samples, ``round(full · sfreq)``. Each
trial is corrected by its mean over the pre-onset samples, per column. A trial counts once data
cover its window without NaN; a trial whose window isn't covered yet is pending, and the newest
pending one is the live trial, cut up to the newest sample. Markers can arrive late: the onsets
are an input, so a late onset simply adds a trial.

Pure functions of arrays, used by the app's Response views (the ROI is GUI-only state).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

import numpy as np


class Spread(StrEnum):
    """The band around the mean: the trials' SD, the mean's SE, or none."""

    SD = "sd"
    SE = "se"
    NONE = "none"


class Exclusion(StrEnum):
    """Why a trial doesn't count."""

    BEFORE_DATA = "before the first sample"
    MISSING_VALUES = "with missing values"  # NaN in the window, e.g. before the baseline ended


@dataclass(frozen=True, slots=True)
class EpochWindow:
    """The trial window: ``pre_seconds`` before the onset, ``full_seconds`` in total."""

    pre_seconds: float = 10.0
    full_seconds: float = 30.0

    def __post_init__(self) -> None:
        if not (math.isfinite(self.pre_seconds) and self.pre_seconds >= 0):
            raise ValueError(f"The pre-onset window must be ≥ 0 s; got {self.pre_seconds}")
        if not (math.isfinite(self.full_seconds) and self.full_seconds > self.pre_seconds):
            raise ValueError(
                f"The full window ({self.full_seconds} s) must be longer than the pre-onset "
                f"window ({self.pre_seconds} s)"
            )

    def samples(self, sfreq: float) -> tuple[int, int]:
        """Return the pre-onset and the full window in samples at ``sfreq`` Hz."""
        full = max(1, round(self.full_seconds * sfreq))
        return min(round(self.pre_seconds * sfreq), full - 1), full


@dataclass(frozen=True, slots=True, eq=False)
class Epochs:
    """One condition's trials, baseline-corrected; arrays are read-only.

    - ``offsets``: ``(m,)`` s from the onset, the first ``−pre``.
    - ``onsets``: the counted trials' onsets in s, in time order.
    - ``trials``: ``(n_trials, m, n_columns)``, without NaN.
    - ``live``: ``(m, n_columns)``, NaN after the newest sample; None without a live trial.
    - ``live_onset``: the live trial's onset in s, or None.
    - ``pending``: trials whose windows aren't covered yet, the live one included.
    - ``excluded``: ``(onset, reason)`` per trial that will never count.
    """

    offsets: np.ndarray
    onsets: tuple[float, ...]
    trials: np.ndarray
    live: np.ndarray | None
    live_onset: float | None
    pending: int
    excluded: tuple[tuple[float, Exclusion], ...]

    @property
    def n_trials(self) -> int:
        """Return the number of counted trials."""
        return len(self.onsets)


@dataclass(frozen=True, slots=True, eq=False)
class Average:
    """The mean over trials ``(m, n_columns)`` and its band, ``mean ± spread``; arrays are
    read-only. ``spread`` is NaN with fewer than 2 trials, and ``mean`` with none."""

    mean: np.ndarray
    spread: np.ndarray
    n_trials: int

    @property
    def lower(self) -> np.ndarray:
        """Return ``mean − spread``."""
        return _read_only(self.mean - self.spread)

    @property
    def upper(self) -> np.ndarray:
        """Return ``mean + spread``."""
        return _read_only(self.mean + self.spread)


def epochs(
    times: np.ndarray,
    values: np.ndarray,
    onsets: Sequence[float],
    window: EpochWindow,
    sfreq: float,
) -> Epochs:
    """Return the trials of ``values (n, n_columns)`` at ``times (n,)`` around ``onsets`` (s).

    ``sfreq`` (Hz) sets the window's length in samples; ``times`` must increase. The input
    arrays are neither kept nor changed.
    """
    times = np.asarray(times, dtype=np.float64)
    values = np.asarray(values, dtype=np.float64)
    pre, full = window.samples(sfreq)
    n_columns = values.shape[1]
    offsets = _read_only((np.arange(full) - pre) / sfreq)
    counted: list[tuple[float, int]] = []
    pending: list[tuple[float, int]] = []
    excluded: list[tuple[float, Exclusion]] = []
    for onset in sorted(float(onset) for onset in onsets):
        first = _nearest(times, onset - window.pre_seconds, sfreq)
        if first is None:
            excluded.append((onset, Exclusion.BEFORE_DATA))
        elif first + full > len(times):
            pending.append((onset, first))
        elif not np.isfinite(values[first : first + full]).all():
            excluded.append((onset, Exclusion.MISSING_VALUES))
        else:
            counted.append((onset, first))
    starts = np.array([first for _, first in counted], dtype=np.intp)
    trials = values[starts[:, None] + np.arange(full)] if len(starts) else np.empty((0, full, 0))
    trials = _corrected(trials.reshape(len(starts), full, n_columns), pre)
    live, live_onset = None, None
    if pending:
        live_onset, first = pending[-1]
        live = _live(values[first:], full, pre, n_columns)
        if live is None:
            live_onset = None
    return Epochs(
        offsets,
        tuple(onset for onset, _ in counted),
        _read_only(trials),
        live,
        live_onset,
        len(pending),
        tuple(excluded),
    )


def pooled(epochs: Epochs, groups: Sequence[Sequence[int]]) -> Epochs:
    """Return ``epochs`` with one column per group: the mean of the group's columns.

    An empty group gives a NaN column. Pooling after the baseline correction equals correcting the
    pooled signal, since both are means.
    """
    return Epochs(
        epochs.offsets,
        epochs.onsets,
        _read_only(_pool(epochs.trials, groups)),
        None if epochs.live is None else _read_only(_pool(epochs.live[None], groups)[0]),
        epochs.live_onset,
        epochs.pending,
        epochs.excluded,
    )


def average(epochs: Epochs, spread: Spread) -> Average:
    """Return the mean over the counted trials with the SD (ddof 1), the SE (SD / √n) or zero
    (``Spread.NONE``) as its spread."""
    trials = epochs.trials
    n = len(trials)
    shape = trials.shape[1:]
    if n == 0:
        nan = np.full(shape, np.nan)
        return Average(_read_only(nan), _read_only(nan.copy()), 0)
    mean = trials.mean(axis=0)
    if spread is Spread.NONE:
        width = np.zeros(shape)
    elif n < 2:
        width = np.full(shape, np.nan)
    else:
        width = trials.std(axis=0, ddof=1)
        if spread is Spread.SE:
            width = width / math.sqrt(n)
    return Average(_read_only(mean), _read_only(width), n)


def _nearest(times: np.ndarray, time: float, sfreq: float) -> int | None:
    """Return the index of the sample nearest ``time``; None when ``time`` is more than half a
    sample before the first one."""
    if len(times) == 0 or time < times[0] - 0.5 / sfreq:
        return None
    index = int(np.searchsorted(times, time))
    if index == len(times) or (index > 0 and time - times[index - 1] <= times[index] - time):
        index -= 1
    return index


def _corrected(trials: np.ndarray, pre: int) -> np.ndarray:
    """Return ``trials (k, m, c)`` minus each trial's mean over its first ``pre`` samples."""
    if pre == 0:
        return trials.copy()
    return trials - trials[:, :pre].mean(axis=1, keepdims=True)


def _live(values: np.ndarray, full: int, pre: int, n_columns: int) -> np.ndarray | None:
    """Return the live trial from its first sample on, NaN-padded to ``full`` samples; None when
    its pre-onset samples aren't all there and finite."""
    if len(values) < pre or not np.isfinite(values[:pre]).all():
        return None
    trial = np.full((1, full, n_columns), np.nan)
    trial[0, : len(values)] = values
    return _read_only(_corrected(trial, pre)[0])


def _pool(trials: np.ndarray, groups: Sequence[Sequence[int]]) -> np.ndarray:
    """Return ``trials (k, m, c)`` pooled to ``(k, m, len(groups))``."""
    columns = [
        trials[:, :, list(group)].mean(axis=2) if len(group) else np.full(trials.shape[:2], np.nan)
        for group in groups
    ]
    if not columns:
        return np.empty((*trials.shape[:2], 0))
    return np.stack(columns, axis=2)


def _read_only(array: np.ndarray) -> np.ndarray:
    array.flags.writeable = False
    return array
