"""Tests for tools/datasets/finger_tapping_to_bids.py on a small dataset of the same shape."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from openpyxl import Workbook

from fnirs_analyses.core.baseline import BaselineMarkers, FirstSeconds
from fnirs_analyses.formats.bids.paths import list_recordings
from fnirs_analyses.formats.bids.read import read_bids_recording
from fnirs_analyses.formats.bids.tsv import read_tsv
from fnirs_analyses.session.dataset import load_config
from tests.fnirs_analyses import helpers
from tools.datasets.finger_tapping import MARKERS, S25_MARKERS, discover_runs
from tools.datasets.finger_tapping_to_bids import convert

BLOCKS = ((1, 20.0), (3, 10.0), (2, 10.0), (8, 20.0))
BOTH_ENDS = ((1, 30.0), (3, 10.0), (2, 10.0), (1, 30.0))
S25_BLOCKS = ((0, 30.0), (1, 10.0), (0, 15.0), (2, 10.0), (0, 15.0))
SUBJECTS = {1: 1, 7: 2, 20: 1, 25: 1}


def write_run(root: Path, name: str, blocks: tuple[tuple[int, float], ...]) -> None:
    """Write a run and its filtered twin."""
    folder = root / name[:3]
    folder.mkdir(parents=True, exist_ok=True)
    recording = helpers.as_recording(helpers.synthetic_recording(n_pairs=2, blocks=blocks))
    helpers.write_snirf(recording, folder / f"{name}_TRIM.snirf")
    shutil.copyfile(folder / f"{name}_TRIM.snirf", folder / f"{name}_TRIM_CC_filtered.snirf")


def write_workbook(root: Path, runs: dict[int, int]) -> None:
    workbook = Workbook()
    workbook.active.append(("Subject", "Age", "Hand dominance", "Education", "Gender", "Runs"))
    for subject, count in runs.items():
        workbook.active.append((f"s{subject:02d}", 30, "Right", "Bachelor", "F", count))
    workbook.active.append((None, None, None, None, "Total", sum(runs.values())))
    workbook.save(root / "SubjectDemographics.xlsx")


@pytest.fixture
def source(tmp_path: Path) -> Path:
    root = tmp_path / "raw"
    write_run(root, "S01R1", BLOCKS)
    write_run(root, "S07R1", BLOCKS)
    write_run(root, "S07S2", BLOCKS)  # S for R, as in the original
    write_run(root, "S20R1", BOTH_ENDS)
    write_run(root, "S25R1", S25_BLOCKS)
    write_workbook(root, SUBJECTS)
    (root / "Experimental notes.txt").write_text("notes", encoding="utf-8")
    (root / "S01" / "EventAverage.csv").write_text("average", encoding="utf-8")
    return root


def event_rows(recording: Path) -> list[dict[str, str]]:
    return read_tsv(recording.with_name(recording.name.replace("nirs.snirf", "events.tsv")))[1]


def test_every_file_is_carried_over_and_s25_stays_apart(source: Path, tmp_path: Path) -> None:
    target, s25 = tmp_path / "bids" / "main", tmp_path / "bids" / "s25"

    report = convert(source, target, s25)

    assert not any("not carried over" in line for line in report.lines(source, tmp_path / "bids"))
    assert [path.name for path in list_recordings(target)] == [
        "sub-01_task-tapping_run-01_nirs.snirf",
        "sub-07_task-tapping_run-01_nirs.snirf",
        "sub-07_task-tapping_run-02_nirs.snirf",
        "sub-20_task-tapping_run-01_nirs.snirf",
    ]
    assert [path.name for path in list_recordings(s25)] == ["sub-25_task-tapping_run-01_nirs.snirf"]
    new = target / "sub-07" / "nirs" / "sub-07_task-tapping_run-02_nirs.snirf"
    assert new.read_bytes() == (source / "S07" / "S07S2_TRIM.snirf").read_bytes()
    filtered = (
        target / "derivatives" / "satori" / "sub-07" / "nirs"
    ) / "sub-07_task-tapping_run-02_desc-ccfiltered_nirs.snirf"
    assert filtered.read_bytes() == (source / "S07" / "S07S2_TRIM_CC_filtered.snirf").read_bytes()
    assert (target / "sourcedata" / "S01" / "EventAverage.csv").read_text("utf-8") == "average"
    assert (s25 / "sourcedata" / "Experimental notes.txt").read_text("utf-8") == "notes"


def test_the_datasets_read_with_their_own_markers_and_participants(
    source: Path, tmp_path: Path
) -> None:
    target, s25 = tmp_path / "main", tmp_path / "s25"

    convert(source, target, s25)

    main_config, s25_config = load_config(target), load_config(s25)
    assert main_config.task == s25_config.task == "tapping"
    assert main_config.settings.markers == MARKERS
    assert main_config.settings.baseline_rule == BaselineMarkers()
    assert s25_config.settings.markers == S25_MARKERS
    assert s25_config.settings.baseline_rule == FirstSeconds()
    recording = read_bids_recording(target / "sub-01/nirs/sub-01_task-tapping_run-01_nirs.snirf")
    assert recording.participant_age_years == 30
    assert recording.montage is not None
    columns, rows = read_tsv(target / "participants.tsv")
    assert columns == ["participant_id", "age", "gender", "handedness", "education", "runs"]
    assert [row["participant_id"] for row in rows] == ["sub-01", "sub-07", "sub-20"]
    assert rows[1]["runs"] == "2"
    assert [row["participant_id"] for row in read_tsv(s25 / "participants.tsv")[1]] == ["sub-25"]


def test_rests_with_one_value_are_named_by_position_and_keep_it(
    source: Path, tmp_path: Path
) -> None:
    target, s25 = tmp_path / "main", tmp_path / "s25"

    convert(source, target, s25)

    both_ends = target / "sub-20/nirs/sub-20_task-tapping_run-01_nirs.snirf"
    rows = event_rows(both_ends)
    assert [(row["trial_type"], row["value"]) for row in rows] == [
        ("initial rest", "1"),
        ("thumb", "3"),
        ("rest", "2"),
        ("final rest", "1"),
    ]
    sidecar = json.loads(
        both_ends.with_name("sub-20_task-tapping_run-01_events.json").read_text("utf-8")
    )
    assert sidecar["trial_type"]["Levels"]["final rest"] == "marker value 1"
    assert sidecar["value"]  # the description of value is kept
    rows = event_rows(s25 / "sub-25/nirs/sub-25_task-tapping_run-01_nirs.snirf")
    assert [(row["trial_type"], row["value"]) for row in rows] == [
        ("initial rest", "0"),
        ("thumb", "1"),
        ("rest", "0"),
        ("index", "2"),
        ("final rest", "0"),
    ]
    normal = event_rows(target / "sub-01/nirs/sub-01_task-tapping_run-01_nirs.snirf")
    assert normal[-1]["trial_type"] == "final rest" and normal[-1]["value"] == "8"


def test_an_existing_dataset_is_refused_before_anything_is_written(
    source: Path, tmp_path: Path
) -> None:
    target, s25 = tmp_path / "main", tmp_path / "s25"
    s25.mkdir()

    with pytest.raises(FileExistsError, match="delete it to convert again"):
        convert(source, target, s25)

    assert not target.exists()


def test_a_workbook_that_disagrees_with_the_folders_is_refused(
    source: Path, tmp_path: Path
) -> None:
    write_workbook(source, {**SUBJECTS, 1: 3})

    with pytest.raises(ValueError, match="S01"):
        convert(source, tmp_path / "main", tmp_path / "s25")

    assert not (tmp_path / "main").exists()


def test_discovery_reads_the_snirf_runs_and_can_include_s25(source: Path) -> None:
    assert [run.name for run in discover_runs(source)] == []
    found = discover_runs(source, extension=".snirf", excluded=())
    assert [run.name for run in found] == ["S01R1", "S07R1", "S07R2", "S20R1", "S25R1"]
    assert [run.name for run in discover_runs(source, extension=".snirf")][-1] == "S20R1"
