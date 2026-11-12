"""The tangent space of channel covariances: a window as a point on the SPD manifold, flattened.

Barachant et al. 2012 (IEEE TBME 59(4)); for fNIRS, Näher et al. 2025. A window's channel series
(``channel_series``, such as its 10 segment means per channel) give a covariance between channels
for each block of channels (HbO and HbR apart, so the covariance is block-diagonal), shrunk so it
is positive definite with few segments. Each block's covariances are mapped to the tangent space
at their Riemannian mean over the training windows, which a linear classifier reads.

It needs ``pyriemann`` (the ``riemann`` extra: ``uv sync --extra riemann``), imported when the step
is fitted or used, so the rest of the program runs without it.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin

from fnirs_analyses.classify.steps import channel_series

AUTO = "auto"  # Ledoit–Wolf shrinkage, chosen from the data


class TangentSpaceFeatures(TransformerMixin, BaseEstimator):
    """Each window's block covariances in the tangent space at the training mean.

    - ``features_per_channel``: each channel's series length (its features in the input).
    - ``blocks``: the channels in equal consecutive blocks, one covariance each: the measures, as
      a model's input holds every HbO channel, then every HbR channel.
    - ``shrinkage``: ``"auto"`` (Ledoit–Wolf) or a weight in [0, 1] towards the identity scaled
      by the mean variance: ``(1 − s) · C + s · tr(C) / c · I``.

    Each block gives ``c · (c + 1) / 2`` features. Each row is transformed alone.
    """

    def __init__(
        self,
        features_per_channel: int | None = None,
        blocks: int = 1,
        shrinkage: float | str = AUTO,
    ) -> None:
        self.features_per_channel = features_per_channel
        self.blocks = blocks
        self.shrinkage = shrinkage

    def fit(self, features: np.ndarray, classes: np.ndarray | None = None) -> TangentSpaceFeatures:
        """Fit each block's Riemannian mean on ``features (n, c · k)``; return itself."""
        from pyriemann.tangentspace import TangentSpace

        self.spaces_ = [
            TangentSpace(metric="riemann").fit(covariance)
            for covariance in self._covariances(features)
        ]
        return self

    def transform(self, features: np.ndarray) -> np.ndarray:
        """Return the tangent vectors ``(n, blocks · c_b (c_b + 1) / 2)`` of ``features``."""
        rows = []
        for row in np.asarray(features, dtype=np.float64):
            blocks = self._covariances(row[np.newaxis])
            vectors = [
                space.transform(covariance)
                for space, covariance in zip(self.spaces_, blocks, strict=True)
            ]
            rows.append(np.concatenate(vectors, axis=1)[0])
        return np.array(rows)

    def _covariances(self, features: np.ndarray) -> list[np.ndarray]:
        """Return each block's shrunk covariances ``(n, c_b, c_b)``."""
        from pyriemann.geometry.covariance import covariances

        series = channel_series(features, self.features_per_channel)
        n_channels = series.shape[1]
        if self.blocks < 1 or n_channels % self.blocks:
            raise ValueError(
                f"{n_channels} channels don't split into {self.blocks} equal blocks; set blocks "
                "to the input's number of measures"
            )
        size = n_channels // self.blocks
        parts = [series[:, start : start + size] for start in range(0, n_channels, size)]
        if self.shrinkage == AUTO:
            return [covariances(part, estimator="lwf") for part in parts]
        return [_shrunk(covariances(part, estimator="scm"), self.shrinkage) for part in parts]


def _shrunk(covariance: np.ndarray, weight: Any) -> np.ndarray:
    """Return ``(1 − w) · C + w · tr(C) / c · I`` for covariances ``(n, c, c)``."""
    weight = float(weight)
    if not 0 <= weight <= 1:
        raise ValueError(f"The shrinkage must be 'auto' or a weight in [0, 1]; got {weight}")
    size = covariance.shape[-1]
    scale = np.trace(covariance, axis1=1, axis2=2) / size
    return (1 - weight) * covariance + weight * scale[:, np.newaxis, np.newaxis] * np.eye(size)
