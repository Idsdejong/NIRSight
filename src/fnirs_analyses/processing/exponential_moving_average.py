"""The exponential moving average (EMA): low-pass and high-pass parts in one stage.

See docs/program/methods.md. Each part is ``order`` first-order smoothing stages in series, with a
weight ``α`` derived from the cutoff. Wired as the moving average: the high-pass subtracts its
stages' output of the stage's input from the low-pass output (or from the input, without the
low-pass).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from scipy.signal import lfilter

from fnirs_analyses.processing.base import Method, PipelineContext, Status, TapInfo
from fnirs_analyses.processing.params import check_params, param
from fnirs_analyses.processing.per_sample import (
    SampleGate,
    check_part,
    filter_after_baseline,
    processing_rate,
)

# Added and subtracted when the parts are combined; it changes the rounding only.
_OFFSET = 100.0


@dataclass(frozen=True, slots=True)
class ExponentialMovingAverageParams:
    """Each part on or off, with its order and cutoff.

    The defaults: both parts off, order 2, 0.4 and 0.03 Hz.
    """

    low_pass: bool = field(default=False, metadata=param("Low pass"))
    low_pass_order: int = field(
        default=2, metadata=param("Low-pass order", help="Smoothing stages in series")
    )
    low_pass_hz: float = field(default=0.4, metadata=param("Low-pass cutoff", unit="Hz"))
    high_pass: bool = field(default=False, metadata=param("High pass"))
    high_pass_order: int = field(
        default=2, metadata=param("High-pass order", help="Smoothing stages in series")
    )
    high_pass_hz: float = field(default=0.03, metadata=param("High-pass cutoff", unit="Hz"))

    def __post_init__(self) -> None:
        check_params(self)
        check_part("low-pass", self.low_pass_order, self.low_pass_hz)
        check_part("high-pass", self.high_pass_order, self.high_pass_hz)


def smoothing_weight(cutoff_hz: float, rate_hz: float) -> float:
    """Return ``α = T / (1 / ((fc + fc) · π) + T)`` with ``T = 1 / rate``, clamped to [0, 1].

    ``fc`` is the cutoff as a float32, as the setting is stored.
    """
    cutoff = float(np.float32(cutoff_hz))
    period = 1.0 / rate_hz
    return min(max(period / (1.0 / ((cutoff + cutoff) * math.pi) + period), 0.0), 1.0)


class _Smoothing:
    """``order`` first-order smoothing stages in series, per column.

    A stage's first sample sets its state to its input; after that ``state = (1 − α) · state +
    α · x``, and the output is the state. Each column keeps ``(1 − α) · state`` per stage, which
    ``lfilter`` takes as its initial condition, so the chunking never changes the output.
    """

    def __init__(self, weight: float, order: int, n_columns: int) -> None:
        self._numerator = [weight]
        self._denominator = [1.0, -(1.0 - weight)]
        self._decay = 1.0 - weight
        self._carried = np.zeros((order, n_columns))
        self._started = np.zeros(n_columns, dtype=bool)

    def process(self, values: np.ndarray, columns: np.ndarray) -> np.ndarray:
        """Return the stages' output ``(k, len(columns))`` for ``values`` of those columns."""
        current = values
        if len(values) == 0:
            return current
        new = ~self._started[columns]
        for carried in self._carried:
            current = self._stage(carried, current, columns, new)
        self._started[columns] = True
        return current

    def _stage(
        self, carried: np.ndarray, values: np.ndarray, columns: np.ndarray, new: np.ndarray
    ) -> np.ndarray:
        out = np.empty(values.shape)
        if new.any():
            # The first sample is the state itself; the filter runs on from there.
            out[0, new] = values[0, new]
            carried[columns[new]] = self._decay * values[0, new]
            if len(values) > 1:
                out[1:, new] = self._filter(carried, values[1:, new], columns[new])
        if (~new).any():
            out[:, ~new] = self._filter(carried, values[:, ~new], columns[~new])
        return out

    def _filter(self, carried: np.ndarray, values: np.ndarray, columns: np.ndarray) -> np.ndarray:
        out, final = lfilter(
            self._numerator, self._denominator, values, axis=0, zi=carried[columns][None, :]
        )
        carried[columns] = final[0]
        return out


class ExponentialMovingAverage:
    """The EMA on every column, after the baseline.

    ``lp = smoothing_lp(x)`` and ``m = smoothing_hp(x)``, both fed the stage's input ``x``. The
    output is ``(base + 100) − (m + 100)`` with ``base = lp`` (or ``x`` without the low-pass); with
    the low-pass only, it is ``lp``. Rows numbered before the end of the baseline are 0 and leave
    the state alone; each stage starts at its column's first sample after that. A non-finite
    sample gives NaN and leaves its column's state unchanged.
    """

    def __init__(
        self, params: ExponentialMovingAverageParams, inputs: TapInfo, context: PipelineContext
    ) -> None:
        self.output_channels = inputs.channels
        self.output_unit = inputs.unit
        rate_hz = processing_rate(context)
        n_columns = len(inputs.channels)
        self._low = (
            _Smoothing(
                smoothing_weight(params.low_pass_hz, rate_hz), params.low_pass_order, n_columns
            )
            if params.low_pass
            else None
        )
        self._high = (
            _Smoothing(
                smoothing_weight(params.high_pass_hz, rate_hz), params.high_pass_order, n_columns
            )
            if params.high_pass
            else None
        )
        self._gate = SampleGate(context)

    def process(self, times: np.ndarray, values: np.ndarray) -> np.ndarray:
        """Return the filtered rows ``(k, n_columns)`` in the input's unit."""
        return filter_after_baseline(self._gate, values, self._combine)

    def _combine(self, values: np.ndarray, columns: np.ndarray, numbers: np.ndarray) -> np.ndarray:
        base = values if self._low is None else self._low.process(values, columns)
        if self._high is None:
            return base
        smoothed = self._high.process(values, columns)
        return (base + _OFFSET) - (smoothed + _OFFSET)


def _build(
    params: ExponentialMovingAverageParams, inputs: TapInfo, context: PipelineContext
) -> ExponentialMovingAverage:
    return ExponentialMovingAverage(params, inputs, context)


def _smoothing_gain(weight: float, order: int, phase_steps: np.ndarray) -> np.ndarray:
    """Return ``order`` smoothing stages' response at ``phase_steps = 2π f / sfreq``."""
    return (weight / (1.0 - (1.0 - weight) * np.exp(-1j * phase_steps))) ** order


def _gain(
    params: ExponentialMovingAverageParams, context: PipelineContext, freqs: np.ndarray
) -> np.ndarray:
    rate_hz = processing_rate(context)
    phase_steps = 2 * np.pi * np.asarray(freqs, dtype=float) / context.sfreq
    gain = np.ones(phase_steps.shape, dtype=complex)
    if params.low_pass:
        gain = _smoothing_gain(
            smoothing_weight(params.low_pass_hz, rate_hz), params.low_pass_order, phase_steps
        )
    if params.high_pass:
        gain = gain - _smoothing_gain(
            smoothing_weight(params.high_pass_hz, rate_hz), params.high_pass_order, phase_steps
        )
    return gain


METHOD = Method(
    "Standard",
    ExponentialMovingAverageParams,
    _build,
    Status.VERIFIED,
    "docs/program/methods.md: EMA",
    assumed=("a non-finite sample: skipped, as the other filters do",),
    gain=_gain,
)
