"""Results output: text lines and the record's files, and a whole sweep into a temporary folder."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.classify.predictions import Predictions
from fnirs_analyses.classify.scoring import score_trials, selection_objective
from fnirs_analyses.classify.windows import WindowSpec
from fnirs_analyses.core.events import Marker
from tests.fnirs_analyses.helpers import REPO_ROOT
from tests.tools.experiments import rounds
from tools.datasets.finger_tapping import L1, L2
from tools.datasets.sport2 import CALIBRATION_ROUNDS, TAPS_PER_ROUND
from tools.experiments.paper_numbers import NamedNumber, read_rows, write_numbers
from tools.experiments.results import (
    CHOSEN_COLUMNS,
    CURVE_COLUMNS,
    OBJECTIVE_COLUMNS,
    SELECTED_COLUMNS,
    TreeState,
    curve_rows,
    group_lines,
    read_chosen,
    read_objectives,
    tree_state,
    write_record,
)
from tools.experiments.selection import (
    OVERALL,
    ConfigurationScore,
    choose,
    development_selection,
    objectives_of,
)
from tools.experiments.splits import ALL_TRIALS, WITHIN_RUN_END_RULE, Split, within_run_split
from tools.experiments.subjects import apply_inclusion, first_runs, included_subjects
from tools.experiments.sweep import Configuration, longest_window_seconds, sweep
from tools.training.training import TrainingSetup, shrinkage_lda, svm

SPORT2 = REPO_ROOT / "data" / "bids" / "sport2"
STATE = TreeState("0123abc", False)


def test_a_group_says_when_it_has_too_few_subjects() -> None:
    lines = group_lines(
        {
            "Enough": {"lda": [0.9, 0.7], "lda minus x": [0.1, -0.1]},
            "One": {"lda": [0.9]},
            "None": {},
        }
    )

    assert lines[0].split() == ["Group", "n", "Score", "Mean", "SD", "95", "%", "CI"]
    assert lines[1].startswith("Enough") and " 0.800" in lines[1]
    assert lines[2].split()[2:5] == ["lda", "minus", "x"]
    assert lines[3].startswith("One") and lines[3].endswith("too few subjects for a summary")
    assert lines[4].startswith("None") and "0  too few" in lines[4]


def test_a_curve_gives_a_row_per_set_of_trials_and_time() -> None:
    markers = (Marker(10.0, "rest"), Marker(20.0, "rest"))
    ends = np.arange(5.0, 30.0)
    unknown = np.full(len(ends), np.nan)
    rest_always = Predictions(ends, np.tile([1.0, 0.0], (len(ends), 1)), unknown, unknown)
    curve = score_trials(rest_always, L1.classes, markers, np.array([0.0, 1.0]))
    score = ConfigurationScore(
        "Sub1", "run-1-to-2", "L1", "lda", "a", {ALL_TRIALS: curve, "4": curve}
    )

    rows = curve_rows("sport2", score)

    assert len(rows) == 4
    assert set(rows[0]) == set(CURVE_COLUMNS)
    assert rows[1] == {
        "subject": "Sub1",
        "split": "run-1-to-2",
        "dataset": "sport2",
        "scheme": "L1",
        "model": "lda",
        "configuration": "a",
        "round": ALL_TRIALS,
        "t_seconds": 1.0,
        "balanced_accuracy": 1.0,
        "trials": 2,
    }
    assert rows[2]["round"] == "4"


def test_the_tree_state_is_the_checkouts_commit_and_status(tmp_path: Path) -> None:
    def git(*arguments: str) -> None:
        subprocess.run(["git", "-C", str(tmp_path), *arguments], check=True, capture_output=True)

    git("init", "-q")
    git("config", "user.email", "test@example.com")
    git("config", "user.name", "Test")
    (tmp_path / "a.txt").write_text("one", encoding="utf-8")
    git("add", "a.txt")
    git("commit", "-q", "-m", "First")

    clean = tree_state(tmp_path)
    (tmp_path / "a.txt").write_text("two", encoding="utf-8")
    changed = tree_state(tmp_path)
    git("checkout", "-q", "a.txt")
    (tmp_path / "new.txt").write_text("new", encoding="utf-8")
    untracked = tree_state(tmp_path)

    assert len(clean.commit) == 40 and not clean.dirty
    assert changed == TreeState(clean.commit, True)
    assert untracked == TreeState(clean.commit, True)


def test_a_tree_git_cant_read_is_refused(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="git rev-parse failed"):
        tree_state(tmp_path / "nowhere")


def grid(setup: TrainingSetup) -> tuple[Configuration, ...]:
    """Return two configurations of each of two models, on one setup's scheme."""
    mean = TrainingSetup(setup.classes, features=("mean",))
    return (
        Configuration("mean-slope", "L1", "lda", setup, shrinkage_lda),
        Configuration("mean", "L1", "lda", mean, shrinkage_lda),
        Configuration("mean-slope", "L1", "svm", setup, svm),
        Configuration("mean", "L1", "svm", mean, svm),
    )


