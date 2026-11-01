"""Butterworth filters ported from DSPFilters: low-pass, high-pass and band-pass parts in one
stage.

See docs/program/methods.md. Two methods share the parameters and differ only in the band-pass:
``ts_implementation`` computes it as Turbo-Satori 2.2.2 (TS) does, ``dspfilters`` as DSPFilters
designs it. The parts run in series (low-pass, then high-pass, then band-pass), each a cascade of
second-order sections in Direct Form II with zero initial state, designed at the processing rate.

The design is a port of DSPFilters, "A Collection of Useful C++ Classes for Digital Signal
Processing" by Vinnie Falco (https://github.com/vinniefalco/DSPFilters): ``Butterworth.cpp``
(``AnalogLowPass::design``), ``PoleFilter.cpp`` (the low-pass, high-pass and band-pass
transforms), ``Cascade.cpp`` (``setLayout``, ``response``) and ``Biquad.cpp`` (``setOnePole``,
``setTwoPole``). Its licence:

    License: MIT License (http://www.opensource.org/licenses/mit-license.php)
    Copyright (c) 2009 by Vinnie Falco

    Permission is hereby granted, free of charge, to any person obtaining a copy of this software
    and associated documentation files (the "Software"), to deal in the Software without
    restriction, including without limitation the rights to use, copy, modify, merge, publish,
    distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the
    Software is furnished to do so, subject to the following conditions:

    The above copyright notice and this permission notice shall be included in all copies or
    substantial portions of the Software.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING
    BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
    NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM,
    DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
    OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
"""

from __future__ import annotations

import cmath
import math
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
from scipy.signal import lfilter, sosfreqz

from fnirs_analyses.processing.base import (
    Method,
    PipelineContext,
    StageUnavailable,
    Status,
    TapInfo,
)
from fnirs_analyses.processing.params import check_params, param
from fnirs_analyses.processing.per_sample import (
    SampleGate,
    check_part,
    filter_after_baseline,
    processing_rate,
)

_INFINITY = None  # an analog zero at infinity, as DSPFilters' infinity()


@dataclass(frozen=True, slots=True)
class ButterworthParams:
    """Each part on or off, with its order and band.

    The defaults (TS's): every part off, order 2; low-pass 0.2 Hz, high-pass 0.01 Hz, band-pass
    centre and bandwidth 0.001 Hz.
    """

    low_pass: bool = field(default=False, metadata=param("Low pass"))
    low_pass_order: int = field(default=2, metadata=param("Low-pass order", help="Poles"))
    low_pass_hz: float = field(default=0.2, metadata=param("Low-pass cutoff", unit="Hz"))
    high_pass: bool = field(default=False, metadata=param("High pass"))
    high_pass_order: int = field(default=2, metadata=param("High-pass order", help="Poles"))
    high_pass_hz: float = field(default=0.01, metadata=param("High-pass cutoff", unit="Hz"))
    band_pass: bool = field(default=False, metadata=param("Band pass"))
    band_pass_order: int = field(
        default=2, metadata=param("Band-pass order", help="Poles of the low-pass prototype")
    )
    band_pass_center_hz: float = field(default=0.001, metadata=param("Band-pass centre", unit="Hz"))
    band_pass_bandwidth_hz: float = field(
        default=0.001, metadata=param("Band-pass bandwidth", unit="Hz")
    )

    def __post_init__(self) -> None:
        check_params(self)
        check_part("low-pass", self.low_pass_order, self.low_pass_hz)
        check_part("high-pass", self.high_pass_order, self.high_pass_hz)
        check_part("band-pass", self.band_pass_order, self.band_pass_center_hz)
        if not 0 < self.band_pass_bandwidth_hz < math.inf:
            raise ValueError(
                f"The band-pass bandwidth must be a number > 0 Hz; got "
                f"{self.band_pass_bandwidth_hz:g}"
            )


# design -----------------------------------------------------------------------------------------


