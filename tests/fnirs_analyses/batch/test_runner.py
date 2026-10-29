"""Tests for batch/runner.py and batch/inputs.py: a whole batch on small synthetic SNIRF runs."""

from __future__ import annotations

import csv
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.batch.runner import run_batch
from fnirs_analyses.batch.settings import BatchRun, BatchSettings, Candidate
from fnirs_analyses.batch.tables import Result
from fnirs_analyses.classify.bundle import load_bundle
from fnirs_analyses.classify.evaluation import replay
from fnirs_analyses.classify.runs import prepare_run
from fnirs_analyses.classify.tasks import Task
from fnirs_analyses.classify.training import run_features
from fnirs_analyses.core.baseline import ProtocolBaseline
from fnirs_analyses.core.json_files import read_json
from fnirs_analyses.formats import read_recording
from fnirs_analyses.session.commands import LoadBundle
from fnirs_analyses.session.session import Session
from fnirs_analyses.session.settings import SessionSettings
from tests.fnirs_analyses import helpers

PROTOCOL = helpers.SYNTHETIC_PROTOCOL
# The baseline class never has a window: the first label time is after the task trigger.
BASELINE_VS_TASK = Task.from_scheme(
    "baseline vs task", {"baseline": ["baseline"], "task": ["task"]}
)
STARTED = datetime(2026, 10, 29, 12, 0, 0, tzinfo=UTC)
SETTINGS = BatchSettings(
    name="synthetic",
    protocol=PROTOCOL,
    tasks=(helpers.REST_VS_TASK, BASELINE_VS_TASK),
    candidates=(Candidate("lda", "lda"), Candidate("logreg", "logreg")),
    reference="lda",
)


@dataclass(frozen=True, slots=True)
class Batch:
    folder: Path
    runs: tuple[BatchRun, ...]
    results: tuple[Result, ...]


def write_runs(folder: Path) -> tuple[BatchRun, ...]:
    """S01 has three runs (the last with pair 2 uncoupled), S02 one, and S03's first run lacks a
    pair, so it is left out."""
    folder.mkdir()

    def run(group: str, name: str, recording) -> BatchRun:
        path = helpers.write_snirf(replace(recording, name=name), folder / f"{name}.snirf")
        notes = ("a note",) if name == "S01R1" else ()
        return BatchRun(group, name, path, notes, 30 if group == "S01" else None)

    three_pairs = helpers.synthetic_recording(
        n_pairs=3, noise=0.002, pulse_amplitude=0.01, rng=np.random.default_rng(9)
    )
    return (
        run("S01", "S01R1", helpers.classify_recording(np.random.default_rng(1))),
        run("S01", "S01R2", helpers.classify_recording(np.random.default_rng(2))),
        run(
            "S01",
            "S01R3",
            helpers.classify_recording(np.random.default_rng(3), uncoupled_pairs=(2,)),
        ),
        run("S02", "S02R1", helpers.classify_recording(np.random.default_rng(4))),
        run("S03", "S03R1", helpers.as_recording(three_pairs)),
        run("S03", "S03R2", helpers.classify_recording(np.random.default_rng(5))),
    )


@pytest.fixture(scope="module")
def batch(tmp_path_factory: pytest.TempPathFactory) -> Batch:
    root = tmp_path_factory.mktemp("batch")
    runs = write_runs(root / "runs")
    results: list[Result] = []
    folder = run_batch(
        SETTINGS, runs, root / "outputs", now=lambda: STARTED, on_result=results.append
    )
    return Batch(folder, runs, tuple(results))


