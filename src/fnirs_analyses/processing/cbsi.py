"""Correlation-based signal improvement (CBSI; Cui, Bray & Reiss 2010), causal.

See docs/program/methods.md. Per pair, with ``x`` its HbO and ``y`` its HbR, a functional response
moves them in opposite directions and noise moves them together. CBSI keeps the part that moves
apart: ``x₀ = (x − α·y) / 2`` and ``y₀ = −x₀ / α``, with ``α = SD(x) / SD(y)``. HbT becomes
``x₀ + y₀``.

Cui et al. took the SDs over the whole recording. Here they are over the pair's samples from the
end of the baseline up to and including the current one, from running sums, so the output never
reads a later sample and the chunking never changes it. Hb exists only from the end of the
baseline, so no SD can be frozen there. The output at each sample is a weighting of that sample
alone: no delay, and a response in time of 1.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from fnirs_analyses.processing.base import (
    Method,
    PipelineContext,
    StageUnavailable,
    Status,
    TapInfo,
)
from fnirs_analyses.processing.params import check_params

_SUMS = 5  # the count and the sums of x, x², y and y²


@dataclass(frozen=True, slots=True)
class CbsiParams:
    """No parameters: α comes from the data."""

    def __post_init__(self) -> None:
        check_params(self)


class Cbsi:
    """Every pair's HbO, HbR and HbT replaced by their CBSI estimates.

    Rows before the end of the baseline pass through unchanged (they hold no Hb yet) and aren't
    counted. After that, a row where a pair's HbO or HbR isn't finite gives NaN for the pair and
    isn't counted. α needs two counted samples and a spread in both; until then the pair is NaN.
    """

    def __init__(self, inputs: TapInfo, context: PipelineContext) -> None:
        self.output_channels = inputs.channels
        self.output_unit = inputs.unit
        self._baseline_end = None if context.baseline is None else context.baseline.end
        pairs = list(dict.fromkeys(channel.pair for channel in inputs.channels))
        by_measure = {
            (channel.pair, channel.measure): column
            for column, channel in enumerate(inputs.channels)
        }
        for pair in pairs:
            for measure in ("hbo", "hbr"):
                if (pair, measure) not in by_measure:
                    raise StageUnavailable(
                        f"CBSI needs every pair's hbo and hbr; {pair} has no {measure}. Put it "
                        "after Beer–Lambert"
                    )
        self._hbo = np.array([by_measure[pair, "hbo"] for pair in pairs])
        self._hbr = np.array([by_measure[pair, "hbr"] for pair in pairs])
        self._hbt = [
            (column, by_measure[pair, "hbt"])
            for column, pair in enumerate(pairs)
            if (pair, "hbt") in by_measure
        ]
        self._sums = np.zeros((_SUMS, len(pairs)))

    def process(self, times: np.ndarray, values: np.ndarray) -> np.ndarray:
        """Return the corrected rows ``(k, n_channels)`` in the input's unit."""
        out = np.array(values, dtype=np.float64, copy=True)
        if self._baseline_end is None or len(times) == 0:
            return out
        after = np.asarray(times) >= self._baseline_end
        x, y = values[:, self._hbo], values[:, self._hbr]
        counted = after[:, np.newaxis] & np.isfinite(x) & np.isfinite(y)
        x0, y0 = self._correct(x, y, counted)
        out[np.ix_(after, self._hbo)] = x0[after]
        out[np.ix_(after, self._hbr)] = y0[after]
        for pair, column in self._hbt:
            out[after, column] = x0[after, pair] + y0[after, pair]
        return out

    def _correct(
        self, x: np.ndarray, y: np.ndarray, counted: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray]:
        """Return ``x₀`` and ``y₀`` ``(k, n_pairs)``, NaN where a row isn't counted or α is
        unknown, and keep the sums."""
        safe_x, safe_y = np.where(counted, x, 0.0), np.where(counted, y, 0.0)
        terms = (counted.astype(float), safe_x, safe_x * safe_x, safe_y, safe_y * safe_y)
        count, sum_x, sum_xx, sum_y, sum_yy = (
            self._running(row, term) for row, term in enumerate(terms)
        )
        with np.errstate(invalid="ignore", divide="ignore"):
            variance_x = sum_xx / count - (sum_x / count) ** 2
            variance_y = sum_yy / count - (sum_y / count) ** 2
            known = counted & (count >= 2) & (variance_x > 0) & (variance_y > 0)
            alpha = np.sqrt(np.where(known, variance_x / variance_y, np.nan))
            x0 = np.where(known, (x - alpha * y) / 2, np.nan)
            y0 = np.where(known, -x0 / alpha, np.nan)
        return x0, y0

    def _running(self, row: int, terms: np.ndarray) -> np.ndarray:
        """Return the running sums of ``terms (k, n_pairs)`` after the sums so far, and keep the
        last. The sums so far go first into one ``cumsum``, so every sum adds the same numbers in
        the same order however the input is chunked."""
        sums = np.cumsum(np.vstack([self._sums[row], terms]), axis=0)[1:]
        if len(sums):
            self._sums[row] = sums[-1]
        return sums


def _build(params: CbsiParams, inputs: TapInfo, context: PipelineContext) -> Cbsi:
    return Cbsi(inputs, context)


def _gain(params: CbsiParams, context: PipelineContext, freqs: np.ndarray) -> np.ndarray:
    # It weights each sample alone and filters nothing in time.
    return np.ones(np.shape(freqs), dtype=complex)


METHOD = Method(
    "Standard",
    CbsiParams,
    _build,
    Status.STANDARD,
    "Cui, Bray & Reiss 2010, NeuroImage 49: CBSI, with α from the samples so far",
    assumed=(
        "α from the samples since the baseline's end up to the current one, not the whole "
        "recording, so it is causal",
    ),
    gain=_gain,
)
