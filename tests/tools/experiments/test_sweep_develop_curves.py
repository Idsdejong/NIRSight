"""Two configurations of a development record, scored again: they reproduce its objectives, or
nothing is written.

A development record of the synthetic dataset (three subjects with three runs, one with two) is
made by the launcher in a throwaway git repo, under the grid of each model's default.
"""

from __future__ import annotations

import csv
import json
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from tests.tools.experiments import rounds
from tools.experiments import sweep_dataset, sweep_develop_curves
from tools.experiments.paper_numbers import read_rows
from tools.experiments.results import read_chosen
from tools.experiments.sweep_dataset import DATASETS
from tools.experiments.sweep_develop_curves import check_reproduces


def git(root: Path, *arguments: str) -> None:
    subprocess.run(["git", "-C", str(root), *arguments], check=True, capture_output=True)


@pytest.fixture
def record(tmp_path: Path, rng: np.random.Generator, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Return a record folder whose ``develop`` holds the launcher's development record."""
    folder = rounds.new_dataset(tmp_path / "data")
    for subject, count in {"01": 3, "02": 3, "03": 3, "04": 2}.items():
        for run in range(1, count + 1):
            rounds.add_run(folder, subject, run, rounds.tap_recording(rng))
    study = replace(DATASETS["finger-tapping-2025"], name="study", path=folder, included=None)
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    git(root, "commit", "-q", "--allow-empty", "-m", "Start")
    monkeypatch.setattr(sweep_dataset, "REPO_ROOT", root)
    monkeypatch.setitem(sweep_dataset.DATASETS, "study", study)
    out = root / "record"
    arguments = ["--dataset", "study", "--grid", "default", "--stage", "develop", "--n-jobs", "1"]
    assert sweep_dataset.main([*arguments, "--out", str(out / "develop")]) == 0
    return out


def test_the_choice_and_the_default_reproduce_the_record_or_are_refused(record: Path) -> None:
    assert sweep_develop_curves.main(["--record", str(record), "--n-jobs", "1"]) == 0

    out = record / "develop-curves-two"
    (overall,) = [item for item in read_chosen(record / "develop") if item.pool == "overall"]
    wanted = {(overall.model, overall.configuration), ("lda", _first_id(record))}
    objectives = read_rows(out / "objectives.csv")
    assert {(row["model"], row["configuration"]) for row in objectives} == wanted
    assert len(objectives) == 3 * 2 * len(wanted)  # three subjects with run 3, two splits each
    curves = read_rows(out / "curves-two.csv")
    for row in objectives:  # the curves give the objectives: the mean over t = 1–10 s
        values = [
            float(item["balanced_accuracy"])
            for item in curves
            if all(item[key] == row[key] for key in ("subject", "split", "configuration"))
            and 1.0 <= float(item["t_seconds"]) <= 10.0
        ]
        assert np.mean(values) == pytest.approx(float(row["objective"]), abs=1e-12)
    settings = json.loads((out / "settings.json").read_text(encoding="utf-8"))
    assert settings["constants"]["reproduces_objectives"] is True
    assert settings["exploratory"] is True
    with pytest.raises(FileExistsError, match="never overwritten"):
        sweep_develop_curves.main(["--record", str(record)])

    # Scores that differ from the record: refused, and nothing is written.
    shutil.rmtree(out)
    path = record / "develop" / "objectives.csv"
    committed = read_rows(path)
    two = list(dict.fromkeys(row["configuration"] for row in committed))[:2]
    rows = [
        {**row, "objective": float(row["objective"])}
        for row in committed
        if row["configuration"] in two
    ]

    check_reproduces(rows, committed)
    off = [{**row, "objective": row["objective"] + 1e-15} for row in rows[:2]]
    with pytest.raises(ValueError, match="2 objectives differ"):
        check_reproduces([*off, *rows[2:]], committed)
    with pytest.raises(ValueError, match="must match"):
        check_reproduces(rows[:-1], committed)

    _write_back(path, committed, 0.5)
    with pytest.raises(ValueError, match="differ from the record"):
        sweep_develop_curves.main(["--record", str(record), "--n-jobs", "1"])
    assert not out.exists()


def _first_id(record: Path) -> str:
    settings = json.loads((record / "develop" / "settings.json").read_text(encoding="utf-8"))
    return settings["configurations"][0]["id"]


def _write_back(path: Path, rows: list[dict[str, str]], objective: float) -> None:
    """Write ``rows`` to ``path`` with every objective set to ``objective``."""
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows({**row, "objective": objective} for row in rows)
