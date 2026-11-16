"""The sweep's launcher: its splits never leak, and a stage runs from a dataset to a record.

The synthetic dataset has three subjects with three runs and one with two, as finger-tapping-2025
has both kinds. A whole round trip, development, commit and test, runs in a throwaway git repo.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.classify.scoring import selection_objective
from fnirs_analyses.session.dataset import prepare_recording
from tests.fnirs_analyses.helpers import REPO_ROOT
from tests.tools.experiments import rounds
from tools.datasets.finger_tapping import L1, TAPS_PER_GROUP
from tools.datasets.sport2 import CALIBRATION_ROUNDS, TAPS_PER_ROUND
from tools.experiments import sweep_dataset
from tools.experiments.grid import MODELS
from tools.experiments.paper_numbers import read_rows
from tools.experiments.results import read_chosen
from tools.experiments.splits import ALL_TRIALS, between_runs_split, within_run_split
from tools.experiments.sweep import longest_window_seconds, sweep
from tools.experiments.sweep_dataset import (
    DATASETS,
    DEVELOP,
    GRIDS,
    TEST,
    SweepDataset,
    check_graded_trials,
    check_no_leak,
    graded_trial_checks,
    grids,
    inclusion,
    stage_splits,
)

FINGER_TAPPING = REPO_ROOT / "data" / "bids" / "finger-tapping-2025"
THREE_RUNS = ("02", "04", "05", "06", "08", "09", "10", "11", "13", "14", "16", "17", "20", "21")
THREE_RUNS += ("22", "24")
INCLUDED = ("01", "05", "06", "09", "11", "20")


def git(root: Path, *arguments: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(root), *arguments], check=True, capture_output=True, text=True
    )
    return done.stdout.strip()


@pytest.fixture
def runs(tmp_path: Path, rng: np.random.Generator) -> dict[str, list[Path]]:
    """Return each synthetic subject's runs in a dataset under ``tmp_path / "data"``."""
    folder = rounds.new_dataset(tmp_path / "data")
    counts = {"01": 3, "02": 3, "03": 3, "04": 2}
    return {
        subject: [
            rounds.add_run(folder, subject, run, rounds.tap_recording(rng))
            for run in range(1, count + 1)
        ]
        for subject, count in counts.items()
    }


@pytest.fixture
def study(runs: dict[str, list[Path]]) -> SweepDataset:
    """Return the synthetic dataset as finger-tapping-2025's entry reads it, without its guard."""
    path = runs["01"][0].parents[2]
    return replace(DATASETS["finger-tapping-2025"], name="study", path=path, included=None)


def test_development_on_run_3_shares_nothing_with_the_test_on_run_2(
    study: SweepDataset,
) -> None:
    develop = stage_splits(study, DEVELOP, 10.0)
    test = stage_splits(study, TEST, 10.0)

    assert [(item.subject, item.name) for item in develop] == [
        (subject, name) for subject in ("01", "02", "03") for name in ("run-1-to-3", "run-3-to-1")
    ]
    assert [(item.subject, item.name) for item in test] == [
        (subject, "run-1-to-2") for subject in ("01", "02", "03", "04")
    ]
    check_no_leak(develop, test)


def test_a_development_split_on_the_test_run_is_refused(runs: dict[str, list[Path]]) -> None:
    first, second, third = runs["01"]
    test = [between_runs_split("01", first, second, TAPS_PER_GROUP)]

    with pytest.raises(ValueError, match="development trains on the test data"):
        check_no_leak([between_runs_split("01", second, third, TAPS_PER_GROUP)], test)
    with pytest.raises(ValueError, match="development scores the test data"):
        check_no_leak([between_runs_split("01", third, second, TAPS_PER_GROUP)], test)
    check_no_leak([between_runs_split("02", third, second, TAPS_PER_GROUP)], test)  # another's


def test_development_within_a_run_must_stop_before_its_test(runs: dict[str, list[Path]]) -> None:
    run = runs["01"][0]
    test = [within_run_split("01", run, TAPS_PER_ROUND, CALIBRATION_ROUNDS, 10.0)]

    # Rounds 1–2 calibrate, and rounds 3–5 are scored: rounds 4–5 are the test's.
    with pytest.raises(ValueError, match="development scores the test data"):
        check_no_leak([within_run_split("01", run, TAPS_PER_ROUND, 2, 10.0)], test)


def test_the_inclusion_guard_names_who_the_rule_keeps(study: SweepDataset) -> None:
    found = inclusion(study)

    assert [item.subject for item in found] == ["01", "02", "03", "04"]
    with pytest.raises(ValueError, match=r"keeps \['01', '02', '03', '04'\], not \['01'\]"):
        inclusion(replace(study, included=("01",)))


