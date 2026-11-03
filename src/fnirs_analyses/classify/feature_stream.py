"""The window cutter: a tap's rows in, the features of each completed window out.

Training and the live model both use it on the rows of the tap a model reads, so a window's
features are the same numbers in both: the pipeline is causal (rule 1) and the grid is one
expression.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from fnirs_analyses.classify.features import FeatureInput, extract
from fnirs_analyses.classify.windows import (
    WindowSpec,
    first_index_from,
    grid_ends,
    window_bounds,
)
from fnirs_analyses.core.channels import ChannelInfo


class WindowCutter:
    """A tap's rows in; the features of each window completed so far out.

    ``tap_channels`` are the tap's channels, in column order. The cutter keeps the input
    channels' columns for the windows still to come and cuts windows on the grid
    ``first_end + k · step``, from the baseline window's end. ``from_seconds`` skips the ends
    before it (held-out time, or a rebuild after issued predictions).

    Raise ``ValueError`` when the tap lacks an input channel.
    """

    def __init__(
        self,
        feature_input: FeatureInput,
        window: WindowSpec,
        tap_channels: Sequence[ChannelInfo],
        baseline_end: float,
        *,
        from_seconds: float | None = None,
    ) -> None:
        columns = {channel.name: i for i, channel in enumerate(tap_channels)}
        missing = [name for name in feature_input.channels if name not in columns]
        if missing:
            raise ValueError(f"The {feature_input.tap} tap lacks channels: {', '.join(missing)}")
        self._input = feature_input
        self._columns = np.array([columns[name] for name in feature_input.channels], dtype=np.intp)
        self._window = window
        self._first_end = window.first_end(baseline_end)
        self._next_index = (
            0
            if from_seconds is None
            else first_index_from(self._first_end, window.step_seconds, from_seconds)
        )
        self._tail_times = np.empty(0)
        self._tail_values = np.empty((0, len(self._columns)))

    @property
    def first_end_seconds(self) -> float:
        """Return the first grid end in s (``WindowSpec.first_end`` of the baseline end)."""
        return self._first_end

    @property
    def names(self) -> tuple[str, ...]:
        """Return the feature names, in column order."""
        return self._input.names()

    def push(self, times: np.ndarray, rows: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Push the tap's ``times (k,)`` and ``rows (k, n_tap_channels)``.

        Return the ends this chunk completed, ``(m,)`` s, and their features
        ``(m, n_features)``, in the order of ``names``.
        """
        times = np.asarray(times, dtype=np.float64)
        n_features = len(self._input.channels) * len(self._input.features)
        if len(times) == 0:
            return np.empty(0), np.empty((0, n_features))
        self._tail_times = np.concatenate([self._tail_times, times])
        self._tail_values = np.concatenate([self._tail_values, rows[:, self._columns]])
        step, width = self._window.step_seconds, self._window.window_seconds
        ends = grid_ends(self._first_end, step, self._next_index, float(times[-1]))
        starts, stops = window_bounds(self._tail_times, ends, width)
        features = extract(self._tail_times, self._tail_values, starts, stops, self._input.features)
        self._next_index += len(ends)
        keep = self._tail_times >= self._first_end + self._next_index * step - width
        self._tail_times, self._tail_values = self._tail_times[keep], self._tail_values[keep]
        return ends, features
