"""The GLM's design matrix: one predictor per condition, then the confounds.

A condition's predictor is its boxcar (1 inside its blocks, from ``core.events.blocks``)
convolved causally with the HRF. The confounds are a constant, a linear trend and high-pass
sine/cosine pairs. The trend and the sines are defined over the expected run length from the first
sample, so a column's values never change as data arrive. Samples are taken as evenly spaced at
``sfreq``.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from fnirs_analyses.analysis.response.settings import ResponseSettings
from fnirs_analyses.core.events import Block


@dataclass(frozen=True, slots=True, eq=False)
class Design:
    """A design matrix ``(n, k)`` (read-only) and a name per column; the first
    ``len(conditions)`` columns are the conditions' predictors, in that order."""

    matrix: np.ndarray
    names: tuple[str, ...]
    conditions: tuple[str, ...]


def boxcar(times: np.ndarray, blocks: Sequence[Block]) -> np.ndarray:
    """Return ``(n,)``: 1 at times inside one of ``blocks`` (``start ≤ t < end``, an open block
    to the end), else 0."""
    column = np.zeros(len(times))
    for block in blocks:
        end = math.inf if block.end is None else block.end
        column[(times >= block.start) & (times < end)] = 1.0
    return column


def condition_predictor(
    times: np.ndarray, blocks: Sequence[Block], kernel: np.ndarray
) -> np.ndarray:
    """Return the boxcar of ``blocks`` convolved with ``kernel``, cut to ``(n,)``."""
    return np.convolve(boxcar(times, blocks), kernel)[: len(times)]


def confounds(
    times: np.ndarray, start: float, settings: ResponseSettings
) -> tuple[np.ndarray, tuple[str, ...]]:
    """Return the confound columns ``(n, m)`` and their names: ``constant``, then ``linear``,
    then ``sin 1``, ``cos 1``, … as the settings ask, with time from ``start`` in s."""
    elapsed = (np.asarray(times) - start) / settings.expected_run_seconds
    columns = [np.ones(len(elapsed))]
    names = ["constant"]
    if settings.linear:
        columns.append(elapsed)
        names.append("linear")
    if settings.high_pass:
        for cycles in range(1, high_pass_cycles(settings) + 1):
            angle = 2 * np.pi * cycles * elapsed
            columns += [np.sin(angle), np.cos(angle)]
            names += [f"sin {cycles}", f"cos {cycles}"]
    return np.column_stack(columns), tuple(names)


def high_pass_cycles(settings: ResponseSettings) -> int:
    """Return how many sine/cosine pairs the high-pass set has: ⌊cutoff · run length⌋."""
    return math.floor(settings.high_pass_cutoff_hz * settings.expected_run_seconds + 1e-9)


def design(
    times: np.ndarray,
    blocks: Mapping[str, Sequence[Block]],
    kernel: np.ndarray,
    settings: ResponseSettings,
) -> Design:
    """Return the design over ``times (n,)``: a predictor per condition in ``blocks`` (a value's
    blocks, in order) that is non-zero somewhere, then the confounds."""
    times = np.asarray(times, dtype=np.float64)
    predictors, used = [], []
    for value, condition_blocks in blocks.items():
        column = condition_predictor(times, condition_blocks, kernel)
        if np.any(column != 0):
            predictors.append(column)
            used.append(value)
    start = float(times[0]) if len(times) else 0.0
    extra, names = confounds(times, start, settings)
    matrix = np.column_stack([*predictors, extra]) if predictors else extra
    matrix.flags.writeable = False
    return Design(matrix, (*used, *names), tuple(used))
