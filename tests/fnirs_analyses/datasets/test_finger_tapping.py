"""Tests for datasets/finger_tapping.py: run discovery and its quirks, notes and label schemes."""

from __future__ import annotations

from pathlib import Path

import pytest

from fnirs_analyses.classify.tasks import Task
from fnirs_analyses.core.protocol import load_protocol
from fnirs_analyses.datasets.finger_tapping import (
    LABEL_SCHEMES,
    LONG_INITIAL_REST,
    REST_AT_BOTH_ENDS,
    discover_runs,
    find_run,
)
from tests.fnirs_analyses.helpers import DATASET_DIR, REPO_ROOT

PROTOCOL_FILE = REPO_ROOT / "protocols" / "finger_tapping_2025.json"


def make_tree(root: Path, files: list[str]) -> Path:
    for name in files:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"")
    return root


def names(root: Path) -> list[str]:
    return [run.name for run in discover_runs(root)]


def test_runs_are_found_sorted(tmp_path: Path) -> None:
    make_tree(tmp_path, ["S10/S10R1_TRIM.nirs", "S01/S01R2_TRIM.nirs", "S01/S01R1_TRIM.nirs"])

    runs = discover_runs(tmp_path)

    assert [run.name for run in runs] == ["S01R1", "S01R2", "S10R1"]
    assert runs[0].path == tmp_path / "S01" / "S01R1_TRIM.nirs"
    assert (runs[0].subject, runs[0].run) == (1, 1)


def test_an_s_for_r_in_the_name_is_a_run(tmp_path: Path) -> None:
    make_tree(tmp_path, ["S07/S07R1_TRIM.nirs", "S07/S07S2_TRIM.nirs", "S08/s08r1_trim.NIRS"])

    assert names(tmp_path) == ["S07R1", "S07R2", "S08R1"]


def test_s25_is_skipped(tmp_path: Path) -> None:
    make_tree(tmp_path, ["S24/S24R1_TRIM.nirs", "S25/S25R1_TRIM.nirs"])

    assert names(tmp_path) == ["S24R1"]


def test_other_files_and_folders_are_ignored(tmp_path: Path) -> None:
    make_tree(
        tmp_path,
        [
            "S01/S01R1_TRIM.nirs",
            "S01/S01R1_TRIM.snirf",
            "S01/S01R1.nirs",
            "S01/notes.txt",
            "Experimental notes.txt",
            "extra/S02R1_TRIM.nirs",
        ],
    )
    (tmp_path / "S01" / "S01R9_TRIM.nirs").mkdir()

    assert names(tmp_path) == ["S01R1"]


def test_a_file_in_another_subjects_folder_raises(tmp_path: Path) -> None:
    make_tree(tmp_path, ["S01/S02R1_TRIM.nirs"])

    with pytest.raises(ValueError, match="a file of subject 2 in the folder of subject 1"):
        discover_runs(tmp_path)


def test_a_run_found_twice_raises(tmp_path: Path) -> None:
    make_tree(tmp_path, ["S07/S07R2_TRIM.nirs", "S07/S07S2_TRIM.nirs"])

    with pytest.raises(ValueError, match="run 2 of subject 7 is also"):
        discover_runs(tmp_path)


def test_a_missing_root_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="is not a folder"):
        discover_runs(tmp_path / "missing")


def test_the_exceptions_are_noted(tmp_path: Path) -> None:
    make_tree(
        tmp_path,
        [
            "S02/S02R3_TRIM.nirs",
            "S02/S02R4_TRIM.nirs",
            "S18/S18R1_TRIM.nirs",
            "S20/S20R2_TRIM.nirs",
        ],
    )

    notes = {run.name: run.notes for run in discover_runs(tmp_path)}

    assert notes == {
        "S02R3": (),
        "S02R4": (REST_AT_BOTH_ENDS,),
        "S18R1": (LONG_INITIAL_REST,),
        "S20R2": (REST_AT_BOTH_ENDS,),
    }


def test_find_run(tmp_path: Path) -> None:
    make_tree(tmp_path, ["S01/S01R1_TRIM.nirs", "S01/S01R2_TRIM.nirs"])

    assert find_run(tmp_path, 1, 2).name == "S01R2"
    with pytest.raises(ValueError, match="No run 3 of subject 1"):
        find_run(tmp_path, 1, 3)
    with pytest.raises(ValueError, match="Subject 25 is excluded"):
        find_run(tmp_path, 25, 1)


@pytest.mark.parametrize("scheme", sorted(LABEL_SCHEMES))
def test_the_label_schemes_resolve_through_the_protocol(scheme: str) -> None:
    classes = Task.from_scheme(scheme, LABEL_SCHEMES[scheme]).resolve(load_protocol(PROTOCOL_FILE))

    values = [value for task_class in classes.classes for value in task_class.values]
    assert sorted(values) == (
        [2, 3, 4, 5, 6, 7] if scheme == "rest vs tapping" else [3, 4, 5, 6, 7]
    )


@pytest.mark.data
def test_the_dataset_has_no_s25_and_two_s01_runs() -> None:
    runs = discover_runs(DATASET_DIR)

    assert all(run.subject != 25 for run in runs)
    assert [run.run for run in runs if run.subject == 1] == [1, 2]
    assert len({run.subject for run in runs}) == 24
