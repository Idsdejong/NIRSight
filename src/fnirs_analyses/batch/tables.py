"""The batch's tables: pure row builders and an appending CSV writer.

A window is named ``<run>#<k>``, ``k`` its index on the run's grid, in every table. Rows are dicts
keyed by column; a missing column is written empty, and so is a NaN or infinite number, as in a
recording's predictions.csv.
"""

from __future__ import annotations

import csv
import json
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from fnirs_analyses.classify.evaluation import Fold, RunScores
from fnirs_analyses.classify.predictions import Predictions, prediction_columns, prediction_rows
from fnirs_analyses.classify.tasks import NO_CLASS, Classes
from fnirs_analyses.classify.training import RunFeatures
from fnirs_analyses.core.triggers import Trigger

Row = Mapping[str, object]

NO_LABEL = -1  # no trigger in force yet


@dataclass(frozen=True, slots=True)
class Result:
    """What one candidate × task × fold × seed gave: its keys, the training size, the scores (None
    after an error) and the error text."""

    candidate: str
    task: str
    evaluation: str
    seed: int
    fold: Fold
    n_train_windows: int
    scores: RunScores | None
    error: str = ""


def window_ids(run: str, count: int) -> list[str]:
    """Return ``"<run>#<k>"`` for ``k`` in ``range(count)``."""
    return [f"{run}#{k}" for k in range(count)]


def class_columns(prefix: str, classes: Sequence[Classes]) -> tuple[str, ...]:
    """Return ``"<prefix>(<class>)"`` per class name over all tasks, first occurrence first."""
    names = dict.fromkeys(name for task in classes for name in task.names)
    return tuple(f"{prefix}({name})" for name in names)


def label_values(triggers: Sequence[Trigger], ends: np.ndarray, delay_seconds: float) -> np.ndarray:
    """Return the trigger value in force at ``e − D`` per end, ``(m,)`` int; ``NO_LABEL`` before
    the first trigger."""
    if not len(triggers):
        return np.full(len(ends), NO_LABEL, dtype=np.int64)
    times = np.array([trigger.time for trigger in triggers], dtype=np.float64)
    values = np.array([trigger.value for trigger in triggers], dtype=np.int64)
    index = np.searchsorted(times, np.asarray(ends) - delay_seconds, side="right") - 1
    return np.where(index >= 0, values[np.maximum(index, 0)], NO_LABEL)


def feature_columns(task_names: Sequence[str], feature_names: Sequence[str]) -> tuple[str, ...]:
    """Return the features table's columns: the window, its label, a class per task, the
    features."""
    classes = tuple(f"class({name})" for name in task_names)
    return ("window_id", "group", "run", "end_seconds", "label", *classes, *feature_names)


def feature_rows(
    group: str,
    features: RunFeatures,
    labels: np.ndarray,
    classes: Mapping[str, np.ndarray],
    task_classes: Mapping[str, Classes],
    feature_names: Sequence[str],
) -> list[dict[str, object]]:
    """Return a row per window of the run: ``labels`` the raw value at ``e − D`` and ``classes``
    the class index per window for each task, by task name."""
    rows = []
    ids = window_ids(features.run, len(features.ends))
    for i, (window_id, end) in enumerate(zip(ids, features.ends, strict=True)):
        row: dict[str, object] = {
            "window_id": window_id,
            "group": group,
            "run": features.run,
            "end_seconds": float(end),
            "label": "" if labels[i] == NO_LABEL else int(labels[i]),
        }
        for task, indices in classes.items():
            row[f"class({task})"] = _class_name(task_classes[task], int(indices[i]))
        row.update(zip(feature_names, map(float, features.features[i]), strict=True))
        rows.append(row)
    return rows


FOLD_COLUMNS = ("task", "fold", "role", "window_id")


