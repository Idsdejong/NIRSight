"""Splits: from the markers, on synthetic runs and on Sport2's and finger-tapping-2025's own."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.session.dataset import prepare_recording
from fnirs_analyses.session.preparation import PreparedRun
from tests.fnirs_analyses.helpers import REPO_ROOT
from tests.tools.experiments import rounds
from tools.datasets.sport2 import CALIBRATION_ROUNDS, ROUNDS, TAPS_PER_ROUND
from tools.experiments.splits import (
    ALL_TRIALS,
    BETWEEN_RUNS_END_RULE,
    WITHIN_RUN_END_RULE,
    between_runs_split,
    first_gradable_offset,
    group_onsets,
    leave_one_group_out,
    run_number,
    window_groups,
    within_run_split,
)
from tools.experiments.subjects import first_runs

FINGER_TAPPING = REPO_ROOT / "data" / "bids" / "finger-tapping-2025"
SPORT2 = REPO_ROOT / "data" / "bids" / "sport2"
FINGERS = {"thumb", "index", "middle", "ring", "little"}
LONGEST_WINDOW = 10.0


@pytest.fixture
def run(tmp_path: Path, rng: np.random.Generator) -> Path:
    return rounds.add_run(rounds.new_dataset(tmp_path), "01", 1, rounds.tap_recording(rng))


def existing(dataset: Path) -> Path:
    if not dataset.is_dir():
        pytest.skip(f"needs the dataset {dataset}")
    return dataset


def tasks_of(prepared: PreparedRun, group: int) -> list[str]:
    """Return the task names of round number ``group`` from 1, in order."""
    onsets = group_onsets(prepared, TAPS_PER_ROUND)
    stop = onsets[group] if group < len(onsets) else np.inf
    return [
        marker.value
        for marker in prepared.translated_markers
        if onsets[group - 1] <= marker.time < stop and marker.value in FINGERS
    ]


def test_groups_start_at_every_fifth_task_onset(run: Path) -> None:
    onsets = group_onsets(prepare_recording(run), TAPS_PER_ROUND)

    # 30 s baseline, then 20 s per tap with its rest.
    np.testing.assert_array_equal(onsets, 30.0 + 100.0 * np.arange(5))


def test_a_marker_file_that_isnt_the_protocol_is_refused(
    tmp_path: Path, rng: np.random.Generator
) -> None:
    folder = rounds.new_dataset(tmp_path)
    short = rounds.add_run(
        folder, "01", 1, rounds.tap_recording(rng, rounds=(ROUNDS[0], ROUNDS[1][:4]))
    )
    twice = rounds.add_run(
        folder, "01", 2, rounds.tap_recording(rng, rounds=(("thumb", "thumb", "ring"),))
    )

    with pytest.raises(ValueError, match="has 9 task markers; expected groups of 5"):
        group_onsets(prepare_recording(short), TAPS_PER_ROUND)
    with pytest.raises(ValueError, match="group 1 repeats a task marker"):
        group_onsets(prepare_recording(twice), 3)


def test_a_split_within_a_run_calibrates_on_the_first_rounds_and_tests_the_others(
    run: Path,
) -> None:
    split = within_run_split("01", run, TAPS_PER_ROUND, CALIBRATION_ROUNDS, LONGEST_WINDOW)

    assert (split.subject, split.dataset) == ("01", "study")
    assert split.train.path == split.test == run
    assert split.test_start_seconds == 330.0  # the onset of round 4's first tap
    assert split.train.until_seconds == 320.0  # W_max before it
    assert split.calibration_end_rule == WITHIN_RUN_END_RULE
    assert split.train_group_starts == (30.0, 130.0, 230.0)
    assert list(split.test_trials) == [ALL_TRIALS, "4", "5"]


def test_the_calibration_end_follows_the_longest_window_and_the_test_doesnt(run: Path) -> None:
    short = within_run_split("01", run, TAPS_PER_ROUND, CALIBRATION_ROUNDS, 5.0)
    long = within_run_split("01", run, TAPS_PER_ROUND, CALIBRATION_ROUNDS, 25.0)

    assert (short.train.until_seconds, long.train.until_seconds) == (325.0, 305.0)
    assert short.test_trials == long.test_trials
    assert short.test_start_seconds == long.test_start_seconds == 330.0


def test_a_longest_window_must_be_positive(run: Path) -> None:
    with pytest.raises(ValueError, match="longest window must be > 0 s; got 0"):
        within_run_split("01", run, TAPS_PER_ROUND, CALIBRATION_ROUNDS, 0.0)


def test_the_test_rounds_hold_their_taps_and_rests(run: Path) -> None:
    trials = within_run_split(
        "01", run, TAPS_PER_ROUND, CALIBRATION_ROUNDS, LONGEST_WINDOW
    ).test_trials

    assert [marker.value for marker in trials["4"]] == [
        name for tap in ROUNDS[3] for name in (tap, "rest")
    ]
    assert trials["4"][0].time == 330.0
    # Round 5 runs on to the end, so it holds the final rest; that name is in no class.
    assert [marker.value for marker in trials["5"]] == [
        *(name for tap in ROUNDS[4] for name in (tap, "rest")),
        "final rest",
    ]
    assert trials[ALL_TRIALS] == trials["4"] + trials["5"]


def test_a_split_needs_a_group_left_to_test(run: Path) -> None:
    with pytest.raises(ValueError, match="has 5 groups; 5 can't calibrate"):
        within_run_split("01", run, TAPS_PER_ROUND, 5, LONGEST_WINDOW)


def test_a_split_between_runs_tests_every_trial_of_the_second(
    tmp_path: Path, rng: np.random.Generator
) -> None:
    folder = rounds.new_dataset(tmp_path)
    first = rounds.add_run(folder, "01", 1, rounds.tap_recording(rng))
    second = rounds.add_run(folder, "01", 2, rounds.tap_recording(rng))

    split = between_runs_split("01", first, second, TAPS_PER_ROUND)

    assert split.train.path == first and split.train.until_seconds is None
    assert split.test == second
    assert split.test_start_seconds is None
    assert split.calibration_end_rule == BETWEEN_RUNS_END_RULE
    assert list(split.test_trials) == [ALL_TRIALS]
    assert split.test_trials[ALL_TRIALS] == prepare_recording(second).translated_markers
    assert split.train_group_starts == (30.0, 130.0, 230.0, 330.0, 430.0)
    assert split.name == "run-1-to-2"
    assert between_runs_split("01", second, first, TAPS_PER_ROUND).name == "run-2-to-1"


def test_a_split_between_runs_for_a_grid_leaves_out_trials_near_the_baseline(
    tmp_path: Path, rng: np.random.Generator
) -> None:
    folder = rounds.new_dataset(tmp_path)
    first = rounds.add_run(folder, "01", 1, rounds.tap_recording(rng))
    second = rounds.add_run(folder, "01", 2, rounds.tap_recording(rng))
    prepared = prepare_recording(second)
    start = prepared.baseline.end + first_gradable_offset(LONGEST_WINDOW)

    split = between_runs_split("01", first, second, TAPS_PER_ROUND, LONGEST_WINDOW)

    kept = split.test_trials[ALL_TRIALS]
    assert start == prepared.baseline.end + 9.5
    assert kept == tuple(m for m in prepared.translated_markers if m.time >= start)
    assert 0 < len(kept) < len(prepared.translated_markers)
    assert split.test_start_seconds is None  # the whole run is still test data
    with pytest.raises(ValueError, match="must be > 0 s"):
        first_gradable_offset(0.0)


def test_a_split_is_named_by_its_runs_and_groups(run: Path) -> None:
    split = within_run_split("01", run, TAPS_PER_ROUND, CALIBRATION_ROUNDS, LONGEST_WINDOW)

    assert split.name == "run-1-from-group-4"
    assert run_number(run) == "1"
    assert run_number(Path("sub-01_task-motor_nirs.snirf")) == "1"  # no run entity: the first


def test_a_split_name_must_suit_a_table_row(run: Path) -> None:
    split = within_run_split("01", run, TAPS_PER_ROUND, CALIBRATION_ROUNDS, LONGEST_WINDOW)

    with pytest.raises(ValueError, match="split's name 'run 1' needs letters"):
        replace(split, name="run 1")


def test_a_windows_group_is_read_where_its_class_is() -> None:
    ends = np.array([36.0, 39.5, 40.5, 104.9, 105.5, 200.0])

    found = window_groups(ends, 5.0, (35.0, 100.0))

    # e − D: 31 and 34.5 precede the first start; 35.5 is in it; 99.9 still; 100.5 is the next.
    np.testing.assert_array_equal(found, [0, 0, 0, 0, 1, 1])


def test_a_fold_leaves_out_a_group_and_the_training_windows_overlapping_it() -> None:
    ends = np.arange(10.0, 40.0)  # a window every second, each 3 s long
    groups = np.repeat([0, 1, 2], 10)

    folds = leave_one_group_out(ends, groups, 3.0)

    train, test = folds[1]
    np.testing.assert_array_equal(test, np.arange(10, 20))
    # Group 1's windows span 17–29 s. Group 0's last that ends by 17 s and group 2's first that
    # starts at 29 s or later stay.
    np.testing.assert_array_equal(ends[train], [*np.arange(10.0, 18.0), *np.arange(32.0, 40.0)])
    assert [len(fold_test) for _, fold_test in folds] == [10, 10, 10]


@pytest.mark.data
def test_sport2s_order_and_split_come_from_its_markers() -> None:
    for subject, (path,) in first_runs(existing(SPORT2), 1).items():
        prepared = prepare_recording(path)
        assert [tasks_of(prepared, number) for number in range(1, 6)] == [
            list(names) for names in ROUNDS
        ], subject

        split = within_run_split(subject, path, TAPS_PER_ROUND, CALIBRATION_ROUNDS, LONGEST_WINDOW)

        round_4 = group_onsets(prepared, TAPS_PER_ROUND)[3]
        assert split.test_start_seconds == round_4
        assert split.train.until_seconds == round_4 - LONGEST_WINDOW
        assert [marker.value for marker in split.test_trials["4"][:2]] == ["ring", "rest"]
        assert [marker.value for marker in split.test_trials["5"][:2]] == ["little", "rest"]


@pytest.mark.data
def test_finger_tapping_run_1_has_three_groups_of_five() -> None:
    for subject, (first, second) in first_runs(existing(FINGER_TAPPING), 2).items():
        split = between_runs_split(subject, first, second, TAPS_PER_ROUND)

        assert len(split.train_group_starts) == 3, subject
