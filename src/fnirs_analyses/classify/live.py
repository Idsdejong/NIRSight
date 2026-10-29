"""The live model: a bundle predicting on a session's raw chunks.

It owns a ``FeatureStream`` built from the bundle's preset in the session's context, so its
windows and features are those of training. Each completed window gives one prediction, appended
to a ``PredictionLog`` and never revised.
"""

from __future__ import annotations

import math
from collections.abc import Collection

import numpy as np

from fnirs_analyses.classify.bundle import Bundle
from fnirs_analyses.classify.feature_stream import FeatureStream
from fnirs_analyses.classify.predictions import PredictionLog, Predictions
from fnirs_analyses.core.baseline import BaselineWindow
from fnirs_analyses.processing.base import PipelineContext


class LiveModel:
    """A bundle predicting live: its own pipeline from the bundle's preset, windows on the grid,
    one prediction per completed window, appended to ``log`` and never revised.

    Build it once the baseline window is known. A rebuild (a new window, unblocked) gets the
    previous log and the raw history again; only ends after the log's last end are issued.
    Raises what ``FeatureStream`` raises.
    """

    def __init__(
        self, bundle: Bundle, context: PipelineContext, *, log: PredictionLog | None = None
    ) -> None:
        info = bundle.info
        self._bundle = bundle
        self._log = PredictionLog(len(info.classes)) if log is None else log
        self._stream = FeatureStream(
            info.preset,
            info.feature_input,
            info.window,
            context,
            after_seconds=self._log.last_end,
        )
        self._mask = np.zeros(len(info.feature_input.names()), dtype=bool)

    @property
    def bundle(self) -> Bundle:
        """Return the bundle."""
        return self._bundle

    @property
    def window(self) -> BaselineWindow:
        """Return the baseline window the model's pipeline was built with."""
        return self._stream.baseline

    @property
    def first_end_seconds(self) -> float:
        """Return the first grid end in s (``WindowSpec.first_end`` of the baseline end)."""
        return self._stream.first_end_seconds

    @property
    def log(self) -> PredictionLog:
        """Return the log of every prediction issued, by this model and those before it."""
        return self._log

    def set_imputed_pairs(self, pairs: Collection[str]) -> None:
        """Make the features of these pairs NaN from the next push on, for the imputer to fill."""
        self._mask = self._bundle.info.feature_input.pair_mask(pairs)

    def push(
        self,
        times: np.ndarray,
        values: np.ndarray,
        *,
        arrival_times: np.ndarray | None = None,
        now: float = math.nan,
    ) -> Predictions:
        """Push raw ``times (k,)`` and ``values (k, n_channels)``.

        Return the predictions this chunk completed, also appended to the log. ``arrival_times``
        ``(k,)`` and ``now`` are on the session clock; the lag of a prediction is ``now`` minus
        the arrival of the first sample with ``t ≥ e``. Without them the lag is NaN.
        """
        ends, features = self._stream.push(times, values)
        if len(ends) == 0:
            return Predictions.empty(self._log.n_classes)
        if self._mask.any():
            features = features.copy()
            features[:, self._mask] = np.nan
        probabilities = self._bundle.predict_proba(features)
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
