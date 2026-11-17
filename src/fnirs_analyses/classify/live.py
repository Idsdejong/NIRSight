"""The live model: a model predicting on the rows of the session's tap it reads.

It has no pipeline of its own: the session's view pipeline computes the signal shown, and the
model classifies that signal. A ``WindowCutter`` cuts the windows, as in training. Each completed
window gives one prediction, appended to a ``PredictionLog`` and never revised. A model never
predicts over its training data: on a recording it was trained on, it starts at
``ModelInfo.held_out_from``.

With markers, a model predicts only during trials: on the ends whose marker in force has a name in
one of its classes (``windows.in_trial``), the windows it was trained on. A window still holds the
W s before its end, so one early in a trial reads some of the time before the onset, as in
training. Without markers it predicts on every end.
"""

from __future__ import annotations

import math
from collections.abc import Collection, Sequence

import numpy as np

from fnirs_analyses.classify.feature_stream import WindowCutter
from fnirs_analyses.classify.model import Model
from fnirs_analyses.classify.predictions import PredictionLog, Predictions
from fnirs_analyses.classify.windows import in_trial
from fnirs_analyses.core.channels import ChannelInfo
from fnirs_analyses.core.events import Marker


class LiveModel:
    """A model predicting live on a tap's rows: windows on the grid from ``baseline_end``, one
    prediction per completed window, appended to ``log`` and never revised.

    ``tap_channels`` are the channels of the tap the model reads, in column order. Only ends
    ``≥ from_seconds`` are issued (held-out time: the end of the recording's trained span + W).
    ``push`` with markers issues only the ends in a trial. A rebuild (a new baseline window, a
    recomputed signal, unblocked) gets the previous log and the tap's history again; only ends
    after the log's last end are issued. Raises what ``WindowCutter`` raises.
    """

    def __init__(
        self,
        model: Model,
        tap_channels: Sequence[ChannelInfo],
        baseline_end: float,
        *,
        log: PredictionLog | None = None,
        from_seconds: float | None = None,
    ) -> None:
        info = model.info
        self._model = model
        self._log = PredictionLog(len(info.classes)) if log is None else log
        starts = [] if from_seconds is None else [from_seconds]
        if self._log.last_end is not None:
            starts.append(math.nextafter(self._log.last_end, math.inf))  # every end > last_end
        self._cutter = WindowCutter(
            info.feature_input,
            info.window,
            tap_channels,
            baseline_end,
            from_seconds=max(starts, default=None),
        )
        self._mask = np.zeros(len(info.feature_input.names()), dtype=bool)

    @property
    def model(self) -> Model:
        """Return the model."""
        return self._model

    @property
    def first_end_seconds(self) -> float:
        """Return the first grid end in s (``WindowSpec.first_end`` of the baseline end)."""
        return self._cutter.first_end_seconds

    @property
    def log(self) -> PredictionLog:
        """Return the log of every prediction issued, by this model and those before it."""
        return self._log

    def set_imputed_pairs(self, pairs: Collection[str]) -> None:
        """Make the features of these pairs NaN from the next push on, for the imputer to fill."""
        self._mask = self._model.info.feature_input.pair_mask(pairs)

    def push(
        self,
        times: np.ndarray,
        rows: np.ndarray,
        *,
        arrival_times: np.ndarray | None = None,
        now: float = math.nan,
        markers: Sequence[Marker] | None = None,
    ) -> Predictions:
        """Push the tap's ``times (k,)`` and ``rows (k, n_tap_channels)``.

        Return the predictions this chunk completed, also appended to the log. ``arrival_times``
        ``(k,)`` and ``now`` are on the session clock; the lag of a prediction is ``now`` minus
        the arrival of the first sample with ``t ≥ e``. Without them the lag is NaN.

        ``markers`` (translated, in time order) limit the predictions to the ends in a trial; the
        others are skipped for good. None predicts on every end.
        """
        ends, features = self._cutter.push(times, rows)
        if markers is not None and len(ends):
            keep = in_trial(self._model.info.classes, markers, ends)
            ends, features = ends[keep], features[keep]
        if len(ends) == 0:
            return Predictions.empty(self._log.n_classes)
        if self._mask.any():
            features = features.copy()
            features[:, self._mask] = np.nan
        probabilities = self._model.predict_proba(features)
        predictions = Predictions(
            ends,
            probabilities,
            np.full(len(ends), now),
            self._lag(np.asarray(times, dtype=np.float64), ends, arrival_times, now),
        )
        self._log.append(predictions)
        return predictions

    @staticmethod
    def _lag(
        times: np.ndarray, ends: np.ndarray, arrival_times: np.ndarray | None, now: float
    ) -> np.ndarray:
        if arrival_times is None:
            return np.full(len(ends), np.nan)
        # Every end up to the previous push's newest sample was issued then, so the sample that
        # completes each of these ends is in this chunk.
        completing = np.searchsorted(times, ends, side="left")
        return now - np.asarray(arrival_times, dtype=np.float64)[completing]
