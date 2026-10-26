"""RBF support-vector classifier."""

from __future__ import annotations

import numpy as np


def create_svm(*, c: float = 1.0, gamma: str | float = "scale", random_state: int = 42):
    """Build a leakage-safe standardized RBF SVM pipeline."""

    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.svm import SVC

    return Pipeline(
        [
            ("scaler", StandardScaler()),
            (
                "classifier",
                SVC(
                    C=c,
                    gamma=gamma,
                    kernel="rbf",
                    class_weight="balanced",
                    random_state=random_state,
                ),
            ),
        ]
    )


def train_svm(features: np.ndarray, labels: np.ndarray, **kwargs):
    model = create_svm(**kwargs)
    return model.fit(features, labels)


def predict_svm(model, features: np.ndarray) -> np.ndarray:
    return np.asarray(model.predict(features), dtype=np.int64)
