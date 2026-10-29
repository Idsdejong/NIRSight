"""TS's moving average: low-pass and high-pass parts in one stage, wired as TS wires them.

See spec "TS facts". Each part is ``order`` causal boxcars in series, with a window length TS
derives from the cutoff. The high-pass subtracts its boxcars' output of the stage's input from the
low-pass output (or from the input, without the low-pass).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from fnirs_analyses.processing.base import Method, PipelineContext, Status, TapInfo
from fnirs_analyses.processing.params import check_params, param
from fnirs_analyses.processing.ts.common import SampleGate, check_part, ts_rate

SMALLEST_CUTOFF_HZ = 1e-5
# TS adds and subtracts this offset when it combines the parts; it changes the rounding only.
_OFFSET = 10.0


@dataclass(frozen=True, slots=True)
class MovingAverageParams:
    """TS's moving-average settings: each part on or off, with its order and cutoff.

    The defaults are TS 2.2's default preprocessing: both parts on, order 2, 0.4 and 0.03 Hz.
    """

    low_pass: bool = field(default=True, metadata=param("Low pass"))
    low_pass_order: int = field(
        default=2, metadata=param("Low-pass order", help="Boxcars in series")
    )
    low_pass_hz: float = field(default=0.4, metadata=param("Low-pass cutoff", unit="Hz"))
    high_pass: bool = field(default=True, metadata=param("High pass"))
    high_pass_order: int = field(
        default=2, metadata=param("High-pass order", help="Boxcars in series")
    )
    high_pass_hz: float = field(default=0.03, metadata=param("High-pass cutoff", unit="Hz"))

    def __post_init__(self) -> None:
        check_params(self)
        check_part("low-pass", self.low_pass_order, self.low_pass_hz)
        check_part("high-pass", self.high_pass_order, self.high_pass_hz)
        for label, cutoff_hz in (("low-pass", self.low_pass_hz), ("high-pass", self.high_pass_hz)):
            if cutoff_hz <= SMALLEST_CUTOFF_HZ:
                raise ValueError(
                    f"The {label} cutoff must be above {SMALLEST_CUTOFF_HZ:g} Hz; got {cutoff_hz:g}"
                )


def window_length(cutoff_hz: float, rate_hz: float) -> int:
    """Return TS's boxcar length: ``trunc(√(x² + 0.196196) / x + 0.5)`` with ``x = fc / fs``.

    ``x`` and ``x²`` are float32, as in TS; above ``x = 0.49`` the length is 1.
    """
    x = np.float32(cutoff_hz) / np.float32(rate_hz)
    if x > 0.49:
        return 1
    return int(math.sqrt(float(np.float32(x * x)) + 0.196196) / float(x) + 0.5)


class _Boxcars:
    """``order`` causal boxcars of ``length`` points in series, per column, with zero history.

    Each output is the sum of the newest ``length`` inputs, oldest first, divided by ``length``.
    Each boxcar keeps its last ``length − 1`` inputs, so every sum adds the same numbers in the
    same order however the input is chunked.
    """

    def __init__(self, length: int, order: int, n_columns: int) -> None:
        self.length = length
        self._histories = [np.zeros((length - 1, n_columns)) for _ in range(order)]

    def process(self, values: np.ndarray, columns: np.ndarray) -> np.ndarray:
        """Return the boxcars' output ``(k, len(columns))`` for ``values`` of those columns."""
        current = values
        count = len(values)
        for history in self._histories:
            extended = np.concatenate([history[:, columns], current])
            total = extended[:count].copy()
            for offset in range(1, self.length):
                total += extended[offset : offset + count]
            history[:, columns] = extended[count:]
            current = total / self.length
        return current


class TsMovingAverage:
    """TS's moving average on every column, after TS's baseline.

    ``lp = boxcars_lp(x)`` and ``m = boxcars_hp(x)``, both fed the stage's input ``x``. The output
    is ``(base + 10) − (m + 10)`` with ``base = lp`` (or ``x`` without the low-pass); with the
    low-pass only, it is ``lp``. Rows numbered before the end of TS's baseline are 0 and leave the
    state alone. After that, a non-finite sample gives NaN and leaves its column's state
    unchanged.
    """

    def __init__(
        self, params: MovingAverageParams, inputs: TapInfo, context: PipelineContext
    ) -> None:
        self.output_channels = inputs.channels
        self.output_unit = inputs.unit
        rate_hz = ts_rate(context)
        n_columns = len(inputs.channels)
        self._low = (
            _Boxcars(window_length(params.low_pass_hz, rate_hz), params.low_pass_order, n_columns)
            if params.low_pass
            else None
        )
        self._high = (
            _Boxcars(window_length(params.high_pass_hz, rate_hz), params.high_pass_order, n_columns)
            if params.high_pass
            else None
        )
        self._gate = SampleGate(context)

    def process(self, times: np.ndarray, values: np.ndarray) -> np.ndarray:
        """Return the filtered rows ``(k, n_columns)`` in the input's unit."""
        out = np.zeros(values.shape)
        ready = self._gate.ready(self._gate.take(len(values)))
        if not ready.any():
            return out
        current = values[ready]
        filtered = np.full(current.shape, np.nan)
        finite = np.isfinite(current)
        whole = np.flatnonzero(finite.all(axis=0))
        if len(whole):
            filtered[:, whole] = self._combine(current[:, whole], whole)
        for column in np.flatnonzero(~finite.all(axis=0)):
            rows = finite[:, column]
            if rows.any():
                filtered[rows, column] = self._combine(
                    current[rows][:, [column]], np.array([column])
                )[:, 0]
        out[ready] = filtered
        return out

    def _combine(self, values: np.ndarray, columns: np.ndarray) -> np.ndarray:
        base = values if self._low is None else self._low.process(values, columns)
        if self._high is None:
            return base
        smoothed = self._high.process(values, columns)
        return (base + _OFFSET) - (smoothed + _OFFSET)


def _build(
    params: MovingAverageParams, inputs: TapInfo, context: PipelineContext
) -> TsMovingAverage:
    return TsMovingAverage(params, inputs, context)


def _boxcar_gain(length: int, order: int, phase_steps: np.ndarray) -> np.ndarray:
    """Return ``order`` boxcars' response at ``phase_steps = 2π f / sfreq``."""
    taps = np.arange(length)
    response = np.exp(-1j * np.outer(phase_steps, taps)).sum(axis=1) / length
    return response**order


def _gain(params: MovingAverageParams, context: PipelineContext, freqs: np.ndarray) -> np.ndarray:
    rate_hz = ts_rate(context)
    phase_steps = 2 * np.pi * np.asarray(freqs, dtype=float) / context.sfreq
    gain = np.ones(phase_steps.shape, dtype=complex)
    if params.low_pass:
        gain = _boxcar_gain(
            window_length(params.low_pass_hz, rate_hz), params.low_pass_order, phase_steps
        )
    if params.high_pass:
        gain = gain - _boxcar_gain(
            window_length(params.high_pass_hz, rate_hz), params.high_pass_order, phase_steps
        )
    return gain


METHOD = Method(
    "Turbo-Satori",
    MovingAverageParams,
    _build,
    Status.MATCHES_TS,
    "TS facts: moving average",
    assumed=("a non-finite sample: skipped, as the standard filters do (TS never gets one)",),
    gain=_gain,
)