def subject_splits(
    folder: Path, rng: np.random.Generator, subjects: tuple[str, ...], longest: float
) -> list[Split]:
    """Return a split within one run for each subject, in the dataset at ``folder``."""
    return [
        within_run_split(
            subject,
            rounds.add_run(folder, subject, 1, rounds.tap_recording(rng)),
            TAPS_PER_ROUND,
            CALIBRATION_ROUNDS,
            longest,
        )
        for subject in subjects
    ]


@pytest.fixture
def stages(tmp_path: Path, rng: np.random.Generator):
    """Return a development sweep of subjects 01 and 02 and a test sweep of 03 and 04, on one
    grid of two models."""
    folder = rounds.new_dataset(tmp_path / "data")
    configurations = grid(TrainingSetup(L1.classes))
    longest = longest_window_seconds(configurations)
    development = sweep(
        subject_splits(folder, rng, ("01", "02"), longest), configurations, seed=5, replays=2
    )
    test = sweep(
        subject_splits(folder, rng, ("03", "04"), longest), configurations, seed=5, replays=2
    )
    return development, test


@pytest.fixture
def results(stages):
    return stages[0]


def test_git_ignores_only_the_full_grid_of_a_record() -> None:
    def ignored(path: str) -> bool:
        done = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "check-ignore", "-q", path], check=False
        )
        return done.returncode == 0

    record = "reports/experiments/data/some-record"
    assert ignored(f"{record}/curves.csv")
    for name in ("objectives.csv", "chosen.csv", "selected.csv", "settings.json"):
        assert not ignored(f"{record}/{name}"), name
    assert not ignored("reports/numbers.tex")


def test_a_rerun_regenerates_a_records_files(tmp_path: Path, rng: np.random.Generator) -> None:
    folder = rounds.new_dataset(tmp_path / "data")
    configurations = grid(TrainingSetup(L1.classes))
    splits = subject_splits(folder, rng, ("01", "02"), longest_window_seconds(configurations))

    for name in ("one", "two"):
        found = sweep(splits, configurations, replays=1)
        write_record(tmp_path / name, found, STATE, {}, development_selection(found.scores))

    for name in ("curves.csv", "objectives.csv", "chosen.csv", "settings.json"):
        assert (tmp_path / "one" / name).read_bytes() == (tmp_path / "two" / name).read_bytes()


def test_a_record_is_never_overwritten(tmp_path: Path, results) -> None:
    write_record(tmp_path / "record", results, STATE, {})

    with pytest.raises(FileExistsError, match="a record is never overwritten"):
        write_record(tmp_path / "record", results, STATE, {})


def test_a_development_record_holds_the_choice_and_the_objectives_it_came_from(
    tmp_path: Path, results
) -> None:
    choices = development_selection(results.scores)

    write_record(tmp_path / "record", results, STATE, {}, choices, exploratory=True)

    folder = tmp_path / "record"
    assert not (folder / "selected.csv").exists()  # no test yet
    objectives = read_rows(folder / "objectives.csv")
    assert list(objectives[0]) == list(OBJECTIVE_COLUMNS)
    assert len(objectives) == 2 * 4  # subjects × configurations
    first = results.scores[0]
    assert float(objectives[0]["objective"]) == selection_objective(first.curves[ALL_TRIALS])
    assert list(read_rows(folder / "chosen.csv")[0]) == list(CHOSEN_COLUMNS)
    chosen = read_chosen(folder)
    assert [(item.pool, item.model, item.configuration) for item in chosen] == [
        (item.pool, item.model, item.configuration) for item in choices
    ]
    assert [item.pool for item in chosen] == ["lda", "svm", OVERALL]
    again = choose(objectives_of(read_objectives(folder)))
    assert [item.objective_on_dev for item in again] == [item.objective_on_dev for item in chosen]
    settings = json.loads((folder / "settings.json").read_text(encoding="utf-8"))
    assert settings["exploratory"] is True and settings["dirty"] is False