def fold_rows(
    task: str, fold: Fold, train: Mapping[str, np.ndarray], test_count: int
) -> list[dict[str, object]]:
    """Return a row per window of the fold: the training windows a model is fitted on (``train``
    maps each training run to the indices of its used windows) and every test window."""
    rows = [
        {"task": task, "fold": fold.name, "role": "train", "window_id": f"{run}#{int(k)}"}
        for run in fold.train
        for k in train[run]
    ]
    rows += [
        {"task": task, "fold": fold.name, "role": "test", "window_id": window_id}
        for window_id in window_ids(fold.test, test_count)
    ]
    return rows


def prediction_table_columns(all_classes: Sequence[Classes]) -> tuple[str, ...]:
    """Return the predictions table's columns, with a probability column per class of any task."""
    # The columns every predictions table starts with; the probabilities follow per class of any
    # task, since tasks differ in their classes.
    leading = prediction_columns(())
    return (
        "candidate",
        "task",
        "evaluation",
        "seed",
        "group",
        "fold",
        "run",
        "window_id",
        *leading,
        *class_columns("P", all_classes),
        "expected",
    )


def prediction_table_rows(
    result: Result, predictions: Predictions, classes: Classes, expected: np.ndarray
) -> list[dict[str, object]]:
    """Return a row per test prediction: the result's keys, the prediction and the expected class
    (empty where not scored)."""
    columns = prediction_columns(classes.names)
    fold = result.fold
    ids = window_ids(fold.test, len(predictions))
    rows = []
    for window_id, values, index in zip(
        ids, prediction_rows(predictions, classes.names), expected, strict=True
    ):
        rows.append(
            {
                **_keys(result),
                "run": fold.test,
                "window_id": window_id,
                **dict(zip(columns, values, strict=True)),
                "expected": _class_name(classes, int(index)),
            }
        )
    return rows


SCORE_COLUMNS = (
    "n_predictions",
    "n_scored",
    "accuracy",
    "balanced_accuracy",
    "chance",
    "blocks_right",
    "blocks_completed",
    "median_switch_seconds",
    "switches_per_minute",
    "uncertain_share",
    "min_label_margin_seconds",
)


def result_columns(all_classes: Sequence[Classes]) -> tuple[str, ...]:
    """Return the results table's columns, with a recall column per class of any task."""
    return (
        "candidate",
        "task",
        "evaluation",
        "seed",
        "group",
        "fold",
        "test_run",
        "train_runs",
        "n_train_windows",
        *SCORE_COLUMNS,
        *class_columns("recall", all_classes),
        "confusion",
        "error",
    )


def result_row(result: Result, classes: Classes) -> dict[str, object]:
    """Return the results row of one candidate × task × fold × seed."""
    row: dict[str, object] = {
        **_keys(result),
        "test_run": result.fold.test,
        "train_runs": " ".join(result.fold.train),
        "n_train_windows": result.n_train_windows,
        "error": result.error,
    }
    scores = result.scores
    if scores is None:
        return row
    row.update({column: getattr(scores, column) for column in SCORE_COLUMNS})
    row.update(
        {f"recall({name})": value for name, value in zip(classes.names, scores.recall, strict=True)}
    )
    row["confusion"] = json.dumps([list(line) for line in scores.confusion])
    return row


class CsvTable:
    """A CSV file with fixed columns that rows are appended to; creating it writes the header."""

    def __init__(self, path: Path, columns: Sequence[str]) -> None:
        self.path = path
        self.columns = tuple(columns)
        with path.open("w", newline="", encoding="utf-8") as file:
            csv.writer(file).writerow(self.columns)

    def append(self, rows: Iterable[Row]) -> None:
        """Append ``rows``; a column a row lacks is empty, and an unknown column is an error."""
        with self.path.open("a", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, self.columns, restval="")
            writer.writerows({key: _cell(value) for key, value in row.items()} for row in rows)


def _keys(result: Result) -> dict[str, object]:
    return {
        "candidate": result.candidate,
        "task": result.task,
        "evaluation": result.evaluation,
        "seed": result.seed,
        "group": result.fold.group,
        "fold": result.fold.name,
    }


def _class_name(classes: Classes, index: int) -> str:
    return "" if index == NO_CLASS else classes.names[index]


def _cell(value: object) -> object:
    if isinstance(value, float | np.floating) and not math.isfinite(value):
        return ""
    return value
