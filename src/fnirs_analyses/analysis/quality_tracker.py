"""The quality tracker: flags frozen when the baseline ends, and "now" metrics on request.

The session pushes every raw chunk. The baseline's rows are collected until the first sample with
``t >= baseline.end``, the moment OD gets its reference; then the flags are computed once and never
change. There is no reset: to recompute (a new baseline window, causality rule 5), build a new
tracker and push the raw history in one call. Chunk invariance makes the result equal to a live
run with that window from the start.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from fnirs_analyses.analysis.quality import (
    DEFAULT_THRESHOLDS,
    MIN_SAMPLES,
    SCI_BAND_HZ,
    Flag,
    QualityMetrics,
    QualityThresholds,
    flag_pairs,
    measure_quality,
)
from fnirs_analyses.core.baseline import BaselineWindow
from fnirs_analyses.core.channels import ChannelInfo, WavelengthColumns, wavelength_columns
from fnirs_analyses.core.history import as_chunk
from fnirs_analyses.processing.base import StageUnavailable

logger = logging.getLogger(__name__)

NOW_SECONDS = 60.0


@dataclass(frozen=True, slots=True, eq=False)
class BaselineQuality:
    """The flags frozen when the baseline ended, with the metrics and thresholds they came from.

    - ``window``: the baseline on the session axis; ``metrics.n_samples`` rows fell inside it.
    - ``flags``: per pair, in ``metrics.pairs`` order.
    """

    window: BaselineWindow
    metrics: QualityMetrics
    thresholds: QualityThresholds
    flags: tuple[Flag, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "flags", tuple(self.flags))
        if len(self.flags) != len(self.metrics.pairs):
            raise ValueError(
                f"BaselineQuality: {len(self.flags)} flags for {len(self.metrics.pairs)} pairs; "
                "give one flag per pair"
            )

    def pairs_with(self, flag: Flag) -> tuple[str, ...]:
        """Return the pairs with ``flag``, in stream order."""
        return tuple(
            pair
            for pair, found in zip(self.metrics.pairs, self.flags, strict=True)
            if found == flag
        )

    def counts(self) -> dict[Flag, int]:
        """Return the number of pairs per flag, for every flag in ``Flag`` order."""
        return {flag: self.flags.count(flag) for flag in Flag}


class QualityTracker:
    """Quality of the raw intensities per pair: flags frozen when the baseline ends, and "now"
    metrics over the last ``now_seconds``.

    Push every raw chunk. ``baseline`` is None until a sample with ``t >= baseline_window.end``
    arrives, and stays None without a window. Channels without a wavelength are ignored. Data
    quality can't score raises ``StageUnavailable`` from the constructor.
    """

    def __init__(
        self,
        channels: Sequence[ChannelInfo],
        sfreq: float,
        baseline: BaselineWindow | None,
        thresholds: QualityThresholds = DEFAULT_THRESHOLDS,
        *,
        now_seconds: float = NOW_SECONDS,
    ) -> None:
        if not now_seconds > 0:
            raise ValueError(f"The 'now' window needs a length > 0 s; got {now_seconds}")
        self.layout: WavelengthColumns = _layout(channels)
        _check_rate(sfreq)
        self.sfreq = sfreq
        self.baseline_window = baseline
        self.thresholds = thresholds
        self.now_seconds = now_seconds
        self._n_channels = len(channels)
        self._pending: list[np.ndarray] = []
        self._baseline: BaselineQuality | None = None
        self._tail_times = np.empty(0)
        self._tail_values = np.empty((0, self._n_channels))
        self._last_time: float | None = None
        self._now: QualityMetrics | None = None

    @property
    def baseline(self) -> BaselineQuality | None:
        """Return the frozen baseline quality, or None while flags are pending."""
        return self._baseline

    @property
    def last_time(self) -> float | None:
        """Return the time of the newest pushed sample, or None before any."""
        return self._last_time

    def push(self, times: np.ndarray, values: np.ndarray) -> None:
        """Take a chunk of raw ``times (k,)`` and ``values (k, n_channels)``.

        Times must be finite and strictly increase, within the chunk and after the last push. An
        empty chunk changes nothing. The input arrays are neither kept nor changed.
        """
        times, values = as_chunk(
            times,
            values,
            self._n_channels,
            self._last_time,
            "QualityTracker.push",
            "To recompute, build a new tracker",
        )
        if len(times) == 0:
            return
        if self.baseline_window is not None and self._baseline is None:
            self._collect(times, values)
        self._keep_tail(times, values)
        self._last_time = float(times[-1])
        self._now = None

    def now(self) -> QualityMetrics | None:
        """Return the metrics over ``newest − now_seconds < t ≤ newest``; None before any sample.

        The result is cached until the next non-empty push.
        """
        if self._last_time is None:
            return None
        if self._now is None:
            self._now = measure_quality(self._tail_values, self.layout, self.sfreq)
        return self._now

    def _collect(self, times: np.ndarray, values: np.ndarray) -> None:
        """Keep this chunk's baseline rows; freeze the flags at the first row with t ≥ end."""
        start, end = self.baseline_window.start, self.baseline_window.end
        self._pending.append(values[(times >= start) & (times < end)])
        if times[-1] >= end:
            self._freeze()

    def _freeze(self) -> None:
        rows = np.concatenate(self._pending)
        self._pending = []
        metrics = measure_quality(rows, self.layout, self.sfreq)
        if len(rows) < MIN_SAMPLES:
            logger.warning(
                "Baseline window %.1f–%.1f s holds %d samples; quality needs %d, so every pair is "
                "flagged bad",
                self.baseline_window.start,
                self.baseline_window.end,
                len(rows),
                MIN_SAMPLES,
            )
        flags = flag_pairs(metrics, self.thresholds)
        self._baseline = BaselineQuality(self.baseline_window, metrics, self.thresholds, flags)

    def _keep_tail(self, times: np.ndarray, values: np.ndarray) -> None:
        """Keep the rows within ``now_seconds`` of the newest, trimming each side before joining."""
        cutoff = times[-1] - self.now_seconds
        old = self._tail_times > cutoff
        new = times > cutoff
        self._tail_times = np.concatenate([self._tail_times[old], times[new]])
        self._tail_values = np.concatenate([self._tail_values[old], values[new]])


def _layout(channels: Sequence[ChannelInfo]) -> WavelengthColumns:
    try:
        layout = wavelength_columns(channels)
    except ValueError as error:
        raise StageUnavailable(str(error)) from error
    if not layout.pairs:
        raise StageUnavailable(
            "No intensity channels: quality needs channels named like 'S1_D1 760'"
        )
    if len(layout.wavelengths_nm) < 2:
        listed = ", ".join(f"{nm:g} nm" for nm in layout.wavelengths_nm)
        raise StageUnavailable(
            "The scalp-coupling index needs two or more wavelengths per pair; this source has "
            f"{listed} only"
        )
    return layout


def _check_rate(sfreq: float) -> None:
    if not sfreq > 2 * SCI_BAND_HZ[1]:
        low, high = SCI_BAND_HZ
        raise StageUnavailable(
            f"Quality needs a sample rate above {2 * high:g} Hz for the {low:g}–{high:g} Hz "
            f"cardiac band; this source has {sfreq:g} Hz"
        )
