"""Estimator steps the program ships, so a model that uses them loads and runs in the app.

A model's estimator is pickled into its ``.joblib`` file, so every step in it must be importable
where the app runs: from scikit-learn, xgboost, or here. Each is a scikit-learn transformer.

The input is a model's feature rows, channel-major as ``FeatureInput.names()`` gives them:
``features_per_channel`` columns per channel. ``channel_series`` reads them as
``(windows, channels, features_per_channel)``, which the steps that need a channel's features
together (spatial PCA, MiniRocket, the tangent space) use. The rows are filled in first: an
estimator starts with ``SimpleImputer``.

- ``SpatialPCA`` (here): the first principal components across channels, removed per feature.
- ``BalancedClasses`` (here): a classifier fitted so that every class weighs the same.
- ``MiniRocket`` (``minirocket.py``): random convolution features of each window's segments.
- ``TangentSpaceFeatures`` (``riemann.py``): the window's channel covariance in the tangent space.
"""

from __future__ import annotations

import numpy as np
from sklearn.base import BaseEstimator, ClassifierMixin, TransformerMixin, clone
from sklearn.utils.class_weight import compute_sample_weight


def channel_series(features: np.ndarray, features_per_channel: int | None) -> np.ndarray:
    """Return feature rows ``(n, c · k)`` as ``(n, c, k)``, ``k = features_per_channel``: each
    channel's features in their order, such as its segment means in time order.

    Raise ``ValueError`` when ``k`` isn't set or doesn't divide the columns.
    """
    features = np.asarray(features, dtype=np.float64)
    if features_per_channel is None or features_per_channel < 1:
        raise ValueError(
            "Set features_per_channel, the features each channel has in the model's input"
        )
    if features.ndim != 2 or features.shape[1] % features_per_channel:
        raise ValueError(
            f"Feature rows {features.shape} don't hold {features_per_channel} features per "
            "channel; set features_per_channel to the input's"
        )
    return features.reshape(len(features), -1, features_per_channel)


class SpatialPCA(TransformerMixin, BaseEstimator):
    """Each feature's rows with their first ``components`` principal components across channels
    removed (Zhang et al. 2005): a pattern every channel shares, such as systemic physiology.

    For feature ``f``, the block ``(n, channels)`` of its columns is centred on its training mean;
    the components are fitted on the training windows of class ``fit_class`` (None: every
    window), as the rest windows hold no response to keep. A row loses its projection on them:
    ``x − ((x − μ) V) Vᵀ``. Each row is transformed alone, so it doesn't depend on the batch.
    """

    def __init__(
        self,
        components: int = 1,
        features_per_channel: int | None = None,
        fit_class: int | None = None,
    ) -> None:
        self.components = components
        self.features_per_channel = features_per_channel
        self.fit_class = fit_class

    def fit(self, features: np.ndarray, classes: np.ndarray | None = None) -> SpatialPCA:
        """Fit the components on ``features (n, c · k)`` of ``classes (n,)``; return itself."""
        series = channel_series(features, self.features_per_channel)
        if self.fit_class is not None:
            if classes is None:
                raise ValueError("SpatialPCA fits on one class's windows; give the classes")
            series = series[np.asarray(classes) == self.fit_class]
        n_windows, n_channels, _ = series.shape
        if not 0 <= self.components < min(n_windows, n_channels):
            raise ValueError(
                f"SpatialPCA can remove 0 to {min(n_windows, n_channels) - 1} components of "
                f"{n_windows} windows × {n_channels} channels; got {self.components}"
            )
        self.means_ = series.mean(axis=0).T  # (k, c)
        self.components_ = np.stack(
            [
                np.linalg.svd(series[:, :, feature] - mean, full_matrices=False)[2][
                    : self.components
                ]
                for feature, mean in enumerate(self.means_)
            ]
        )  # (k, components, c)
        return self

    def transform(self, features: np.ndarray) -> np.ndarray:
        """Return ``features (n, c · k)`` with the components removed, in the same layout."""
        series = channel_series(features, self.features_per_channel)
        out = np.empty_like(series)
        for row, window in enumerate(series):
            for feature, (mean, vectors) in enumerate(
                zip(self.means_, self.components_, strict=True)
            ):
                values = window[:, feature]
                out[row, :, feature] = values - ((values - mean) @ vectors.T) @ vectors
        return out.reshape(len(series), -1)


class BalancedClasses(ClassifierMixin, BaseEstimator):
    """``estimator`` fitted so that every class weighs the same in total, for a model without a
    ``class_weight`` of its own.

    An estimator with ``priors`` (LDA) gets equal priors; any other is fitted with balanced
    sample weights (``n / (k · n_class)``, as ``class_weight="balanced"``), such as XGBoost.
    """

    def __init__(self, estimator: object = None) -> None:
        self.estimator = estimator

    def fit(self, features: np.ndarray, classes: np.ndarray) -> BalancedClasses:
        """Fit a clone of the estimator on ``features (n, f)`` of ``classes (n,)``; return
        itself."""
        if self.estimator is None:
            raise ValueError("BalancedClasses needs an estimator")
        fitted = clone(self.estimator)
        present = np.unique(classes)
        if "priors" in fitted.get_params(deep=False):
            fitted.set_params(priors=np.full(len(present), 1.0 / len(present)))
            fitted.fit(features, classes)
        else:
            fitted.fit(features, classes, sample_weight=compute_sample_weight("balanced", classes))
        self.estimator_ = fitted
        self.classes_ = fitted.classes_
        return self

    def predict_proba(self, features: np.ndarray) -> np.ndarray:
        """Return the fitted estimator's probabilities, columns in ``classes_`` order."""
        return self.estimator_.predict_proba(features)

    def predict(self, features: np.ndarray) -> np.ndarray:
        """Return the fitted estimator's classes."""
        return self.estimator_.predict(features)
