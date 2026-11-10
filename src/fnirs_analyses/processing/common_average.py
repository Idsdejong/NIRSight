"""The common-average reference: each channel minus the median of its measure's channels.

See docs/program/methods.md. A signal every pair shares, such as systemic physiology, is removed
at each sample: the reference of a measure (``hbo``, ``hbr``, ``hbt``, or a wavelength in OD) is
the median over that measure's channels, which a few bad channels can't pull far. It uses each
sample alone, so it has no state and no delay, and its response in time is 1.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from fnirs_analyses.processing.base import Method, PipelineContext, Status, TapInfo
from fnirs_analyses.processing.params import check_params


@dataclass(frozen=True, slots=True)
class CommonAverageParams:
    """No parameters: the reference is the median of each measure's channels."""

    def __post_init__(self) -> None:
        check_params(self)


class CommonAverage:
    """Every channel minus its measure's median over the channels at the same sample.

    The median reads the finite channels only; a sample where a measure has none gives NaN for
    that measure. A non-finite input stays NaN, and the other channels keep their reference.
    """

    def __init__(self, inputs: TapInfo) -> None:
        self.output_channels = inputs.channels
        self.output_unit = inputs.unit
        measures = [channel.measure for channel in inputs.channels]
        self._groups = [
            np.flatnonzero([found == measure for found in measures])
            for measure in dict.fromkeys(measures)
        ]

    def process(self, times: np.ndarray, values: np.ndarray) -> np.ndarray:
        """Return the referenced rows ``(k, n_channels)`` in the input's unit."""
        out = np.full(values.shape, np.nan)
        for columns in self._groups:
            group = values[:, columns]
            some = np.isfinite(group).any(axis=1)
            reference = np.full(len(values), np.nan)
            if some.any():
                reference[some] = np.nanmedian(group[some], axis=1)
            out[:, columns] = group - reference[:, np.newaxis]
        return out


def _build(params: CommonAverageParams, inputs: TapInfo, context: PipelineContext) -> CommonAverage:
    return CommonAverage(inputs)


def _gain(params: CommonAverageParams, context: PipelineContext, freqs: np.ndarray) -> np.ndarray:
    # It combines channels at each sample and filters nothing in time.
    return np.ones(np.shape(freqs), dtype=complex)


METHOD = Method(
    "Standard",
    CommonAverageParams,
    _build,
    Status.STANDARD,
    "common-average reference with the median as a robust mean, per measure; no delay",
    gain=_gain,
)
