"""Optical density: ``−ln(I / I0)`` per intensity channel, with ``I0`` the baseline mean.

OD is NaN until the baseline window is complete, including the samples inside it (causality
rule 2), so the output never depends on how the input is chunked.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass, replace

import numpy as np

from fnirs_analyses.core.baseline import BaselineWindow
from fnirs_analyses.core.channels import ChannelInfo
from fnirs_analyses.processing.base import (
    OD_UNIT,
    Method,
    PipelineContext,
    StageUnavailable,
    Status,
    TapInfo,
)
from fnirs_analyses.processing.params import check_params

logger = logging.getLogger(__name__)


class OpticalDensity:
    """``−ln(I / I0)`` per intensity channel; ``I0`` is the mean intensity over the baseline window.

    Only channels with a wavelength go through; the output keeps them in input order, renumbered
    from 0. Rows with ``t < baseline.end`` are NaN, and so is every row without a baseline. A
    ratio ``I / I0`` that isn't finite and > 0 gives NaN, and a channel whose ``I0`` isn't finite
    and > 0 is NaN throughout.
    """

    def __init__(self, channels: Sequence[ChannelInfo], baseline: BaselineWindow | None) -> None:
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
        self.output_unit = OD_UNIT
        self._columns = np.array(columns)
        self._baseline = baseline
        self._pending: list[np.ndarray] = []
        self._reference: np.ndarray | None = None

    def process(self, times: np.ndarray, values: np.ndarray) -> np.ndarray:
        """Return OD ``(k, n_wavelength_channels)`` for intensities ``(k, n_channels)``."""
        intensities = values[:, self._columns]
        out = np.full(intensities.shape, np.nan)
        if self._baseline is None or len(times) == 0:
            return out
        if self._reference is None:
            self._collect(times, intensities)
            if self._reference is None:
                return out
        after = times >= self._baseline.end
        ratio = intensities[after] / self._reference
        valid = np.isfinite(ratio) & (ratio > 0)
        out[after] = np.where(valid, -np.log(np.where(valid, ratio, 1.0)), np.nan)
        return out

    def _collect(self, times: np.ndarray, intensities: np.ndarray) -> None:
        """Keep this chunk's baseline rows; set ``I0`` once a row at or after the end arrives."""
        start, end = self._baseline.start, self._baseline.end
        self._pending.append(intensities[(times >= start) & (times < end)])
        if times[-1] < end:
            return
        rows = np.concatenate(self._pending)
        self._pending = []
        if len(rows) == 0:
            logger.warning(
                "Baseline window %.1f–%.1f s holds no samples; optical density stays empty",
                start,
                end,
            )
            self._reference = np.full(intensities.shape[1], np.nan)
            return
        mean = rows.mean(axis=0)
        self._reference = np.where(np.isfinite(mean) & (mean > 0), mean, np.nan)


@dataclass(frozen=True, slots=True)
class OpticalDensityParams:
    """Standard optical density has no parameters; the baseline window is a session setting."""

    def __post_init__(self) -> None:
        check_params(self)


def _build(
    params: OpticalDensityParams, inputs: TapInfo, context: PipelineContext
) -> OpticalDensity:
    return OpticalDensity(inputs.channels, context.baseline)


METHOD = Method(
    "Standard",
    OpticalDensityParams,
    _build,
    Status.STANDARD,
    "−ln(I / I0), I0 the mean over the baseline window; causality rule 2",
)
