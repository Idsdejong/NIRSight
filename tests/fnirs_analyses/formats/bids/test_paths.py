"""Tests for formats/bids/paths.py: names, the dataset root, runs, captures and find_sidecar."""

from __future__ import annotations

from pathlib import Path

import pytest

from fnirs_analyses.formats.bids.paths import (
    build_name,
    capture_path,
    capture_target,
    dataset_root,
    find_sidecar,
    list_recordings,
    next_run,
    parse_name,
    recording_path,
    taken_runs,
)

RECORDING = "sub-01_task-tapping_run-01_nirs.snirf"


@pytest.fixture
def dataset(tmp_path: Path) -> Path:
    root = tmp_path / "study"
    root.mkdir()
    (root / "dataset_description.json").write_text("{}", encoding="utf-8")
    return root


def touch(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("", encoding="utf-8")
    return path


def test_a_name_parses_and_builds_in_bids_order() -> None:
    entities, suffix = parse_name("sub-01_ses-a_task-tapping_run-02_events.tsv")

    assert entities == {"sub": "01", "ses": "a", "task": "tapping", "run": "02"}
    assert suffix == "events.tsv"
    assert build_name({"run": "02", "task": "tapping", "sub": "01"}, "nirs.snirf") == (
        "sub-01_task-tapping_run-02_nirs.snirf"
    )


def test_bad_names_are_refused() -> None:
    with pytest.raises(ValueError, match="'dataset' is not key-value"):
        parse_name("dataset_description.json")
    with pytest.raises(ValueError, match=r"Unknown BIDS entities \['echo'\]"):
        build_name({"sub": "01", "echo": "1"}, "nirs.snirf")


def test_a_new_recording_has_a_two_digit_run(dataset: Path) -> None:
    path = recording_path(dataset, "01", "tapping", 3)

    assert path == dataset / "sub-01" / "nirs" / "sub-01_task-tapping_run-03_nirs.snirf"


def test_the_root_is_found_for_paths_that_do_not_exist_yet(dataset: Path, tmp_path: Path) -> None:
    assert dataset_root(dataset / "sub-09" / "nirs" / RECORDING) == dataset.absolute()
    with pytest.raises(ValueError, match="not inside a BIDS dataset"):
        dataset_root(tmp_path / RECORDING)


def test_a_capture_path_maps_back_to_its_recording(dataset: Path) -> None:
    recording = dataset / "sub-01" / "ses-a" / "nirs" / "sub-01_ses-a_task-x_run-01_nirs.snirf"

    capture = capture_path(recording)

    assert capture == dataset.absolute() / "sourcedata" / "nirsight" / recording.name
    assert capture_target(capture) == recording.absolute()


def test_recordings_are_listed_with_and_without_sessions(dataset: Path) -> None:
    second = touch(dataset / "sub-02" / "nirs" / "sub-02_task-x_run-01_nirs.snirf")
    session = touch(dataset / "sub-01" / "ses-a" / "nirs" / "sub-01_ses-a_task-x_run-01_nirs.snirf")
    first = touch(dataset / "sub-01" / "nirs" / RECORDING)
    touch(dataset / "sub-01" / "nirs" / "sub-01_task-tapping_run-01_events.tsv")

    assert list_recordings(dataset) == sorted([first, session, second])


def test_the_next_run_counts_recordings_and_captures_of_that_subject_and_task(
    dataset: Path,
) -> None:
    assert next_run(dataset, "01", "tapping") == 1
    touch(recording_path(dataset, "01", "tapping", 2))
    touch(recording_path(dataset, "01", "rest", 7))
    touch(recording_path(dataset, "02", "tapping", 9))
    assert next_run(dataset, "01", "tapping") == 3
    touch(capture_path(recording_path(dataset, "01", "tapping", 3)))
    assert next_run(dataset, "01", "tapping") == 4
    assert taken_runs(dataset, "01", "tapping") == {2, 3}


def test_a_subject_file_applies_to_each_of_its_recordings(dataset: Path) -> None:
    recording = dataset / "sub-01" / "nirs" / RECORDING
    optodes = touch(dataset / "sub-01" / "nirs" / "sub-01_optodes.tsv")
    touch(dataset / "sub-02" / "nirs" / "sub-02_optodes.tsv")

    assert find_sidecar(recording, "optodes.tsv") == optodes
    assert find_sidecar(recording, "coordsystem.json") is None


def test_the_nearest_folder_wins_and_other_runs_never_apply(dataset: Path) -> None:
    recording = (
        dataset / "sub-01" / "ses-a" / "nirs" / "sub-01_ses-a_task-tapping_run-01_nirs.snirf"
    )
    shared = touch(dataset / "task-tapping_events.tsv")
    touch(dataset / "sub-01" / "ses-a" / "nirs" / "sub-01_ses-a_task-tapping_run-02_events.tsv")

    assert find_sidecar(recording, "events.tsv") == shared
    nearer = touch(dataset / "sub-01" / "sub-01_task-tapping_events.tsv")
    assert find_sidecar(recording, "events.tsv") == nearer


def test_two_files_that_apply_in_one_folder_are_an_error(dataset: Path) -> None:
    recording = dataset / "sub-01" / "nirs" / RECORDING
    touch(dataset / "sub-01" / "nirs" / "sub-01_task-tapping_events.tsv")
    touch(dataset / "sub-01" / "nirs" / "sub-01_run-01_events.tsv")

    with pytest.raises(ValueError, match="Both sub-01_run-01_events.tsv, sub-01_task-tapping"):
        find_sidecar(recording, "events.tsv")
