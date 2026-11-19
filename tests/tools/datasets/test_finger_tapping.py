"""Tests for datasets/finger_tapping.py: run discovery and its quirks, notes and demographics."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from openpyxl import Workbook

from fnirs_analyses.classify.model import NO_CLASS
from fnirs_analyses.classify.windows import WindowSpec, grid_ends, label_margins
from fnirs_analyses.core.baseline import BaselineMarkers, BaselineWindow, resolve
from fnirs_analyses.core.events import Marker
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.formats import read_recording
from tests.fnirs_analyses.helpers import DATASET_DIR
from tools.datasets.finger_tapping import (
    L1,
    L2,
    L2B,
    L3,
    L3B,
    L4,
    LABEL_SCHEMES,
    LONG_INITIAL_REST,
    MARKERS,
    REST_AT_BOTH_ENDS,
    discover_runs,
    find_run,
    read_ages,
)


def make_tree(root: Path, files: list[str]) -> Path:
    for name in files:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"")
    return root


def names(root: Path) -> list[str]:
    return [run.name for run in discover_runs(root)]


@pytest.mark.parametrize(
    ("scheme", "names", "chance"),
    [
        (L1, ("rest", "tapping"), 1 / 2),
        (L2, ("rest", "thumb", "other"), 1 / 3),
        (L2B, ("thumb", "other"), 1 / 2),
        (L3B, ("thumb", "index_middle", "ring_little"), 1 / 3),
        (L3, ("rest", "thumb", "index_middle", "ring_little"), 1 / 4),
        (L4, ("index_middle", "ring_little"), 1 / 2),
    ],
    ids=["L1", "L2", "L2b", "L3b", "L3", "L4"],
)
def test_the_label_schemes_have_their_classes_and_chance(scheme, names, chance) -> None:
    assert scheme.classes.names == names
    assert scheme.chance == chance
    assert LABEL_SCHEMES[scheme.name] is scheme


def test_every_finger_has_its_class_and_rest_is_only_the_between_trial_rest() -> None:
    expected = {
        "L1": {"thumb": 1, "index": 1, "middle": 1, "ring": 1, "little": 1, "rest": 0},
        "L2": {"thumb": 1, "index": 2, "middle": 2, "ring": 2, "little": 2, "rest": 0},
        "L2b": {"thumb": 0, "index": 1, "middle": 1, "ring": 1, "little": 1, "rest": NO_CLASS},
        "L3b": {"thumb": 0, "index": 1, "middle": 1, "ring": 2, "little": 2, "rest": NO_CLASS},
        "L3": {"thumb": 1, "index": 2, "middle": 2, "ring": 3, "little": 3, "rest": 0},
        "L4": {
            "thumb": NO_CLASS,
            "index": 0,
            "middle": 0,
            "ring": 1,
            "little": 1,
            "rest": NO_CLASS,
        },
    }
    for name, classes_of in expected.items():
        classes = LABEL_SCHEMES[name].classes
        assert {label: classes.index_of(label) for label in classes_of} == classes_of
        assert classes.index_of("initial rest") == NO_CLASS
        assert classes.index_of("final rest") == NO_CLASS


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
            "S19/S19R2_TRIM.nirs",
            "S20/S20R2_TRIM.nirs",
        ],
    )

    notes = {run.name: run.notes for run in discover_runs(tmp_path)}

    assert notes == {
        "S02R3": (),
        "S02R4": (REST_AT_BOTH_ENDS,),
        "S18R1": (),
        "S19R2": (LONG_INITIAL_REST,),
        "S20R2": (REST_AT_BOTH_ENDS,),
    }


def test_find_run(tmp_path: Path) -> None:
    make_tree(tmp_path, ["S01/S01R1_TRIM.nirs", "S01/S01R2_TRIM.nirs"])

    assert find_run(tmp_path, 1, 2).name == "S01R2"
    with pytest.raises(ValueError, match="No run 3 of subject 1"):
        find_run(tmp_path, 1, 3)
    with pytest.raises(ValueError, match="Subject 25 is excluded"):
        find_run(tmp_path, 25, 1)


@pytest.mark.data
def test_the_dataset_has_no_s25_and_two_s01_runs() -> None:
    runs = discover_runs(DATASET_DIR)

    assert all(run.subject != 25 for run in runs)
    assert [run.run for run in runs if run.subject == 1] == [1, 2]
    assert len({run.subject for run in runs}) == 24


@pytest.fixture(scope="module")
def baselines() -> dict[str, tuple[Recording, BaselineWindow]]:
    """Return every run on the session axis with its baseline-markers window."""
    if not DATASET_DIR.is_dir():
        pytest.skip("needs the dataset")
    found = {}
    for run in discover_runs(DATASET_DIR):
        recording = read_recording(run.path)
        origin = float(recording.times[0])
        recording = replace(
            recording,
            times=recording.times - origin,
            markers=tuple(Marker(m.time - origin, m.value) for m in recording.markers),
        )
        window = resolve(BaselineMarkers(), 0.0, recording.markers, MARKERS)
        assert window is not None, run.name
        found[run.name] = (recording, window)
    return found


@pytest.mark.data
def test_the_long_initial_rest_is_in_s19(
    baselines: dict[str, tuple[Recording, BaselineWindow]],
) -> None:
    lengths = {name: window.end - window.start for name, (_, window) in baselines.items()}

    assert lengths["S19R1"] == pytest.approx(120.064, abs=0.01)
    assert lengths["S19R2"] == pytest.approx(120.064, abs=0.01)
    assert lengths["S18R1"] == pytest.approx(19.968, abs=0.01)
    assert lengths["S18R2"] == pytest.approx(19.968, abs=0.01)


@pytest.mark.data
def test_no_label_time_lies_near_a_marker(
    baselines: dict[str, tuple[Recording, BaselineWindow]],
) -> None:
    spec = WindowSpec()
    for name, (recording, window) in baselines.items():
        ends = grid_ends(spec.first_end(window.end), spec.step_seconds, 0, recording.times[-1])

        margins = label_margins(recording.markers, ends, spec.delay_seconds)

        assert margins.min() >= 0.3, name


def write_demographics(root: Path, rows: list[tuple[object, ...]]) -> Path:
    """Write a small demographics workbook for validation tests."""
    workbook = Workbook()
    for row in rows:
        workbook.active.append(row)
    path = root / "SubjectDemographics.xlsx"
    workbook.save(path)
    workbook.close()
    return path


def test_ages_are_read_by_subject_without_changing_the_workbook(tmp_path: Path) -> None:
    path = write_demographics(
        tmp_path, [("Age", "Subject"), (34, "s03"), (32, "S01"), (None, "s25")]
    )
    before = path.read_bytes()

    assert read_ages(tmp_path, {1, 3}) == {3: 34, 1: 32}
    assert path.read_bytes() == before


def test_totals_footer_without_subject_or_age_is_ignored(tmp_path: Path) -> None:
    write_demographics(
        tmp_path, [("Subject", "Age", "Runs"), ("s01", 32, 2), (None, None, "Total")]
    )
    assert read_ages(tmp_path, {1}) == {1: 32}


@pytest.mark.parametrize("age", [None, "32", 32.5, 0, -1, True, "=30+2"])
def test_invalid_ages_never_fall_back_to_zero(tmp_path: Path, age: object) -> None:
    write_demographics(tmp_path, [("Subject", "Age"), ("s01", age)])
    with pytest.raises(ValueError, match="positive whole number"):
        read_ages(tmp_path, {1})


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ([("subject", "Age"), ("s01", 32)], "Subject and one Age column"),
        ([("Subject", "Age"), ("s02", 32)], "missing ages for S01"),
        ([("Subject", "Age"), ("s01", 32), ("S01", 32)], "duplicate age for S01"),
        ([("Subject", "Age"), ("unknown", 32)], "invalid Subject"),
    ],
)
def test_incomplete_or_ambiguous_demographics_raise(
    tmp_path: Path, rows: list[tuple[object, object]], message: str
) -> None:
    write_demographics(tmp_path, rows)
    with pytest.raises(ValueError, match=message):
        read_ages(tmp_path, {1})


def test_missing_workbook_and_excluded_subject_raise(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="demographics workbook"):
        read_ages(tmp_path, {1})
    with pytest.raises(ValueError, match="Subject 25 is excluded"):
        read_ages(tmp_path, {25})


@pytest.mark.data
def test_published_ages_cover_every_included_subject() -> None:
    if not (DATASET_DIR / "SubjectDemographics.xlsx").is_file():
        pytest.skip("needs the demographics workbook")
    ages = read_ages(DATASET_DIR, {run.subject for run in discover_runs(DATASET_DIR)})
    assert set(ages) == set(range(1, 25))
    assert (ages[1], ages[3], ages[24]) == (32, 34, 34)
