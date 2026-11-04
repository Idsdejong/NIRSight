"""Subjects and the inclusion rule, on synthetic runs and on the two datasets it was fixed for."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.core.baseline import FirstSeconds
from fnirs_analyses.session.dataset import prepare_recording
from tests.fnirs_analyses.helpers import REPO_ROOT
from tests.tools.experiments import rounds
from tools.experiments.subjects import (
    MAX_BAD_PAIRS,
    apply_inclusion,
    bad_pair_count,
    first_runs,
    included_subjects,
    subject_runs,
)

FINGER_TAPPING = REPO_ROOT / "data" / "bids" / "finger-tapping-2025"
SPORT2 = REPO_ROOT / "data" / "bids" / "sport2"


def touch_run(folder: Path, subject: str, run: str) -> Path:
    """Return an empty recording file named for ``run`` of ``subject``, enough to be listed."""
    path = folder / f"sub-{subject}" / "nirs" / f"sub-{subject}_task-motor_run-{run}_nirs.snirf"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch()
    return path


def existing(dataset: Path) -> Path:
    """Return ``dataset``; skip the test when it isn't there."""
    if not dataset.is_dir():
        pytest.skip(f"needs the dataset {dataset}")
    return dataset


def test_each_subjects_runs_are_listed_in_run_order(tmp_path: Path) -> None:
    second = touch_run(tmp_path, "01", "2")
    tenth = touch_run(tmp_path, "01", "10")
    first = touch_run(tmp_path, "01", "1")
    other = touch_run(tmp_path, "02", "1")

    assert subject_runs(tmp_path) == {"01": (first, second, tenth), "02": (other,)}


def test_a_subject_needs_the_runs_asked_for_and_gets_its_lowest_numbers(tmp_path: Path) -> None:
    two = touch_run(tmp_path, "01", "1"), touch_run(tmp_path, "01", "2")
    touch_run(tmp_path, "01", "10")
    only = touch_run(tmp_path, "02", "1")

    assert first_runs(tmp_path, 2) == {"01": two}
    assert first_runs(tmp_path, 1) == {"01": two[:1], "02": (only,)}


def test_the_count_does_not_depend_on_what_a_model_reads(
    tmp_path: Path, rng: np.random.Generator
) -> None:
    folder = rounds.new_dataset(tmp_path)
    path = rounds.add_run(folder, "01", 1, rounds.tap_recording(rng, uncoupled_pairs=(1, 3)))

    assert bad_pair_count(prepare_recording(path)) == 2


def test_a_run_without_flags_cant_be_counted(tmp_path: Path, rng: np.random.Generator) -> None:
    folder = rounds.new_dataset(tmp_path)
    path = rounds.add_run(folder, "01", 1, rounds.tap_recording(rng))

    prepared = prepare_recording(path, FirstSeconds(10_000.0))

    with pytest.raises(ValueError, match="study sub-01 task-motor run-01 has no quality flags"):
        bad_pair_count(prepared)


def test_the_rule_allows_two_bad_pairs_in_every_run_and_no_more(
    tmp_path: Path, rng: np.random.Generator
) -> None:
    folder = rounds.new_dataset(tmp_path)
    runs = {
        "01": [rounds.add_run(folder, "01", 1, rounds.tap_recording(rng, uncoupled_pairs=(1, 2)))],
        "02": [
            rounds.add_run(folder, "02", 1, rounds.tap_recording(rng)),
            rounds.add_run(folder, "02", 2, rounds.tap_recording(rng, uncoupled_pairs=(1, 2, 3))),
        ],
    }

    found = apply_inclusion(runs)

    assert MAX_BAD_PAIRS == 2
    assert [(item.subject, item.bad_pairs, item.included) for item in found] == [
        ("01", (2,), True),
        ("02", (0, 3), False),
    ]
    assert [item.subject for item in included_subjects(found)] == ["01"]
    assert found[1].runs == tuple(runs["02"])


@pytest.mark.data
def test_the_rule_keeps_13_of_20_on_sport2() -> None:
    runs = first_runs(existing(SPORT2), 1)

    found = apply_inclusion(runs)

    assert len(found) == 20
    assert len(included_subjects(found)) == 13
    worst = {item.subject: item.bad_pairs[0] for item in found if item.bad_pairs[0] >= 8}
    assert worst == {"Sub5": 8, "Sub18": 8, "Sub11": 14}  # the paper plan's numbers


@pytest.mark.data
def test_the_rule_keeps_6_of_22_on_finger_tapping_runs_1_and_2() -> None:
    runs = first_runs(existing(FINGER_TAPPING), 2)

    found = apply_inclusion(runs)

    assert "25" not in runs  # S25 is in a dataset of its own
    assert len(found) == 22
    assert {item.subject: item.bad_pairs for item in included_subjects(found)} == {
        "01": (0, 0),
        "05": (0, 0),
        "06": (1, 0),
        "09": (0, 0),
        "11": (0, 0),
        "20": (0, 0),
    }