def test_a_test_record_is_refused_without_a_committed_development_record(
    study: SweepDataset, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q")
    monkeypatch.setattr(sweep_dataset, "REPO_ROOT", root)
    configurations = [
        item for grid in grids(study) for item in sweep_dataset.GRIDS["default"](grid)
    ]

    with pytest.raises(ValueError, match="isn't committed; commit the development record first"):
        sweep_dataset.check_development_record(root / "nothing", study, "default", configurations)


def test_a_development_record_once_committed_is_tested_once(
    study: SweepDataset, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    git(root, "commit", "-q", "--allow-empty", "-m", "Start")
    monkeypatch.setattr(sweep_dataset, "REPO_ROOT", root)
    monkeypatch.setitem(sweep_dataset.DATASETS, "study", study)
    develop, test = root / "develop", root / "test"
    common = ["--dataset", "study", "--grid", "default", "--n-jobs", "1"]

    assert sweep_dataset.main([*common, "--stage", "develop", "--out", str(develop)]) == 0
    with pytest.raises(SystemExit, match="from a clean tree"):
        sweep_dataset.main(
            [*common, "--stage", "test", "--out", str(test), "--development", str(develop)]
        )
    git(root, "add", "develop")
    git(root, "commit", "-q", "-m", "Choose on development")
    assert (
        sweep_dataset.main(
            [*common, "--stage", "test", "--out", str(test), "--development", str(develop)]
        )
        == 0
    )

    chosen = read_chosen(develop)
    assert [item.pool for item in chosen] == [*(model.name for model in MODELS), "overall"]
    settings = json.loads((develop / "settings.json").read_text(encoding="utf-8"))
    assert settings["exploratory"] is True
    assert {item["name"] for item in settings["splits"]} == {"run-1-to-3", "run-3-to-1"}
    assert settings["constants"]["stage"] == DEVELOP
    tested = json.loads((test / "settings.json").read_text(encoding="utf-8"))
    assert tested["exploratory"] is False
    assert {item["name"] for item in tested["splits"]} == {"run-1-to-2"}
    assert tested["subjects"] == ["01", "02", "03", "04"]
    assert tested["constants"]["development"]["record"] == "develop"
    assert tested["constants"]["development"]["chosen_commit"] == git(root, "rev-parse", "HEAD")
    selected = read_rows(test / "selected.csv")
    assert {row["subject"] for row in selected} == {"01", "02", "03", "04"}
    for choice in chosen:
        rows = [row for row in selected if row["pool"] == choice.pool]
        assert {row["configuration"] for row in rows} == {choice.configuration}
    assert all(item["group_delay_seconds"] > 0 for item in tested["configurations"])


@pytest.mark.data
def test_finger_tappings_splits_develop_on_run_3_and_test_run_1_to_2() -> None:
    if not FINGER_TAPPING.is_dir():
        pytest.skip(f"needs the dataset {FINGER_TAPPING}")
    dataset = DATASETS["finger-tapping-2025"]

    develop = stage_splits(dataset, DEVELOP, 10.0)
    test = stage_splits(dataset, TEST, 10.0)

    assert sorted({item.subject for item in develop}) == sorted(THREE_RUNS)
    assert len(develop) == 32
    assert {item.name for item in develop} == {"run-1-to-3", "run-3-to-1"}
    for item in develop:
        used = {item.train.path.name, item.test.name}
        assert not any("run-02" in name for name in used), item
    assert len(test) == 22 and {item.name for item in test} == {"run-1-to-2"}
    check_no_leak(develop, test)
    assert [item.subject for item in inclusion(dataset) if item.included] == list(INCLUDED)


@pytest.mark.data
def test_every_window_length_of_the_screen_grid_grades_the_same_trials() -> None:
    if not FINGER_TAPPING.is_dir():
        pytest.skip(f"needs the dataset {FINGER_TAPPING}")
    dataset = DATASETS["finger-tapping-2025"]
    configurations = [item for grid in grids(dataset) for item in GRIDS["screen"](grid)]
    develop = stage_splits(dataset, DEVELOP, longest_window_seconds(configurations))
    checks = graded_trial_checks(dataset, configurations)

    check_graded_trials(dataset, configurations, develop)  # raises on a difference

    assert len(checks) == 7 * 5  # every window length × every label delay
    for split in develop:  # the trial at the baseline's end is left out, the one 10 s on kept
        end = prepare_recording(split.test).baseline.end
        assert split.test_trials[ALL_TRIALS][0].time - end == pytest.approx(10.0, abs=0.05)


@pytest.mark.data
def test_the_default_on_the_test_splits_is_the_run_to_run_record() -> None:
    if not FINGER_TAPPING.is_dir():
        pytest.skip(f"needs the dataset {FINGER_TAPPING}")
    dataset = DATASETS["finger-tapping-2025"]
    (grid,) = grids(dataset)
    lda = grid.configurations(one_at_a_time=False)[:1]
    test = stage_splits(dataset, TEST, 10.0)

    found = sweep(test, lda, replays=1, n_jobs=4)

    objectives = {
        item.subject: selection_objective(item.curves[ALL_TRIALS]) for item in found.scores
    }
    # docs/development/experiments/run-to-run.md: LDA, mean over t = 1–10 s.
    assert round(float(np.mean([objectives[subject] for subject in INCLUDED])), 3) == 0.748
    assert round(float(np.mean(list(objectives.values()))), 3) == 0.672
    assert lda[0].model == "lda" and lda[0].setup.preset.name == "Reference"
    assert L1.name == grid.scheme