def _analog_low_pass(order: int) -> tuple[list[complex], bool]:
    """Return the analog prototype's upper pole of each conjugate pair, and whether it has the
    real pole −1 (an odd order); every zero is at infinity, the gain 1 at 0 rad/s."""
    poles_per_pair = 2 * order
    pairs = [
        cmath.rect(1.0, math.pi / 2 + (2 * i + 1) * math.pi / poles_per_pair)
        for i in range(order // 2)
    ]
    return pairs, bool(order & 1)


def _two_pole(pole: complex, zero: complex, pole2: complex, zero2: complex) -> np.ndarray:
    """Return ``setTwoPole``'s section ``[b0, b1, b2, 1, a1, a2]``."""
    if pole.imag != 0:
        a1, a2 = -2 * pole.real, pole.real * pole.real + pole.imag * pole.imag
    else:
        a1, a2 = -(pole.real + pole2.real), pole.real * pole2.real
    if zero.imag != 0:
        b1, b2 = -2 * zero.real, zero.real * zero.real + zero.imag * zero.imag
    else:
        b1, b2 = -(zero.real + zero2.real), zero.real * zero2.real
    return np.array([1.0, b1, b2, 1.0, a1, a2])


def _conjugate_pair(pole: complex, zero: complex) -> np.ndarray:
    return _two_pole(pole, zero, pole.conjugate(), zero.conjugate())


def _one_pole(pole: complex, zero: complex) -> np.ndarray:
    """Return ``setOnePole``'s section: numerator ``−zero + z⁻¹``, as DSPFilters writes it.

    For a high-pass zero at +1 that is ``−(1 − z⁻¹)``: the section inverts the sign, and the gain
    normalisation fixes only the magnitude.
    """
    return np.array([-zero.real, 1.0, 0.0, 1.0, -pole.real, 0.0])


def _response(sections: list[np.ndarray], normalized_frequency: float) -> complex:
    """Return ``Cascade::response``: the sections' response at ``normalized_frequency``
    (cycles per sample)."""
    w = 2 * math.pi * normalized_frequency
    delay = cmath.rect(1.0, -w)
    delay_twice = cmath.rect(1.0, -2 * w)
    top = complex(1)
    bottom = complex(1)
    for b0, b1, b2, _, a1, a2 in sections:
        top *= complex(b0) + b1 * delay + b2 * delay_twice
        bottom *= complex(1) + a1 * delay + a2 * delay_twice
    return top / bottom


def _normalised(sections: list[np.ndarray], normal_w: float) -> list[np.ndarray]:
    """Return ``sections`` with the first one's numerator scaled to gain 1 at ``normal_w``
    (radians per sample), as ``Cascade::setLayout`` does."""
    scale = 1.0 / abs(_response(sections, normal_w / (2 * math.pi)))
    first = sections[0].copy()
    first[:3] *= scale
    return [first, *sections[1:]]


def low_pass_sections(order: int, cutoff: float) -> np.ndarray:
    """Return DSPFilters' Butterworth low-pass ``(n_sections, 6)`` for ``cutoff`` in cycles per
    sample."""
    prewarp = math.tan(math.pi * cutoff)

    def transform(c: complex | None) -> complex:
        if c is _INFINITY:
            return complex(-1, 0)
        c = prewarp * c
        return (1.0 + c) / (1.0 - c)

    return np.array(_normalised(_layout(order, transform), 0.0))


def high_pass_sections(order: int, cutoff: float) -> np.ndarray:
    """Return DSPFilters' Butterworth high-pass ``(n_sections, 6)`` for ``cutoff`` in cycles per
    sample; an odd order inverts the sign (``_one_pole``)."""
    prewarp = 1.0 / math.tan(math.pi * cutoff)

    def transform(c: complex | None) -> complex:
        if c is _INFINITY:
            return complex(1, 0)
        c = prewarp * c
        return -(1.0 + c) / (1.0 - c)

    return np.array(_normalised(_layout(order, transform), math.pi))


def _layout(order: int, transform: Callable[[complex | None], complex]) -> list[np.ndarray]:
    """Return the low-pass or high-pass sections of the analog prototype's poles, mapped by
    ``transform``; zeros at infinity map to its zero."""
    pairs, single = _analog_low_pass(order)
    sections = [_conjugate_pair(transform(pole), transform(_INFINITY)) for pole in pairs]
    if single:
        sections.append(_one_pole(transform(complex(-1, 0)), transform(_INFINITY)))
    return sections


def band_pass_sections(order: int, center: float, bandwidth: float, *, ts_form: bool) -> np.ndarray:
    """Return a Butterworth band-pass ``(n_sections, 6)`` for ``center`` and ``bandwidth`` in
    cycles per sample.

    Without ``ts_form``, DSPFilters' design: each analog pole pair gives a section with zeros at
    −1 and one with zeros at +1. With ``ts_form``, TS's: the gain comes from that design, but the
    second section of each pair has its poles as zeros too, so it passes its input unchanged and
    is left out here.
    """
    sections, normal_w = _band_pass_layout(order, center, bandwidth)
    sections = _normalised(sections, normal_w)
    if ts_form:
        n_pairs = order // 2
        sections = sections[0 : 2 * n_pairs : 2] + sections[2 * n_pairs :]
    return np.array(sections)


def _band_pass_layout(
    order: int, center: float, bandwidth: float
) -> tuple[list[np.ndarray], float]:
    """Return ``BandPassTransform``'s sections and normal frequency in radians per sample."""
    width = 2 * math.pi * bandwidth
    low = 2 * math.pi * center - (width / 2)
    high = low + width
    # DSPFilters keeps the edges inside (0, π) this way.
    low = max(low, 1e-8)
    high = min(high, math.pi - 1e-8)
    a = math.cos((high + low) * 0.5) / math.cos((high - low) * 0.5)
    b = 1 / math.tan((high - low) * 0.5)
    a2, b2 = a * a, b * b
    ab_2 = 2 * (a * b)

    def transform(c: complex | None) -> tuple[complex, complex]:
        if c is _INFINITY:
            return complex(-1, 0), complex(1, 0)
        c = (1.0 + c) / (1.0 - c)
        v = complex(0) + 4 * (b2 * (a2 - 1) + 1) * c
        v += 8 * (b2 * (a2 - 1) - 1)
        v *= c
        v += 4 * (b2 * (a2 - 1) + 1)
        v = cmath.sqrt(v)
        u = -v + ab_2 * c
        u += ab_2
        v = v + ab_2 * c
        v += ab_2
        d = (complex(0) + 2 * (b - 1) * c) + 2 * (1 + b)
        return u / d, v / d

    pairs, single = _analog_low_pass(order)
    sections = []
    zeros = transform(_INFINITY)
    for pole in pairs:
        first, second = transform(pole)
        sections.append(_conjugate_pair(first, zeros[0]))
        sections.append(_conjugate_pair(second, zeros[1]))
    if single:
        first, second = transform(complex(-1, 0))
        sections.append(_two_pole(first, zeros[0], second, zeros[1]))
    normal_w = 2 * math.atan(math.sqrt(math.tan(high * 0.5) * math.tan(low * 0.5)))
    return sections, normal_w


def butterworth_sections(params: ButterworthParams, rate_hz: float, *, ts_form: bool) -> np.ndarray:
    """Return the enabled parts' sections ``(n_sections, 6)`` in series: low-pass, high-pass,
    band-pass; ``(0, 6)`` with every part off.

    The frequencies are ``cutoff / rate_hz``. Raise ``StageUnavailable`` for a cutoff or centre
    at or above half the rate.
    """
    parts = [np.zeros((0, 6))]
    if params.low_pass:
        parts.append(
            low_pass_sections(
                params.low_pass_order, _cycles("low-pass cutoff", params.low_pass_hz, rate_hz)
            )
        )
    if params.high_pass:
        parts.append(
            high_pass_sections(
                params.high_pass_order, _cycles("high-pass cutoff", params.high_pass_hz, rate_hz)
            )
        )
    if params.band_pass:
        parts.append(
            band_pass_sections(
                params.band_pass_order,
                _cycles("band-pass centre", params.band_pass_center_hz, rate_hz),
                params.band_pass_bandwidth_hz / rate_hz,
                ts_form=ts_form,
            )
        )
    return np.concatenate(parts)


def _cycles(what: str, frequency_hz: float, rate_hz: float) -> float:
    if frequency_hz >= rate_hz / 2:
        raise StageUnavailable(
            f"Butterworth {what} {frequency_hz:g} Hz must be below half the processing rate "
            f"({rate_hz / 2:.3g} Hz); lower it in the preset"
        )
    return frequency_hz / rate_hz


# filtering --------------------------------------------------------------------------------------


class _Sections:
    """Second-order sections in series, per column, in Direct Form II with zero initial state:
    ``w = (x − a1·v1) − a2·v2`` and ``y = (b1·v1 + b0·w) + b2·v2``.

    The recursion for ``w`` runs in ``lfilter``, which carries its state across chunks; the
    output is computed from ``w`` in the order above. Each column keeps the recursion's state and
    its last two ``w``.
    """

    def __init__(self, sections: np.ndarray, n_columns: int) -> None:
        self._sections = sections
        self._recursion = np.zeros((len(sections), 2, n_columns))
        self._history = np.zeros((len(sections), 2, n_columns))  # w one and two samples back

    def process(self, values: np.ndarray, columns: np.ndarray) -> np.ndarray:
        """Return the sections' output ``(k, len(columns))`` for ``values`` of those columns."""
        current = values
        count = len(values)
        if count == 0:
            return current
        for index, (b0, b1, b2, _, a1, a2) in enumerate(self._sections):
            w, self._recursion[index][:, columns] = lfilter(
                [1.0],
                [1.0, a1, a2],
                current,
                axis=0,
                zi=self._recursion[index][:, columns],
            )
            back = np.concatenate([self._history[index][::-1][:, columns], w])
            current = (b1 * back[1 : count + 1] + b0 * w) + b2 * back[:count]
            self._history[index][:, columns] = back[-1:-3:-1]
        return current


class DspFiltersButterworth:
    """The Butterworth parts on every column, after the baseline.

    Rows numbered before the end of the baseline are 0 and leave the state alone; the sections
    start from zero after that. A non-finite sample gives NaN and leaves its column's state
    unchanged.
    """

    def __init__(
        self,
        params: ButterworthParams,
        inputs: TapInfo,
        context: PipelineContext,
        *,
        ts_form: bool,
    ) -> None:
        self.output_channels = inputs.channels
        self.output_unit = inputs.unit
        sections = butterworth_sections(params, processing_rate(context), ts_form=ts_form)
        self._sections = _Sections(sections, len(inputs.channels))
        self._gate = SampleGate(context)

    def process(self, times: np.ndarray, values: np.ndarray) -> np.ndarray:
        """Return the filtered rows ``(k, n_columns)`` in the input's unit."""
        return filter_after_baseline(self._gate, values, self._filter)

    def _filter(self, values: np.ndarray, columns: np.ndarray, numbers: np.ndarray) -> np.ndarray:
        return self._sections.process(values, columns)


def _build_ts_implementation(
    params: ButterworthParams, inputs: TapInfo, context: PipelineContext
) -> DspFiltersButterworth:
    return DspFiltersButterworth(params, inputs, context, ts_form=True)


def _build_dspfilters(
    params: ButterworthParams, inputs: TapInfo, context: PipelineContext
) -> DspFiltersButterworth:
    return DspFiltersButterworth(params, inputs, context, ts_form=False)


def _gain(
    params: ButterworthParams, context: PipelineContext, freqs: np.ndarray, *, ts_form: bool
) -> np.ndarray:
    sections = butterworth_sections(params, processing_rate(context), ts_form=ts_form)
    freqs = np.asarray(freqs, dtype=float)
    if len(sections) == 0:
        return np.ones(freqs.shape, dtype=complex)
    _, response = sosfreqz(sections, worN=freqs, fs=context.sfreq)
    return response


def _ts_implementation_gain(
    params: ButterworthParams, context: PipelineContext, freqs: np.ndarray
) -> np.ndarray:
    return _gain(params, context, freqs, ts_form=True)


def _dspfilters_gain(
    params: ButterworthParams, context: PipelineContext, freqs: np.ndarray
) -> np.ndarray:
    return _gain(params, context, freqs, ts_form=False)


_ASSUMED = (
    "an odd-order high-pass: DSPFilters' one-pole section inverts its sign; no export has one",
    "a non-finite sample: skipped, as the other filters do",
)
TS_IMPLEMENTATION_METHOD = Method(
    "TS implementation",
    ButterworthParams,
    _build_ts_implementation,
    Status.VERIFIED,
    "docs/program/methods.md: Butterworth, a DSPFilters port with TS's band-pass",
    assumed=(
        "a band-pass order other than 2: the second section of each pole pair left out, as at "
        "order 2; an odd order's last section as DSPFilters designs it",
        *_ASSUMED,
    ),
    gain=_ts_implementation_gain,
)
DSPFILTERS_METHOD = Method(
    "DSPFilters",
    ButterworthParams,
    _build_dspfilters,
    Status.UNVERIFIED,
    "docs/program/methods.md: Butterworth, a DSPFilters port with its full band-pass (no export; "
    "the low-pass and high-pass are TS's)",
    assumed=_ASSUMED,
    gain=_dspfilters_gain,
)
