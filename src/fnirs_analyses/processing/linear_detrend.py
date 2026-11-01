"""The linear detrend: each series minus its causal least-squares line.

See docs/program/methods.md. Each column fits a line to its samples after the baseline, ``x`` the
sample number and ``y`` the value, adding the current sample before it subtracts the line at
that sample; the first output is 0. The fit is exact least squares in double, from running sums.
It is on or off only, so there are no parameters.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from fnirs_analyses.processing.base import Method, PipelineContext, Status, TapInfo
from fnirs_analyses.processing.per_sample import (
    SampleGate,
    filter_after_baseline,
    first_ready_index,
)


@dataclass(frozen=True, slots=True)
class LinearDetrendParams:
    """No parameters: the detrend is on or off."""


class LinearDetrend:
    """Every column minus its least-squares line through its samples up to the current one.

    ``x`` counts from the first sample after the baseline, which keeps the sums small. Rows
    numbered before the end of the baseline are 0 and aren't fitted. A non-finite sample gives
    NaN and isn't fitted.
    """

    def __init__(
        self, params: LinearDetrendParams, inputs: TapInfo, context: PipelineContext
    ) -> None:
        self.output_channels = inputs.channels
        self.output_unit = inputs.unit
        self._gate = SampleGate(context)
        self._origin = first_ready_index(context) or 0
        # Per column: the count and the sums of x, y, x² and x·y so far.
        self._sums = np.zeros((5, len(inputs.channels)))

    def process(self, times: np.ndarray, values: np.ndarray) -> np.ndarray:
        """Return the detrended rows ``(k, n_columns)`` in the input's unit."""
        return filter_after_baseline(self._gate, values, self._detrend)

    def _detrend(self, values: np.ndarray, columns: np.ndarray, numbers: np.ndarray) -> np.ndarray:
        x = np.broadcast_to((numbers - self._origin).astype(float)[:, None], values.shape)
        terms = (np.ones(values.shape), x, values, x * x, x * values)
        count, sum_x, sum_y, sum_xx, sum_xy = (
            self._running(row, term, columns) for row, term in enumerate(terms)
        )
        spread = count * sum_xx - sum_x * sum_x
        slope = np.divide(
            count * sum_xy - sum_x * sum_y, spread, out=np.zeros(values.shape), where=spread > 0
        )
        intercept = (sum_y - slope * sum_x) / count
        return values - (intercept + slope * x)

    def _running(self, row: int, terms: np.ndarray, columns: np.ndarray) -> np.ndarray:
        """Return the running sums of ``terms (k, m)`` after the sums so far, and keep the last.

        The sums so far go first into one ``cumsum``, so every sum adds the same numbers in the
        same order however the input is chunked.
        """
        sums = np.cumsum(np.vstack([self._sums[row, columns], terms]), axis=0)[1:]
        self._sums[row, columns] = sums[-1]
        return sums


def _build(params: LinearDetrendParams, inputs: TapInfo, context: PipelineContext) -> LinearDetrend:
    return LinearDetrend(params, inputs, context)


METHOD = Method(
    "Standard",
    LinearDetrendParams,
    _build,
    Status.UNVERIFIED,
    "docs/program/methods.md: linear detrend, TS's structure with an exact causal "
    "least-squares fit",
    assumed=(
        "exact causal least squares instead of TS's float32 online update",
        "a non-finite sample: skipped, as the other filters do",
    ),
)