def test_a_test_record_holds_the_chosen_configurations_test_curves(tmp_path: Path, stages) -> None:
    development, test = stages
    choices = development_selection(development.scores, test.scores)

    write_record(tmp_path / "record", test, STATE, {}, choices)

    rows = read_rows(tmp_path / "record" / "selected.csv")
    assert list(rows[0]) == list(SELECTED_COLUMNS)
    # Three pools (lda, svm, overall) × 2 test subjects × 3 sets of trials × 21 times.
    assert len(rows) == 3 * 2 * 3 * 21
    assert {row["subject"] for row in rows} == {"03", "04"}
    for choice in choices:
        mine = [row for row in rows if row["pool"] == choice.pool]
        assert {row["configuration"] for row in mine} == {choice.configuration}
        assert {float(row["objective_on_dev"]) for row in mine} == {choice.objective_on_dev}


def test_each_selected_configurations_label_delay_is_written(
    tmp_path: Path, rng: np.random.Generator
) -> None:
    folder = rounds.new_dataset(tmp_path / "data")
    delays = {"early": 2.0, "late": 5.0}
    configurations = tuple(
        Configuration(
            name,
            "L1",
            "lda",
            TrainingSetup(L1.classes, window=WindowSpec(10, 1, delay)),
            shrinkage_lda,
        )
        for name, delay in delays.items()
    )
    longest = longest_window_seconds(configurations)
    development = sweep(subject_splits(folder, rng, ("01", "02"), longest), configurations)
    test = sweep(subject_splits(folder, rng, ("03",), longest), configurations)
    choices = development_selection(development.scores, test.scores)

    write_record(tmp_path / "record", test, STATE, {}, choices, group_delays={"L1-lda-early": 1.5})

    for name in ("selected.csv", "chosen.csv"):
        rows = read_rows(tmp_path / "record" / name)
        assert rows
        for row in rows:
            assert float(row["delay_seconds"]) == delays[row["configuration"]]
    settings = json.loads((tmp_path / "record" / "settings.json").read_text(encoding="utf-8"))
    assert {item["id"]: item["window"]["delay_seconds"] for item in settings["configurations"]} == (
        delays
    )
    assert [item["group_delay_seconds"] for item in settings["configurations"]] == [1.5, None]


def test_a_dirty_tree_makes_the_record_exploratory(tmp_path: Path, results) -> None:
    write_record(tmp_path / "clean", results, STATE, {})
    write_record(tmp_path / "dirty", results, TreeState("0123abc", True), {})

    clean = json.loads((tmp_path / "clean" / "settings.json").read_text(encoding="utf-8"))
    dirty = json.loads((tmp_path / "dirty" / "settings.json").read_text(encoding="utf-8"))
    assert (clean["dirty"], clean["exploratory"]) == (False, False)
    assert (dirty["dirty"], dirty["exploratory"]) == (True, True)


