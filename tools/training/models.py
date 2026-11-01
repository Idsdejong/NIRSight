"""Model kinds: fixed, documented settings, one factory per kind.

Every feature model is an sklearn pipeline ``SimpleImputer(keep_empty_features=True) →
StandardScaler → model``, so a NaN feature (a bad pair, a short window) is filled with its
training mean. Settings are fixed and the seed is passed in, so the same data give the same model.

To add a model kind: a factory ``seed -> unfitted model`` and an entry in ``MODEL_KINDS``, with
its identifier in the runtime's classify/models.py. The model must keep the imputer, so NaN
features work. A boundary test checks that training and runtime support the same kinds.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

from fnirs_analyses.classify.models import Classifier


class TrainableClassifier(Classifier, Protocol):
    """An inference model that can also be fitted on window features."""

    def fit(self, features: np.ndarray, classes: np.ndarray) -> object:
        """Fit on features ``(n, n_features)`` and class indices ``(n,)``."""
        ...


ModelFactory = Callable[[int], TrainableClassifier]


def _with_imputer(model: object) -> Pipeline:
    return make_pipeline(SimpleImputer(keep_empty_features=True), StandardScaler(), model)


def _lda(seed: int) -> TrainableClassifier:
    return _with_imputer(LinearDiscriminantAnalysis(solver="lsqr", shrinkage="auto"))


def _svm(seed: int) -> TrainableClassifier:
    # SVC(probability=True) is deprecated in sklearn 1.9; this is its replacement: Platt scaling
    # fitted over 5 stratified folds, then one SVC on all the data.
    svm = SVC(kernel="linear", C=1.0, random_state=seed)
    return _with_imputer(CalibratedClassifierCV(svm, method="sigmoid", cv=5, ensemble=False))


def _logreg(seed: int) -> TrainableClassifier:
    return _with_imputer(LogisticRegression(C=1.0, max_iter=1000, random_state=seed))


def _xgboost(seed: int) -> TrainableClassifier:
    # Imported here so that loading the package doesn't load xgboost. One thread keeps it
    # deterministic and stops it starting a thread pool next to the session.
    from xgboost import XGBClassifier

    return _with_imputer(
        XGBClassifier(
            n_estimators=200,
            max_depth=3,
            learning_rate=0.1,
            tree_method="hist",
            n_jobs=1,
            random_state=seed,
        )
    )


MODEL_KINDS: dict[str, ModelFactory] = {
    "lda": _lda,
    "svm": _svm,
    "logreg": _logreg,
    "xgboost": _xgboost,
}


def make_model(kind: str, seed: int) -> TrainableClassifier:
    """Return an unfitted model of ``kind``; raise ``ValueError`` naming the known kinds."""
    if kind not in MODEL_KINDS:
        raise ValueError(f"Unknown model kind {kind!r}; use one of {', '.join(MODEL_KINDS)}")
    return MODEL_KINDS[kind](seed)


def fit_model(
    kind: str, features: np.ndarray, classes: np.ndarray, n_classes: int, seed: int
) -> TrainableClassifier:
    """Return a model of ``kind`` fitted on features ``(n, n_features)`` and class indices ``(n,)``.

    Every class in ``[0, n_classes)`` must occur, so the probability columns are the classes in
    index order.
    """
    features = np.asarray(features, dtype=np.float64)
    classes = np.asarray(classes)
    if features.ndim != 2 or classes.shape != (len(features),):
        raise ValueError(
            f"fit_model: expected features (n, f) and classes (n,); got {features.shape} and "
            f"{classes.shape}"
        )
    if np.any((classes < 0) | (classes >= n_classes)):
        raise ValueError(f"fit_model: class indices must lie in [0, {n_classes})")
    counts = np.bincount(classes.astype(np.intp), minlength=n_classes)
    for index, count in enumerate(counts):
        if count == 0:
            raise ValueError(
                f"Class {index} has no training windows; add runs that contain it or drop it "
                "from the task"
            )
    model = make_model(kind, seed)
    model.fit(features, classes)
    return model
