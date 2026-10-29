"""Standard causal filters: an IIR filter in second-order sections, and the Butterworth band-pass.

Each filter is a ``Stage``. To add a standard filter, write a function returning a stage (or a
class) here, its params dataclass and its ``Method``, then register the method in ``registry.py``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np
from scipy.signal import butter, sosfilt, sosfilt_zi, sosfreqz

from fnirs_analyses.core.channels import ChannelInfo
from fnirs_analyses.processing.base import (
    Method,
    PipelineContext,
    StageUnavailable,
    Status,
    TapInfo,
)
from fnirs_analyses.processing.params import check_params, param


class SosFilter:
    """A causal IIR filter in second-order sections, run per channel.

    Each channel starts at its first finite sample with the state at that sample's steady state
    (causality rule 3), so a constant input passes without a start transient. After that, a
    non-finite sample gives NaN and leaves the state unchanged: the filter skips it. Samples are
    assumed to come at the nominal rate; ``times`` isn't used.
    """

    def __init__(self, sos: np.ndarray, channels: Sequence[ChannelInfo], unit: str) -> None:
        # A private copy: scipy needs writable sections, and the caller's array may change.
        self._sos = np.array(sos, dtype=float)
        if self._sos.ndim != 2 or self._sos.shape[1] != 6:
            raise ValueError(
                f"Second-order sections must be (n_sections, 6); got {self._sos.shape}"
            )
        self.output_channels = tuple(channels)
        self.output_unit = unit
        self._steady_state = sosfilt_zi(self._sos)
        self._state = np.zeros((len(self._sos), 2, len(self.output_channels)))
        self._started = np.zeros(len(self.output_channels), dtype=bool)

    @property
    def sos(self) -> np.ndarray:
        """Return the sections ``(n_sections, 6)``, read-only; for frequency-response plots."""
        view = self._sos.view()
        view.flags.writeable = False
        return view

    def process(self, times: np.ndarray, values: np.ndarray) -> np.ndarray:
        """Return the filtered rows, ``(k, n_channels)``, in the input's unit."""
        out = np.full(values.shape, np.nan)
        if len(values) == 0:
            return out
        finite = np.isfinite(values)
        self._start(values, finite)
        whole = self._started & finite.all(axis=0)
        if whole.any():
            out[:, whole], self._state[:, :, whole] = sosfilt(
                self._sos, values[:, whole], axis=0, zi=self._state[:, :, whole]
            )
        for column in np.flatnonzero(self._started & ~whole):
            rows = finite[:, column]
            if rows.any():
                out[rows, column], self._state[:, :, column] = sosfilt(
                    self._sos, values[rows, column], zi=self._state[:, :, column]
                )
        return out

    def _start(self, values: np.ndarray, finite: np.ndarray) -> None:
        """Set the state of channels whose first finite sample is in this chunk."""
        new = ~self._started & finite.any(axis=0)
        if not new.any():
            return
        first_rows = finite[:, new].argmax(axis=0)
        first_values = values[first_rows, np.flatnonzero(new)]
        self._state[:, :, new] = self._steady_state[:, :, None] * first_values
        self._started[new] = True


def butterworth_bandpass(
    channels: Sequence[ChannelInfo],
    unit: str,
    sfreq: float,
    *,
    low_hz: float,
    high_hz: float,
    order: int,
) -> SosFilter:
    """Return ``butter(order, [low_hz, high_hz], "bandpass", fs=sfreq, output="sos")`` as a filter.

    The filter has ``order`` sections and 2 · ``order`` poles. Raise ``StageUnavailable`` when the
    upper edge isn't below the Nyquist frequency of ``sfreq``.
    """
    if isinstance(order, bool) or not isinstance(order, int) or order < 1:
        raise ValueError(f"A band-pass order must be a whole number ≥ 1; got {order!r}")
    if not 0 < low_hz < high_hz:
        raise ValueError(f"A band-pass needs 0 < low < high; got {low_hz} to {high_hz} Hz")
    return SosFilter(_bandpass_sos(low_hz, high_hz, order, sfreq), channels, unit)


@dataclass(frozen=True, slots=True)
class BandPassParams:
    """A Butterworth band-pass: edges in Hz and ``order`` as in scipy's ``butter``."""

    low_hz: float = field(default=0.01, metadata=param("Low edge", unit="Hz"))
    high_hz: float = field(default=0.2, metadata=param("High edge", unit="Hz"))
    order: int = field(
        default=2, metadata=param("Order", help="scipy's order: order sections, 2 · order poles")
    )

    def __post_init__(self) -> None:
        check_params(self)
        if not 0 < self.low_hz < self.high_hz:
            raise ValueError(
                f"A band-pass needs 0 < low_hz < high_hz; got {self.low_hz:g} and "
                f"{self.high_hz:g} Hz"
            )
        if self.order < 1:
            raise ValueError(f"A band-pass order must be a whole number ≥ 1; got {self.order!r}")


def bandpass_sos(params: BandPassParams, sfreq: float) -> np.ndarray:
    """Return ``butter(order, [low_hz, high_hz], "bandpass", fs=sfreq, output="sos")``.

    Raise ``StageUnavailable`` when the upper edge isn't below the Nyquist frequency of ``sfreq``.
    """
    return _bandpass_sos(params.low_hz, params.high_hz, params.order, sfreq)


def _bandpass_sos(low_hz: float, high_hz: float, order: int, sfreq: float) -> np.ndarray:
    nyquist_hz = sfreq / 2
    if high_hz >= nyquist_hz:
        raise StageUnavailable(
            f"Band-pass upper edge {high_hz:g} Hz must be below half the sample rate "
            f"({nyquist_hz:.3g} Hz); lower it in the preset"
        )
    return butter(order, [low_hz, high_hz], btype="bandpass", fs=sfreq, output="sos")


def _build_bandpass(params: BandPassParams, inputs: TapInfo, context: PipelineContext) -> SosFilter:
    return SosFilter(bandpass_sos(params, context.sfreq), inputs.channels, inputs.unit)


def _bandpass_gain(
    params: BandPassParams, context: PipelineContext, freqs: np.ndarray
) -> np.ndarray:
    _, response = sosfreqz(bandpass_sos(params, context.sfreq), worN=freqs, fs=context.sfreq)
    return response


BANDPASS_METHOD = Method(
    "Standard band-pass",
    BandPassParams,
    _build_bandpass,
    Status.STANDARD,
    "scipy.signal.butter, SOS; causality rule 3",
    gain=_bandpass_gain,
)
