"""The Response map's statistic: one value per pair and haemoglobin measure, whether it passes the
threshold, and its color.

- **Beta, t-Test** come from the GLM on the snapshot, for the contrast page shown. With
  **conjunction**, t is per channel the minimum over the pages (and p that page's); Beta is the
  shown page's either way, as in TS.
- **Ch.-Corr.** is Pearson's r of each channel with the ROI's mean time course of its measure;
  **Anti-Corr.** is r of a pair's HbO with its HbR, the same in every measure's column. Both use
  the data up to the last whole second, so they change at most once per second of data.
- **Correction** (t only) turns p-values into a critical p: ``p < α``, Bonferroni ``α / N`` over
  the channels of the measure with a value, or Benjamini–Hochberg at ``q``. The values passing it
  set the minimum |t| shown.
- **Colour** is two-sided: positive warm and negative cool, from the low color at the minimum to
  the high one at the maximum; values below the minimum and missing values are neutral.
"""

from __future__ import annotations

import math
import warnings
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

import numpy as np
from scipy import stats

from fnirs_analyses.app.theme import TOKENS, mix
from fnirs_analyses.app.views.formatting import number
from fnirs_analyses.core.channels import HB_MEASURES, measure_label
from fnirs_analyses.session.snapshot import ResponseStatus, TapView


class Statistic(StrEnum):
    """What the map shows."""

    BETA = "beta"
    T = "t"
    CORRELATION = "correlation"
    ANTI_CORRELATION = "anti-correlation"


class Correction(StrEnum):
    """How t's threshold follows from the p-values."""

    NONE = "none"
    ALPHA = "alpha"
    BONFERRONI = "bonferroni"
    FDR = "fdr"


STATISTIC_NAMES = {
    Statistic.BETA: "Beta",
    Statistic.T: "t-Test",
    Statistic.CORRELATION: "Ch.-Corr.",
    Statistic.ANTI_CORRELATION: "Anti-Corr.",
}
CORRECTION_NAMES = {
    Correction.NONE: "None",
    Correction.ALPHA: "p < α",
    Correction.BONFERRONI: "Bonferroni",
    Correction.FDR: "FDR",
}
_CORRECTION_LEGEND = {
    Correction.ALPHA: "p < {:g}",
    Correction.BONFERRONI: "Bonferroni α {:g}",
    Correction.FDR: "FDR q {:g}",
}
DIGITS = {
    Statistic.BETA: ".3f",
    Statistic.T: ".2f",
    Statistic.CORRELATION: ".2f",
    Statistic.ANTI_CORRELATION: ".2f",
}
NAN = math.nan
NO_ROI = "Select channels for the ROI: Ch.-Corr. correlates with their mean"


@dataclass(frozen=True, slots=True, eq=False)
class Statistics:
    """Per measure (``hbo``, ``hbr``, ``hbt``) a value per pair (NaN for none) and whether it
    passes; the |value| range colored, the legend text and why there are no values (``""`` when
    there are)."""

    pairs: tuple[str, ...]
    values: dict[str, np.ndarray]
    passing: dict[str, np.ndarray]
    minimum: dict[str, float]
    maximum: float
    legend: dict[str, str]
    unavailable: str = ""

    def value(self, measure: str, pair: str) -> float:
        """Return the pair's value in ``measure``; NaN for none."""
        values = self.values.get(measure)
        return math.nan if values is None else float(values[self.pairs.index(pair)])

    def color(self, measure: str, pair: str) -> str:
        """Return the pair's color in ``measure``."""
        values = self.values.get(measure)
        if values is None:
            return TOKENS.map_neutral
        index = self.pairs.index(pair)
        if not self.passing[measure][index]:
            return TOKENS.map_neutral
        return scale_color(float(values[index]), self.minimum[measure], self.maximum)


def scale_color(value: float, minimum: float, maximum: float) -> str:
    """Return the two-sided color of ``value``: neutral below ``minimum`` in size or NaN, then
    from the low to the high color, saturated from ``maximum`` on."""
    if math.isnan(value) or abs(value) < minimum:
        return TOKENS.map_neutral
    low, high = (
        (TOKENS.map_positive_low, TOKENS.map_positive_high)
        if value > 0
        else (TOKENS.map_negative_low, TOKENS.map_negative_high)
    )
    span = maximum - minimum
    return mix(low, high, (abs(value) - minimum) / span if span > 0 else 1.0)


def critical_p(p_values: np.ndarray, correction: Correction, alpha: float) -> float | None:
    """Return the largest p that passes ``correction`` at ``alpha`` (Benjamini–Hochberg ``q``),
    over the finite ``p_values``; 0 when none passes; None for no correction."""
    finite = np.sort(p_values[np.isfinite(p_values)])
    if correction is Correction.NONE:
        return None
    if correction is Correction.ALPHA:
        return alpha
    if correction is Correction.BONFERRONI:
        return alpha / len(finite) if len(finite) else 0.0
    ranks = np.arange(1, len(finite) + 1)
    below = np.nonzero(finite <= ranks / len(finite) * alpha)[0]
    return float(finite[below[-1]]) if len(below) else 0.0


Found = dict[tuple[str, str], tuple[float, float, float]]


