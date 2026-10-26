"""XGBoost classifier and feature-importance helpers."""

from __future__ import annotations

import numpy as np


def create_xgboost(
    *,
    n_estimators: int = 300,
    max_depth: int = 5,
    learning_rate: float = 0.05,
    random_state: int = 42,
    n_jobs: int = -1,
):
    """Build a deterministic five-class XGBoost model."""

    from xgboost import XGBClassifier

    return XGBClassifier(
        objective="multi:softprob",
        num_class=5,
        n_estimators=n_estimators,
        max_depth=max_depth,
        learning_rate=learning_rate,
        subsample=0.8,
        colsample_bytree=0.8,
        eval_metric="mlogloss",
        random_state=random_state,
        n_jobs=n_jobs,
    )


def train_xgboost(features: np.ndarray, labels: np.ndarray, **kwargs):
    model = create_xgboost(**kwargs)
    return model.fit(features, labels)


def predict_xgboost(model, features: np.ndarray) -> np.ndarray:
    return np.asarray(model.predict(features), dtype=np.int64)


def get_feature_importance(model) -> np.ndarray:
    if not hasattr(model, "feature_importances_"):
        raise TypeError("model does not expose feature_importances_")
    return np.asarray(model.feature_importances_, dtype=float)
