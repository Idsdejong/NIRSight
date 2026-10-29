"""Tests for batch/tables.py: window IDs, the rows of each table and the CSV writer."""

from __future__ import annotations

import csv
import math
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.batch.tables import (
    NO_LABEL,
    CsvTable,
    Result,
    class_columns,
    feature_columns,
    feature_rows,
    fold_rows,
    label_values,
    prediction_table_columns,
    prediction_table_rows,
    result_columns,
    result_row,
    window_ids,
)
from fnirs_analyses.classify.evaluation import Fold, RunScores
from fnirs_analyses.classify.predictions import Predictions
from fnirs_analyses.classify.tasks import NO_CLASS, Task
from fnirs_analyses.classify.training import RunFeatures
from fnirs_analyses.core.triggers import Trigger
from tests.fnirs_analyses import helpers

PROTOCOL = helpers.SYNTHETIC_PROTOCOL
REST_VS_TASK = helpers.REST_VS_TASK.resolve(PROTOCOL)
ALL = Task.from_scheme("all", {"baseline": ["baseline"], "task": ["task"]}).resolve(PROTOCOL)
FOLD = Fold("S01", "S01", ("S01R1", "S01R2"), "S01R3")
SCORES = RunScores(
    n_predictions=3,
    n_scored=2,
    accuracy=0.5,
    balanced_accuracy=0.5,
    chance=0.5,
    recall=(1.0, 0.0),
    confusion=((1, 0), (1, 0)),
    blocks_right=1,
    blocks_completed=2,
    median_switch_seconds=math.nan,
    switches_per_minute=0.0,
    uncertain_share=0.0,
    min_label_margin_seconds=0.5,
)


def read(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def test_window_ids_and_class_columns() -> None:
    assert window_ids("S01R2", 3) == ["S01R2#0", "S01R2#1", "S01R2#2"]
    assert class_columns("P", [REST_VS_TASK, ALL]) == ("P(rest)", "P(task)", "P(baseline)")


def test_label_values_are_the_trigger_in_force_at_the_label_time() -> None:
    triggers = (Trigger(0.0, 1), Trigger(20.0, 3))

    found = label_values(triggers, np.array([4.0, 25.5, 30.5]), 5.0)

    np.testing.assert_array_equal(found, [NO_LABEL, 3, 3])
    np.testing.assert_array_equal(label_values((), np.array([30.5]), 5.0), [NO_LABEL])


def test_feature_rows() -> None:
    features = RunFeatures("S01R1", np.array([30.5, 31.5]), np.array([[1.0, np.nan], [3, 4]]), ())
    names = ("S1_D1 hbo mean", "S1_D1 hbo slope")

    rows = feature_rows(
        "S01",
        features,
        np.array([3, NO_LABEL]),
        {"rest vs task": np.array([1, NO_CLASS])},
        {"rest vs task": REST_VS_TASK},
        names,
    )

    assert feature_columns(["rest vs task"], names) == (
        "window_id",
        "group",
        "run",
        "end_seconds",
        "label",
        "class(rest vs task)",
        *names,
    )
    assert rows[0] == {
        "window_id": "S01R1#0",
        "group": "S01",
        "run": "S01R1",
        "end_seconds": 30.5,
        "label": 3,
        "class(rest vs task)": "task",
        "S1_D1 hbo mean": 1.0,
        "S1_D1 hbo slope": rows[0]["S1_D1 hbo slope"],
    }
    assert math.isnan(rows[0]["S1_D1 hbo slope"])
    assert (rows[1]["label"], rows[1]["class(rest vs task)"]) == ("", "")


def test_fold_rows_list_the_used_training_windows_and_every_test_window() -> None:
    rows = fold_rows("rest vs task", FOLD, {"S01R1": np.array([2, 3]), "S01R2": np.array([0])}, 2)

    assert [(row["role"], row["window_id"]) for row in rows] == [
        ("train", "S01R1#2"),
        ("train", "S01R1#3"),
        ("train", "S01R2#0"),
        ("test", "S01R3#0"),
        ("test", "S01R3#1"),
    ]
    assert {(row["task"], row["fold"]) for row in rows} == {("rest vs task", "S01")}


def test_prediction_rows_carry_the_keys_and_the_expected_class() -> None:
    n = 2
    predictions = Predictions(
        np.array([30.5, 31.5]),
        np.array([[0.25, 0.75], [0.6, 0.4]]),
        np.full(n, np.nan),
        np.full(n, np.nan),
    )
    result = Result("lda", "rest vs task", "last_run_held_out", 0, FOLD, 10, SCORES)

    rows = prediction_table_rows(result, predictions, REST_VS_TASK, np.array([1, NO_CLASS]))

    columns = prediction_table_columns([REST_VS_TASK, ALL])
    assert columns[:10] == (
        "candidate",
        "task",
        "evaluation",
        "seed",
        "group",
        "fold",
        "run",
        "window_id",
        "end_seconds",
        "predicted",
    )
    assert columns[10:] == ("P(rest)", "P(task)", "P(baseline)", "expected")
    assert rows[0] == {
        "candidate": "lda",
        "task": "rest vs task",
        "evaluation": "last_run_held_out",
        "seed": 0,
        "group": "S01",
        "fold": "S01",
        "run": "S01R3",
        "window_id": "S01R3#0",
        "end_seconds": 30.5,
        "predicted": "task",
        "P(rest)": 0.25,
        "P(task)": 0.75,
        "expected": "task",
    }
    assert (rows[1]["predicted"], rows[1]["expected"]) == ("rest", "")


def test_result_rows_with_scores_and_with_an_error() -> None:
    result = Result("lda", "rest vs task", "last_run_held_out", 0, FOLD, 10, SCORES)

    row = result_row(result, REST_VS_TASK)
    failed = result_row(
        Result(
            "lda", "rest vs task", "last_run_held_out", 0, FOLD, 0, None, "Class 1 has no windows"
        ),
        REST_VS_TASK,
    )

    assert set(row) <= set(result_columns([REST_VS_TASK]))
    assert (row["test_run"], row["train_runs"], row["n_train_windows"]) == (
        "S01R3",
        "S01R1 S01R2",
        10,
    )
    assert (row["balanced_accuracy"], row["recall(rest)"], row["recall(task)"]) == (0.5, 1.0, 0.0)
    assert row["confusion"] == "[[1, 0], [1, 0]]"
    assert row["error"] == ""
    assert failed["error"] == "Class 1 has no windows"
    assert "balanced_accuracy" not in failed


def test_a_csv_table_writes_empty_cells_for_missing_and_non_finite_values(tmp_path: Path) -> None:
    table = CsvTable(tmp_path / "t.csv", ("a", "b", "c"))

    table.append([{"a": 1.5, "b": math.nan}, {"a": math.inf, "c": "x"}])
    table.append([{"b": 0.1 + 0.2}])

    assert read(tmp_path / "t.csv") == [
        {"a": "1.5", "b": "", "c": ""},
        {"a": "", "b": "", "c": "x"},
        {"a": "", "b": repr(0.1 + 0.2), "c": ""},
    ]
    assert float(read(tmp_path / "t.csv")[2]["b"]) == 0.1 + 0.2
    with pytest.raises(ValueError):
        table.append([{"d": 1}])
