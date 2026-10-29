"""What the per-sample methods share: the processing rate, rounding, sample numbers and the
baseline gate.

See spec "Method rules". These methods process one sample at a time: sample 0 is the first one
pushed, and nothing is computed before the baseline window has passed. The output there is 0, not
NaN: the one exception to the NaN rule.
"""

from __future__ import annotations

import math

import numpy as np

from fnirs_analyses.processing.base import PipelineContext


def processing_rate(context: PipelineContext) -> float:
    """Return the rate the per-sample methods count with in Hz, as a float32 in a Python float.

    It is ``processing_sample_rate_hz`` when set, else ``sfreq``.
    """
    rate = (
        context.sfreq
        if context.processing_sample_rate_hz is None
        else context.processing_sample_rate_hz
    )
    return float(np.float32(rate))


def q_round(value: float) -> int:
    """Return Qt's ``qRound``: the nearest whole number, halves away from zero."""
    return int(value + 0.5) if value >= 0 else -int(-value + 0.5)


def baseline_start_index(context: PipelineContext) -> int | None:
    """Return the baseline's first sample, ``trunc(start · rate)``; None without a baseline."""
    if context.baseline is None:
        return None
    return math.trunc(context.baseline.start * processing_rate(context))


def first_ready_index(context: PipelineContext) -> int | None:
    """Return the first sample processed after the baseline, ``qRound(end · rate)``.

    Samples before it are the baseline's; every per-sample stage outputs 0 there. None without a
    baseline, when no sample is ever ready.
    """
    if context.baseline is None:
        return None
    return q_round(context.baseline.end * processing_rate(context))


class SampleGate:
    """Number the pushed samples from 0 and say which have passed the baseline."""

    def __init__(self, context: PipelineContext) -> None:
        self._first_ready = first_ready_index(context)
        self._next = 0

    def take(self, count: int) -> np.ndarray:
        """Return the numbers ``(count,)`` of the next ``count`` samples."""
        numbers = np.arange(self._next, self._next + count)
        self._next += count
        return numbers

    def ready(self, numbers: np.ndarray) -> np.ndarray:
        """Return which of ``numbers (k,)`` have passed the baseline, as booleans ``(k,)``."""
        if self._first_ready is None:
            return np.zeros(numbers.shape, dtype=bool)
        return numbers >= self._first_ready


def check_part(label: str, order: int, cutoff_hz: float) -> None:
    """Raise ``ValueError`` unless a filter part's order is ≥ 1 and its cutoff is finite and > 0."""
    if order < 1:
        raise ValueError(f"The {label} order must be a whole number ≥ 1; got {order}")
    if not 0 < cutoff_hz < math.inf:
        raise ValueError(f"The {label} cutoff must be a number > 0 Hz; got {cutoff_hz:g}")
