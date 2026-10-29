"""The feature stream: raw chunks in, the features of each completed window out.

Training and the live model both use it, so a window's features are the same numbers in both: the
pipeline is causal (rule 1) and the grid is one expression.
"""

from __future__ import annotations

import numpy as np

from fnirs_analyses.classify.features import FeatureInput, extract
from fnirs_analyses.classify.windows import (
    WindowSpec,
    first_index_after,
    grid_ends,
    window_bounds,
)
from fnirs_analyses.core.baseline import BaselineWindow
from fnirs_analyses.processing.base import PipelineContext, StageUnavailable
from fnirs_analyses.processing.pipeline import Pipeline
from fnirs_analyses.processing.presets import Preset


class FeatureStream:
    """Raw chunks in; the features of each window completed so far out.

    Builds ``preset``'s pipeline in ``context`` (whose baseline must be known), keeps the input
    tap's columns for the windows still to come, and cuts windows on the grid
    ``first_end + k · step``. ``after_seconds`` skips ends ≤ it (a rebuild after issued
    predictions).

    Raise ``ValueError`` without a baseline window or when the tap lacks an input channel,
    ``StageUnavailable`` when the data can't reach the tap, and ``NotImplementedError`` for a
    preset with placeholder methods.
    """

    def __init__(
        self,
        preset: Preset,
        feature_input: FeatureInput,
        window: WindowSpec,
        context: PipelineContext,
        *,
        after_seconds: float | None = None,
    ) -> None:
        if context.baseline is None:
            raise ValueError(
                "FeatureStream needs a baseline window; build it once the window resolves"
            )
        self._pipeline = Pipeline.build(preset, context)
        tap = feature_input.tap
        if tap not in self._pipeline.taps:
            raise StageUnavailable(self._pipeline.unavailable[tap])
        columns = {channel.name: i for i, channel in enumerate(self._pipeline.tap(tap).channels)}
        missing = [name for name in feature_input.channels if name not in columns]
        if missing:
            raise ValueError(f"The {tap} tap lacks channels: {', '.join(missing)}")
        self._input = feature_input
        self._columns = np.array([columns[name] for name in feature_input.channels], dtype=np.intp)
        self._window = window
        self._baseline = context.baseline
        self._first_end = window.first_end(context.baseline.end)
        self._next_index = (
            0
            if after_seconds is None
            else first_index_after(self._first_end, window.step_seconds, after_seconds)
        )
        self._tail_times = np.empty(0)
        self._tail_values = np.empty((0, len(self._columns)))

    @property
    def baseline(self) -> BaselineWindow:
        """Return the baseline window the pipeline was built with."""
        return self._baseline

    @property
    def first_end_seconds(self) -> float:
        """Return the first grid end in s (``WindowSpec.first_end`` of the baseline end)."""
        return self._first_end

    @property
    def names(self) -> tuple[str, ...]:
        """Return the feature names, in column order."""
        return self._input.names()

    def push(self, times: np.ndarray, values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Push raw ``times (k,)`` and ``values (k, n_channels)``.

        Return the ends this chunk completed, ``(m,)`` s, and their features
        ``(m, n_features)``, in the order of ``names``.
        """
        rows = self._pipeline.push(times, values)[self._input.tap][:, self._columns]
        times = np.asarray(times, dtype=np.float64)
        n_features = len(self._input.channels) * len(self._input.features)
        if len(times) == 0:
            return np.empty(0), np.empty((0, n_features))
        self._tail_times = np.concatenate([self._tail_times, times])
        self._tail_values = np.concatenate([self._tail_values, rows])
        step, width = self._window.step_seconds, self._window.window_seconds
        ends = grid_ends(self._first_end, step, self._next_index, float(times[-1]))
        starts, stops = window_bounds(self._tail_times, ends, width)
        features = extract(self._tail_times, self._tail_values, starts, stops, self._input.features)
        self._next_index += len(ends)
        keep = self._tail_times >= self._first_end + self._next_index * step - width
        self._tail_times, self._tail_values = self._tail_times[keep], self._tail_values[keep]
        return ends, features