def test_a_sweep_runs_from_splits_to_a_record_and_the_papers_numbers(
    tmp_path: Path, stages
) -> None:
    development, test = stages
    folder = tmp_path / "reports" / "experiments" / "data" / "record"

    write_record(
        folder,
        test,
        STATE,
        {"max_bad_pairs": 2, "kept": ("03", "04")},
        development_selection(development.scores, test.scores),
    )
    write_numbers(
        tmp_path / "numbers.tex",
        folder,
        [
            NamedNumber(
                "ldaAtTenSeconds",
                where={"pool": "lda", "round": ALL_TRIALS, "t_seconds": "10.0"},
            ),
            NamedNumber(
                "roundFiveTrials",
                file="curves.csv",
                where={
                    "subject": "03",
                    "configuration": "mean",
                    "model": "svm",
                    "round": "5",
                    "t_seconds": "10.0",
                },
                column="trials",
                number_format=".0f",
            ),
        ],
    )

    # The whole grid: 2 subjects × 4 configurations × 3 sets of trials × 21 times.
    curves = read_rows(folder / "curves.csv")
    assert list(curves[0]) == list(CURVE_COLUMNS)
    assert len(curves) == 2 * 4 * 3 * 21
    assert {row["dataset"] for row in curves} == {"study"}
    assert {row["split"] for row in curves} == {"run-1-from-group-4"}
    assert {row["round"] for row in curves} == {ALL_TRIALS, "4", "5"}
    selected = read_rows(folder / "selected.csv")
    settings = json.loads((folder / "settings.json").read_text(encoding="utf-8"))
    assert settings["format"] == "fnirs-analyses/experiment-settings"
    assert settings["version"] == 2
    assert settings["commit"] == "0123abc"
    assert settings["dataset"] == "study"
    assert settings["seed"] == 5
    assert settings["objective_seconds"] == [1.0, 10.0]
    assert settings["calibration"] == {
        "longest_window_seconds": 10.0,
        "end_rule": WITHIN_RUN_END_RULE,
    }
    assert settings["subjects"] == ["03", "04"]
    assert settings["splits"][0] == {
        "subject": "03",
        "name": "run-1-from-group-4",
        "train": "sub-03_task-motor_run-01_nirs.snirf",
        "train_until_seconds": 320.0,
        "test": "sub-03_task-motor_run-01_nirs.snirf",
    }
    assert settings["constants"] == {"max_bad_pairs": 2, "kept": ["03", "04"]}
    assert len(settings["replayed"]) == 2 and len(settings["replayed"][0]) == 3
    assert len(settings["configurations"]) == 4
    assert settings["configurations"][0]["factory"] == "shrinkage_lda"
    assert settings["configurations"][1]["features"] == ["mean"]
    assert settings["configurations"][0]["classes"] == L1.classes.to_dict()
    assert settings["configurations"][0]["preset"]["name"] == "Reference"
    lines = (tmp_path / "numbers.tex").read_text(encoding="utf-8").splitlines()
    mean = np.mean(
        [
            float(row["balanced_accuracy"])
            for row in selected
            if row["pool"] == "lda" and row["round"] == ALL_TRIALS and row["t_seconds"] == "10.0"
        ]
    )
    assert lines[1] == rf"\newcommand{{\ldaAtTenSeconds}}{{{mean:.3f}}}"
    assert lines[2] == r"\newcommand{\roundFiveTrials}{10}"


@pytest.mark.data
def test_a_small_grid_on_real_subjects_passes_the_session_check(tmp_path: Path) -> None:
    if not SPORT2.is_dir():
        pytest.skip(f"needs the dataset {SPORT2}")
    included = included_subjects(apply_inclusion(first_runs(SPORT2, 1)))[:2]
    setup = TrainingSetup.from_dataset(SPORT2, L2.classes)
    configurations = (
        Configuration("mean-slope", "L2", "lda", setup, shrinkage_lda),
        Configuration(
            "mean-short",
            "L2",
            "lda",
            TrainingSetup.from_dataset(
                SPORT2, L2.classes, features=("mean",), window=WindowSpec(8, 1, 5)
            ),
            shrinkage_lda,
        ),
    )
    splits = [
        within_run_split(
            item.subject,
            item.runs[0],
            TAPS_PER_ROUND,
            CALIBRATION_ROUNDS,
            longest_window_seconds(configurations),
        )
        for item in included
    ]

    found = sweep(splits, configurations, seed=0, replays=2)
    write_record(tmp_path / "record", found, STATE, {}, development_selection(found.scores))

    assert len(found.replayed) == 2
    assert (tmp_path / "record" / "curves.csv").is_file()
    assert (tmp_path / "record" / "chosen.csv").is_file()
    for score in found.scores:
        round_4 = score.curves["4"]
        assert round_4.n_trials[round_4.times_seconds == 1.0] == 10, score.configuration
