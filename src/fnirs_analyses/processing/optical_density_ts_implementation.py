"""Optical density as Turbo-Satori 2.2.2 (TS) computes it: ``−log10(v / I0)`` per intensity
channel, 0 until the baseline ends.

See docs/program/methods.md: TS clamps each intensity to ``v = max(I + DBL_EPSILON, 1e-6)``.
It takes ``I0`` as the mean of ``v`` over the baseline's samples, counted in its sample numbers.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from dataclasses import dataclass, replace

import numpy as np

from fnirs_analyses.core.channels import ChannelInfo
from fnirs_analyses.processing.base import (
    Method,
    PipelineContext,
    StageUnavailable,
    Status,
    TapInfo,
)
from fnirs_analyses.processing.per_sample import (
    SampleGate,
    baseline_start_index,
    first_ready_index,
)

OD_LOG10_UNIT = "OD (log10)"
_SMALLEST_INTENSITY = 1e-6


class OpticalDensityTsImplementation:
    """``ΔA = −log10(v / I0)`` per intensity channel, with ``v = max(I + DBL_EPSILON, 1e-6)``.

    ``I0`` is the sum of ``v`` over the samples numbered ``[begin, end)``, divided by
    ``max(end − begin, 1)``, with ``begin = trunc(start · rate)`` and ``end = qRound(end · rate)``
    from the baseline window and the processing rate. Rows numbered before ``end`` are 0, and so
    is every row without a baseline. Only channels with a wavelength go through, renumbered from
    0. A NaN intensity gives NaN, and a NaN inside the baseline makes its channel NaN throughout.
    """

    def __init__(self, channels: Sequence[ChannelInfo], context: PipelineContext) -> None:
        columns = [
            position
            for position, channel in enumerate(channels)
            if channel.wavelength_nm is not None
        ]
        if not columns:
            raise StageUnavailable(
                "No intensity channels: optical density needs channels named like 'S1_D1 760'"
            )
        self.output_channels = tuple(
            replace(channels[column], index=index) for index, column in enumerate(columns)
        )
        self.output_unit = OD_LOG10_UNIT
        self._columns = np.array(columns)
        self._gate = SampleGate(context)
        self._begin = baseline_start_index(context)
        self._end = first_ready_index(context)
        self._sum = np.zeros(len(columns))
        self._reference: np.ndarray | None = None

    def process(self, times: np.ndarray, values: np.ndarray) -> np.ndarray:
        """Return ΔA ``(k, n_wavelength_channels)`` for intensities ``(k, n_channels)``."""
        clamped = np.maximum(values[:, self._columns] + sys.float_info.epsilon, _SMALLEST_INTENSITY)
        numbers = self._gate.take(len(values))
        out = np.zeros(clamped.shape)
        if self._begin is None or self._end is None:
            return out
        self._add_to_sum(clamped[(numbers >= self._begin) & (numbers < self._end)])
        ready = self._gate.ready(numbers)
        if ready.any():
            if self._reference is None:
                self._reference = self._sum / max(self._end - self._begin, 1)
            with np.errstate(divide="ignore", invalid="ignore"):
                out[ready] = -np.log10(clamped[ready] / self._reference)
        return out

    def _add_to_sum(self, rows: np.ndarray) -> None:
        """Add the rows one at a time, as TS does, so the sum doesn't depend on the chunking."""
        if len(rows):
            self._sum = np.cumsum(np.vstack([self._sum, rows]), axis=0)[-1]


@dataclass(frozen=True, slots=True)
class OpticalDensityTsImplementationParams:
    """No parameters: the baseline and the processing rate are session settings."""


def _build(
    params: OpticalDensityTsImplementationParams, inputs: TapInfo, context: PipelineContext
) -> OpticalDensityTsImplementation:
    return OpticalDensityTsImplementation(inputs.channels, context)


METHOD = Method(
    "TS implementation",
    OpticalDensityTsImplementationParams,
    _build,
    Status.VERIFIED,
    "docs/program/methods.md: optical density",
)