def glm_values(
    response: ResponseStatus, statistic: Statistic, page: int, conjunction: bool
) -> tuple[Found, str]:
    """Return per (pair, measure) the GLM's (value, p, dof) for Beta or t, and why there are
    none (``""`` when there are)."""
    if response.unavailable:
        return {}, response.unavailable
    if not response.pages:
        return {}, "No contrast page"
    shown = response.pages[min(page, len(response.pages) - 1)].result
    if statistic is Statistic.BETA:
        value, p = shown.effect, shown.p
    elif conjunction and len(response.pages) > 1:
        ts = np.array([page.result.t for page in response.pages])
        ps = np.array([page.result.p for page in response.pages])
        filled = np.where(np.isnan(ts), np.inf, ts)
        lowest = np.argmin(filled, axis=0)
        columns = np.arange(ts.shape[1])
        value = np.where(np.isnan(ts).any(axis=0), np.nan, ts[lowest, columns])
        p = np.where(np.isnan(value), np.nan, ps[lowest, columns])
    else:
        value, p = shown.t, shown.p
    found = {}
    for index, channel in enumerate(response.channels):
        found[(channel.pair, channel.measure)] = (
            float(value[index]),
            float(p[index]),
            float(response.dof[index]),
        )
    return found, ""


def correlations(
    data: TapView, sfreq: float, statistic: Statistic, roi: Sequence[str]
) -> tuple[Found, str]:
    """Return per (pair, measure) Ch.-Corr. (with the ROI's mean) or Anti-Corr. (HbO with HbR)
    as (r, NaN, NaN), from the data up to the last whole second; and why there are none (``""``
    when there are)."""
    second = max(1, round(sfreq))
    rows = len(data.times) // second * second
    key = (_owner_id(data.values), rows, statistic, tuple(roi), data.channels)
    if _MEMO.get("key") == key:
        return _MEMO["value"]
    values = data.values[:rows]
    columns = {(channel.pair, channel.measure): channel.index for channel in data.channels}
    found: Found = {}
    reason = ""
    if statistic is Statistic.ANTI_CORRELATION:
        for (pair, measure), column in columns.items():
            if measure == "hbo" and (pair, "hbr") in columns:
                r = (_pearson(values[:, column], values[:, columns[(pair, "hbr")]]), NAN, NAN)
                for each in HB_MEASURES:
                    if (pair, each) in columns:
                        found[(pair, each)] = r
    else:
        chosen = set(roi)
        for measure in HB_MEASURES:
            inside = [c for (p, m), c in columns.items() if m == measure and p in chosen]
            if not inside:
                continue
            with warnings.catch_warnings():  # rows where every ROI channel is NaN
                warnings.simplefilter("ignore", RuntimeWarning)
                mean = np.nanmean(values[:, inside], axis=1)
            for (pair, each), column in columns.items():
                if each == measure:
                    found[(pair, measure)] = (_pearson(values[:, column], mean), NAN, NAN)
        if not chosen & {pair for pair, _ in columns}:
            reason = NO_ROI
    _MEMO.update(key=key, value=(found, reason))
    return found, reason


def statistics(
    pairs: Sequence[str],
    found: Found,
    statistic: Statistic,
    threshold: tuple[float, float],
    correction: Correction,
    alpha: float,
    unavailable: str,
) -> Statistics:
    """Return the statistic per measure over ``pairs`` from ``found`` (the GLM's (value, p, dof),
    or a correlation), with the threshold ``(min, max)`` and, for t, the correction."""
    minimum, maximum = threshold
    values: dict[str, np.ndarray] = {}
    passing: dict[str, np.ndarray] = {}
    minimums: dict[str, float] = {}
    legend: dict[str, str] = {}
    measures = [m for m in HB_MEASURES if any((pair, m) in found for pair in pairs)]
    for measure in measures:
        triples = [found.get((pair, measure), (NAN, NAN, NAN)) for pair in pairs]
        value = np.array([v for v, _, _ in triples])
        p = np.array([q for _, q, _ in triples])
        dof = np.array([d for _, _, d in triples])
        critical = critical_p(p, correction, alpha) if statistic is Statistic.T else None
        if critical is None:
            ok = np.abs(value) >= minimum
            lowest = minimum
            text = f"|{_symbol(statistic)}| ≥ {minimum:g}"
        else:
            ok = np.isfinite(p) & (p <= critical) & (critical > 0)
            words = _CORRECTION_LEGEND[correction].format(alpha)
            if ok.any():
                lowest = float(np.abs(value[ok]).min())
                text = f"|t| ≥ {lowest:.2f} · {words}"
            else:
                lowest = _t_at(critical, dof)
                text = f"no channel passes {words}"
        values[measure] = value
        passing[measure] = ok & np.isfinite(value)
        minimums[measure] = lowest
        legend[measure] = f"{measure_label(measure)} {text}"
    return Statistics(
        tuple(pairs), values, passing, minimums, max(maximum, 0.0), legend, unavailable
    )


def formatted(value: float, statistic: Statistic) -> str:
    """Return a value as the Channels table writes it; ``–`` for NaN."""
    return number(value, DIGITS[statistic])


def _symbol(statistic: Statistic) -> str:
    return {Statistic.BETA: "β", Statistic.T: "t"}.get(statistic, "r")


def _t_at(critical: float, dof: np.ndarray) -> float:
    """Return |t| at two-sided p ``critical`` for the median dof; inf when nothing can pass."""
    finite = dof[np.isfinite(dof) & (dof > 0)]
    if critical <= 0 or not len(finite):
        return math.inf
    return float(stats.t.isf(critical / 2, float(np.median(finite))))


def _pearson(a: np.ndarray, b: np.ndarray) -> float:
    keep = np.isfinite(a) & np.isfinite(b)
    if keep.sum() < 3:
        return math.nan
    a, b = a[keep] - a[keep].mean(), b[keep] - b[keep].mean()
    scale = math.sqrt(float(a @ a) * float(b @ b))
    return float(a @ b) / scale if scale > 0 else math.nan


def _owner_id(array: np.ndarray) -> int:
    while isinstance(array.base, np.ndarray):
        array = array.base
    return id(array)


_MEMO: dict[str, object] = {}  # the last correlations: their inputs and result
