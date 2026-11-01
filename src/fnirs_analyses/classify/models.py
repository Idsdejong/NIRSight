"""Inference contract and model identifiers accepted by serialized bundles.

Model factories and fitting live in tools/training/models.py. A bundle stores the fitted
third-party estimator, so loading and predicting do not depend on the repository's tools.
"""

from __future__ import annotations

from typing import Protocol

import numpy as np

MODEL_KINDS = ("lda", "svm", "logreg", "xgboost")


class Classifier(Protocol):
    """A fitted model returning probabilities in class-index order."""

    def predict_proba(self, features: np.ndarray) -> np.ndarray:
        """Return probabilities ``(n, n_classes)`` for features ``(n, n_features)``."""
        ...