def read(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def test_every_output_file_is_written(batch: Batch) -> None:
    folder = batch.folder

    assert folder.name == "2026-10-29_12-00-00_synthetic"
    for name in (
        "settings.json",
        "results.csv",
        "predictions.csv",
        "folds.csv",
        "features/lda.csv",
        "summary.md",
    ):
        assert (folder / name).is_file(), name
    summary = (folder / "summary.md").read_text(encoding="utf-8")
    assert "### Balanced accuracy: paired against lda" in summary
    assert "- lda · baseline vs task · S01: Class 0 has no training windows" in summary
    assert not (folder / "features" / "logreg.csv").exists()  # same input as lda
    for candidate in ("lda", "logreg"):
        assert (folder / "models" / f"{candidate}_rest_vs_task" / "S01" / "bundle.json").is_file()


def test_settings_record_the_inputs_folds_and_provenance(batch: Batch) -> None:
    record = read_json(batch.folder / "settings.json")

    assert record["format"] == "fnirs-analyses/batch"
    assert record["name"] == "synthetic"
    inputs = {item["name"]: item for item in record["inputs"]}
    assert inputs["S01R1"]["notes"] == ["a note"]
    assert (inputs["S01R1"]["participant_age_years"], inputs["S02R1"]["participant_age_years"]) == (
        30,
        None,
    )
    assert record["version"] == 2
    assert inputs["S01R1"]["file"] == "S01R1.snirf"
    assert len(inputs["S01R1"]["sha256"]) == 64
    assert inputs["S01R1"]["excluded"] is None
    assert "channels differ" in inputs["S03R1"]["excluded"]
    assert record["folds"] == [
        {"group": "S01", "name": "S01", "train": ["S01R1", "S01R2"], "test": "S01R3"}
    ]
    assert [item["group"] for item in record["groups_without_a_fold"]] == ["S02", "S03"]
    assert [c["features_file"] for c in record["candidates"]] == ["features/lda.csv"] * 2
    assert record["git_commit"] is None and record["git_dirty"] is None
    assert record["packages"]["numpy"]
    assert record["started"] == record["finished"] == "2026-10-29T12:00:00+00:00"


def test_results_have_a_row_per_candidate_task_and_fold(batch: Batch) -> None:
    rows = read(batch.folder / "results.csv")

    assert [(row["candidate"], row["task"]) for row in rows] == [
        ("lda", "rest vs task"),
        ("logreg", "rest vs task"),
        ("lda", "baseline vs task"),
        ("logreg", "baseline vs task"),
    ]
    scored = rows[0]
    assert (scored["fold"], scored["test_run"], scored["train_runs"]) == (
        "S01",
        "S01R3",
        "S01R1 S01R2",
    )
    assert scored["error"] == ""
    assert int(scored["n_predictions"]) == 90
    assert float(scored["min_label_margin_seconds"]) == pytest.approx(0.5)
    assert float(scored["balanced_accuracy"]) > 0.8
    assert "no training windows" in rows[2]["error"]
    assert rows[2]["balanced_accuracy"] == ""
    assert [result.error == "" for result in batch.results] == [True, True, False, False]


def test_predictions_are_the_replay_of_the_saved_bundle(batch: Batch) -> None:
    rows = [row for row in read(batch.folder / "predictions.csv") if row["candidate"] == "lda"]
    bundle = load_bundle(batch.folder / "models" / "lda_rest_vs_task" / "S01")
    test_run = read_recording(batch.runs[2].path)

    expected = replay(bundle, prepare_run(test_run, PROTOCOL, ProtocolBaseline()))

    assert len(rows) == 90
    assert rows[0]["window_id"] == "S01R3#0"
    np.testing.assert_array_equal([float(row["end_seconds"]) for row in rows], expected.ends)
    np.testing.assert_array_equal(
        [[float(row["P(rest)"]), float(row["P(task)"])] for row in rows], expected.probabilities
    )


def test_a_batch_bundle_in_a_session_gives_the_batchs_predictions(batch: Batch) -> None:
    rows = [row for row in read(batch.folder / "predictions.csv") if row["candidate"] == "logreg"]
    test_run = read_recording(batch.runs[2].path)
    session = Session(
        helpers.recording_feed(test_run, [50] * 9 + [30]),
        SessionSettings(PROTOCOL, ProtocolBaseline()),
    )
    session.step([LoadBundle(batch.folder / "models" / "logreg_rest_vs_task" / "S01")])
    for _ in range(12):
        session.step()

    live = session.snapshot().model

    assert live.channels.imputed == ("S2_D2",)
    np.testing.assert_array_equal(
        [float(row["end_seconds"]) for row in rows], live.predictions.ends
    )
    np.testing.assert_array_equal(
        [[float(row["P(rest)"]), float(row["P(task)"])] for row in rows],
        live.predictions.probabilities,
    )


def test_features_are_the_runs_features(batch: Batch) -> None:
    rows = read(batch.folder / "features" / "lda.csv")
    bundle = load_bundle(batch.folder / "models" / "lda_rest_vs_task" / "S01")
    feature_input = bundle.info.feature_input
    run = prepare_run(read_recording(batch.runs[1].path), PROTOCOL, ProtocolBaseline())

    expected = run_features(run, bundle.info.preset, bundle.info.window, feature_input)

    found = [row for row in rows if row["run"] == "S01R2"]
    assert {row["run"] for row in rows} == {"S01R1", "S01R2", "S01R3"}
    assert found[0]["window_id"] == "S01R2#0"
    assert (found[0]["label"], found[0]["class(rest vs task)"]) == ("3", "task")
    assert found[0]["class(baseline vs task)"] == "task"
    names = feature_input.names()
    np.testing.assert_array_equal(
        [[float(row[name]) for name in names] for row in found], expected.features
    )


def test_folds_list_the_training_and_test_windows(batch: Batch) -> None:
    rows = read(batch.folder / "folds.csv")

    rest_vs_task = [row for row in rows if row["task"] == "rest vs task"]
    train = [row["window_id"] for row in rest_vs_task if row["role"] == "train"]
    test = [row["window_id"] for row in rest_vs_task if row["role"] == "test"]
    assert len(train) == 180 and train[0] == "S01R1#0"
    assert test == [f"S01R3#{k}" for k in range(90)]
    results = read(batch.folder / "results.csv")
    assert int(results[0]["n_train_windows"]) == len(train)


def test_a_second_batch_gives_equal_tables(batch: Batch, tmp_path: Path) -> None:
    again = run_batch(SETTINGS, batch.runs, batch.folder.parent, now=lambda: STARTED)

    assert again.name == "2026-10-29_12-00-00_synthetic_2"
    for name in ("results.csv", "predictions.csv", "folds.csv", "features/lda.csv"):
        assert (again / name).read_bytes() == (batch.folder / name).read_bytes(), name


def test_a_run_listed_twice_is_refused(batch: Batch, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="S01R1 is listed twice"):
        run_batch(SETTINGS, (batch.runs[0], batch.runs[0]), tmp_path)
