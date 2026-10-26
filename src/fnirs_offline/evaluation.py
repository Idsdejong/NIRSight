"""Metrics, fold aggregation, and comparison reporting."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

from .config import FINGER_NAMES


@dataclass(slots=True)
class FoldResult:
    fold: int
    accuracy: float
    f1: float
    confusion_matrix: np.ndarray
    per_class_accuracy: dict[str, float]
    per_subject_accuracy: dict[str, float]
    n_samples: int

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["confusion_matrix"] = self.confusion_matrix.tolist()
        return result


@dataclass(slots=True)
class ExperimentResult:
    model_name: str
    folds: list[FoldResult] = field(default_factory=list)
    s25_result: FoldResult | None = None

    @property
    def mean_accuracy(self) -> float:
        if not self.folds:
            return float("nan")
        return float(np.mean([fold.accuracy for fold in self.folds]))

    @property
    def std_accuracy(self) -> float:
        return float(np.std([fold.accuracy for fold in self.folds])) if self.folds else float("nan")

    @property
    def mean_f1(self) -> float:
        return float(np.mean([fold.f1 for fold in self.folds])) if self.folds else float("nan")

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_name": self.model_name,
            "mean_accuracy": self.mean_accuracy,
            "std_accuracy": self.std_accuracy,
            "mean_f1": self.mean_f1,
            "folds": [fold.to_dict() for fold in self.folds],
            "s25_result": self.s25_result.to_dict() if self.s25_result else None,
        }


def evaluate_predictions(
    labels: np.ndarray,
    predictions: np.ndarray,
    *,
    fold: int = 0,
    subject_ids: np.ndarray | None = None,
) -> FoldResult:
    """Calculate balanced multiclass metrics for one fold or holdout."""

    from sklearn.metrics import accuracy_score, confusion_matrix, f1_score

    y_true = np.asarray(labels, dtype=np.int64)
    y_pred = np.asarray(predictions, dtype=np.int64)
    if y_true.shape != y_pred.shape:
        raise ValueError("labels and predictions must have identical shapes")
    matrix = confusion_matrix(y_true, y_pred, labels=np.arange(len(FINGER_NAMES)))
    denominators = matrix.sum(axis=1)
    class_scores = np.divide(
        np.diag(matrix),
        denominators,
        out=np.zeros(len(FINGER_NAMES), dtype=float),
        where=denominators > 0,
    )
    per_subject: dict[str, float] = {}
    if subject_ids is not None:
        subjects = np.asarray(subject_ids).astype(str)
        if len(subjects) != len(y_true):
            raise ValueError("subject_ids must have the same length as labels")
        for subject in np.unique(subjects):
            selected = subjects == subject
            per_subject[subject] = float(accuracy_score(y_true[selected], y_pred[selected]))

    return FoldResult(
        fold=fold,
        accuracy=float(accuracy_score(y_true, y_pred)),
        f1=float(f1_score(y_true, y_pred, average="macro", zero_division=0)),
        confusion_matrix=matrix,
        per_class_accuracy=dict(zip(FINGER_NAMES, class_scores, strict=True)),
        per_subject_accuracy=per_subject,
        n_samples=len(y_true),
    )


def comparison_table(results: list[ExperimentResult]):
    """Return one row per model, keeping S25 separate from cross-validation."""

    import pandas as pd

    return pd.DataFrame(
        [
            {
                "model": result.model_name,
                "cv_accuracy_mean": result.mean_accuracy,
                "cv_accuracy_std": result.std_accuracy,
                "cv_macro_f1_mean": result.mean_f1,
                "s25_accuracy": (
                    result.s25_result.accuracy if result.s25_result is not None else np.nan
                ),
                "s25_macro_f1": result.s25_result.f1 if result.s25_result is not None else np.nan,
            }
            for result in results
        ]
    )
