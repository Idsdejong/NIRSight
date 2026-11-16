"""Tests for formats/bids/write.py: datasets, imports, captures and the official validator."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.core.recording import Recording
from fnirs_analyses.formats.bids import write
from fnirs_analyses.formats.bids.paths import capture_path, recording_path
from fnirs_analyses.formats.bids.read import read_bids_recording
from fnirs_analyses.formats.bids.write import (
    create_dataset,
    finalize_capture,
    import_recording,
    write_positions,
)
from fnirs_analyses.session.capture import Capture
from fnirs_analyses.sources.file import FileSource
from tests.fnirs_analyses import helpers

VALIDATOR = shutil.which("bids-validator-deno")


def lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def test_a_new_dataset_has_its_description_participants_and_derivatives(dataset: Path) -> None:
    description = json.loads((dataset / "dataset_description.json").read_text(encoding="utf-8"))

    assert description == {"Name": "study", "BIDSVersion": "1.10.0", "DatasetType": "raw"}
    assert lines(dataset / "participants.tsv") == ["participant_id\tage"]
    assert lines(dataset / ".bidsignore") == ["nirsight.json", "stimulus.json"]
    assert (dataset / "derivatives" / "nirsight" / "dataset_description.json").is_file()
    with pytest.raises(FileExistsError, match="already a BIDS dataset"):
        create_dataset(dataset, "again")


def test_an_import_writes_the_recording_and_its_bids_files(dataset: Path, snirf: Path) -> None:
    target = recording_path(dataset, "01", "tapping", 1)

    import_recording(snirf, target, age=30, names={"3": "task", "2": "rest"})

    nirs = target.parent
    assert target.read_bytes() == snirf.read_bytes()
    assert sorted(path.name for path in nirs.iterdir()) == [
        "sub-01_coordsystem.json",
        "sub-01_optodes.tsv",
        "sub-01_task-tapping_run-01_channels.tsv",
        "sub-01_task-tapping_run-01_events.json",
        "sub-01_task-tapping_run-01_events.tsv",
        "sub-01_task-tapping_run-01_nirs.json",
        "sub-01_task-tapping_run-01_nirs.snirf",
    ]
    assert lines(dataset / "participants.tsv")[1] == "sub-01\t30"
    assert lines(dataset / "sub-01" / "sub-01_scans.tsv") == [
        "filename\tacq_time",
        "nirs/sub-01_task-tapping_run-01_nirs.snirf\t2026-01-01T00:00:00",
    ]
    sidecar = json.loads((nirs / "sub-01_task-tapping_run-01_nirs.json").read_text("utf-8"))
    assert sidecar["TaskName"] == "tapping"
    assert sidecar["NIRSChannelCount"] == 8
    assert lines(nirs / "sub-01_task-tapping_run-01_channels.tsv")[1] == (
        "S1_D1 760\tNIRSCWAMPLITUDE\tS1\tD1\t760\tn/a"
    )


def test_events_have_raw_values_names_and_durations_by_the_block_rule(
    dataset: Path, snirf: Path
) -> None:
    target = recording_path(dataset, "01", "tapping", 1)

    import_recording(snirf, target, names={"3": "task", "2": "rest"})

    rows = lines(target.parent / "sub-01_task-tapping_run-01_events.tsv")
    assert rows[:4] == [
        "onset\tduration\ttrial_type\tvalue",
        "0.0\t1.0999999999999943\t1\t1",  # unmapped: trial_type is the value
        "1.0999999999999943\t18.900000000000006\trest\trest",
        "20.0\t10.0\ttask\t3",
    ]
    # Two markers at 45 s share their end; the last marker lasts until the last sample.
    assert rows[5:7] == ["45.0\t10.0\trest\trest", "45.0\t10.0\ttask\t3"]
    assert rows[-1] == "105.0\t14.75\trest\t2"
    levels = json.loads(
        (target.parent / "sub-01_task-tapping_run-01_events.json").read_text("utf-8")
    )["trial_type"]["Levels"]
    assert levels == {
        "1": "marker value 1",
        "rest": "marker value rest, 2",
        "task": "marker value 3",
    }


def test_a_nirs_file_is_converted_to_snirf(dataset: Path, tmp_path: Path) -> None:
    synthetic = helpers.synthetic_recording(n_pairs=2)
    source = tmp_path / "run.nirs"
    helpers.write_nirs(source, synthetic)
    target = recording_path(dataset, "01", "tapping", 1)

    import_recording(source, target)

    found = read_bids_recording(target)
    np.testing.assert_array_equal(found.times, synthetic.times)
    np.testing.assert_array_equal(found.intensities, synthetic.intensities)
    assert [marker.value for marker in found.markers] == synthetic.marker_values.tolist()
    assert lines(dataset / "sub-01" / "sub-01_scans.tsv")[1].endswith("\tn/a")
    assert not target.with_name(target.name + ".part").exists()


def test_a_relative_target_works(
    dataset: Path, snirf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(dataset.parent)

    import_recording(
        snirf, Path(dataset.name) / "sub-01" / "nirs" / "sub-01_task-x_run-01_nirs.snirf"
    )

    assert lines(dataset / "sub-01" / "sub-01_scans.tsv")[1].startswith("nirs/sub-01_task-x_run-01")


def test_an_existing_recording_is_never_overwritten(dataset: Path, snirf: Path) -> None:
    target = recording_path(dataset, "01", "tapping", 1)
    import_recording(snirf, target)
    before = {path: path.read_bytes() for path in dataset.rglob("*") if path.is_file()}

    with pytest.raises(FileExistsError, match="choose another run"):
        import_recording(snirf, target, age=40)

    assert {path: path.read_bytes() for path in dataset.rglob("*") if path.is_file()} == before


def test_positions_from_a_file_replace_the_subjects_and_need_its_coordsystem(
    dataset: Path, snirf: Path, tmp_path: Path
) -> None:
    given = tmp_path / "positions" / "sub-x_optodes.tsv"
    given.parent.mkdir()
    given.write_text("name\ttype\tx\ty\tz\nS1\tsource\t1\t2\t3\n", encoding="utf-8")
    target = recording_path(dataset, "01", "tapping", 1)
    import_recording(snirf, target)
    before = (target.parent / "sub-01_optodes.tsv").read_bytes()

    with pytest.raises(FileNotFoundError, match="needs sub-x_coordsystem.json next to it"):
        write_positions(target, optodes=given)
    assert (target.parent / "sub-01_optodes.tsv").read_bytes() == before

    coordsystem = given.with_name("sub-x_coordsystem.json")
    coordsystem.write_text('{"NIRSCoordinateUnits": "mm", "Extra": 1}', encoding="utf-8")
    written = write_positions(target, optodes=given)
    assert written == (
        target.parent / "sub-01_optodes.tsv",
        target.parent / "sub-01_coordsystem.json",
    )
    assert written[0].read_bytes() == given.read_bytes()
    assert written[1].read_bytes() == coordsystem.read_bytes()


def test_edited_positions_are_written_in_mm_keeping_the_coordsystem_fields(
    dataset: Path, snirf: Path, recording: Recording
) -> None:
    target = recording_path(dataset, "01", "tapping", 1)
    import_recording(snirf, target)
    coordsystem = target.parent / "sub-01_coordsystem.json"
    coordsystem.write_text(
        json.dumps(
            {
                "NIRSCoordinateUnits": "cm",
                "NIRSCoordinateSystem": "CapTrak",
                "AnatomicalLandmarkCoordinates": {"Nz": [1.0, 2.0, 3.0]},
            }
        ),
        encoding="utf-8",
    )
    moved = replace(recording.montage, sources=((1.5, 0.0, 0.0),) * 4)

    write_positions(target, montage=moved)

    fields = json.loads(coordsystem.read_text(encoding="utf-8"))
    assert fields == {
        "NIRSCoordinateUnits": "mm",
        "NIRSCoordinateSystem": "CapTrak",
        "AnatomicalLandmarkCoordinates": {"Nz": [10.0, 20.0, 30.0]},
    }
    assert read_bids_recording(target).montage == replace(moved, pairs=recording.montage.pairs)
    with pytest.raises(ValueError, match="give optodes or montage"):
        write_positions(target)


def test_later_recordings_keep_the_subjects_files_and_participant_row(
    dataset: Path, snirf: Path, recording: Recording, tmp_path: Path
) -> None:
    import_recording(snirf, recording_path(dataset, "01", "tapping", 1), age=30)
    optodes = (dataset / "sub-01" / "nirs" / "sub-01_optodes.tsv").read_bytes()
    moved = replace(recording, montage=replace(recording.montage, sources=((0, 0, 0),) * 4))
    other = helpers.write_snirf(moved, tmp_path / "moved.snirf")

    import_recording(other, recording_path(dataset, "01", "tapping", 2), age=31)

    assert (dataset / "sub-01" / "nirs" / "sub-01_optodes.tsv").read_bytes() == optodes
    assert lines(dataset / "participants.tsv") == ["participant_id\tage", "sub-01\t30"]
    assert len(lines(dataset / "sub-01" / "sub-01_scans.tsv")) == 3


def test_a_new_participant_row_fills_unknown_columns(dataset: Path, snirf: Path) -> None:
    (dataset / "participants.tsv").write_text(
        "participant_id\tsex\tage\nsub-07\tF\t22\n", encoding="utf-8"
    )

    import_recording(snirf, recording_path(dataset, "01", "tapping", 1))

    assert lines(dataset / "participants.tsv")[2] == "sub-01\tn/a\tn/a"


def write_capture(recording: Recording, dataset: Path) -> Path:
    capture = capture_path(recording_path(dataset, "01", "tapping", 1))
    capture.parent.mkdir(parents=True)
    return helpers.write_snirf(recording, capture)


def test_a_finalized_capture_moves_into_place(dataset: Path, recording: Recording) -> None:
    capture = write_capture(recording, dataset)

    target = finalize_capture(capture, age=25, names={"3": "task"})

    assert target == recording_path(dataset, "01", "tapping", 1)
    assert not capture.exists()
    found = read_bids_recording(target)
    assert found.markers == recording.markers
    assert found.participant_age_years == 25


def test_a_finalize_that_fails_leaves_the_capture_and_a_retry_completes_it(
    dataset: Path, recording: Recording, monkeypatch: pytest.MonkeyPatch
) -> None:
    capture = write_capture(recording, dataset)
    events = recording_path(dataset, "01", "tapping", 1).with_name(
        "sub-01_task-tapping_run-01_events.tsv"
    )

    def broken(*args: object) -> None:
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(write, "_write_channels", broken)
        with pytest.raises(OSError, match="disk full"):
            finalize_capture(capture)
    assert capture.is_file()
    written = events.read_bytes()

    target = finalize_capture(capture)

    assert target.is_file() and not capture.exists()
    assert events.read_bytes() == written  # only what was missing is written
    assert target.with_name("sub-01_task-tapping_run-01_channels.tsv").is_file()


def test_a_capture_without_markers_gets_an_empty_events_file(
    dataset: Path, recording: Recording
) -> None:
    capture = write_capture(replace(recording, markers=()), dataset)

    target = finalize_capture(capture)

    assert lines(target.with_name("sub-01_task-tapping_run-01_events.tsv")) == [
        "onset\tduration\ttrial_type\tvalue"
    ]
    assert read_bids_recording(target).markers == ()


@pytest.mark.skipif(VALIDATOR is None, reason="bids-validator-deno is not installed")
def test_the_official_validator_finds_no_errors(
    dataset: Path, snirf: Path, recording: Recording, tmp_path: Path
) -> None:
    import_recording(snirf, recording_path(dataset, "01", "tapping", 1), age=30)
    nirs = tmp_path / "run.nirs"
    helpers.write_nirs(nirs, helpers.synthetic_recording(n_pairs=2))
    import_recording(nirs, recording_path(dataset, "02", "tapping", 1))
    capture = Capture(
        capture_path(recording_path(dataset, "03", "tapping", 1)),
        replace(FileSource(recording).info, kind="lsl"),
        "03",
    )
    capture.write(
        recording.times - recording.times[0],
        recording.intensities,
        np.array([-0.5, 2.0]),
        np.array(["rest", "3"]),
    )
    capture.close()
    finalize_capture(capture.path)

    result = subprocess.run(
        [VALIDATOR, str(dataset), "--format", "json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=300,
    )

    issues = json.loads(result.stdout)["issues"]["issues"]
    errors = [issue for issue in issues if issue["severity"] == "error"]
    assert errors == []
