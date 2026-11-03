"""Tests for formats/bids/read.py: a recording comes back with its markers, positions and age."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.core.events import Marker
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.formats.bids.paths import recording_path
from fnirs_analyses.formats.bids.read import check_optodes, read_bids_recording
from fnirs_analyses.formats.bids.write import import_recording

EVENTS = "sub-01_task-tapping_run-01_events.tsv"


def test_an_import_reads_back_identically(dataset: Path, snirf: Path, recording: Recording) -> None:
    target = recording_path(dataset, "01", "tapping", 1)
    import_recording(snirf, target, age=30)

    found = read_bids_recording(target)

    assert found.name == target.name
    np.testing.assert_array_equal(found.times, recording.times)
    np.testing.assert_array_equal(found.intensities, recording.intensities)
    assert found.channels == recording.channels
    assert found.sfreq == recording.sfreq
    # On the file's clock: first sample time + onset, bit for bit.
    assert found.markers == recording.markers
    assert Marker(101.1, "rest") in found.markers
    assert found.montage is not None
    assert found.montage.sources == recording.montage.sources
    assert found.montage.detectors == recording.montage.detectors
    assert found.montage.pairs == recording.montage.pairs
    assert found.participant_age_years == 30


def test_markers_come_from_events_tsv_not_the_snirf(dataset: Path, snirf: Path) -> None:
    target = recording_path(dataset, "01", "tapping", 1)
    import_recording(snirf, target)
    (target.parent / EVENTS).write_text(
        "onset\tduration\tvalue\textra\n2.5\t1\tgo\tx\n0.5\tn/a\tn/a\ty\n", encoding="utf-8"
    )

    assert read_bids_recording(target).markers == (Marker(102.5, "go"),)


def test_an_events_file_without_a_value_column_is_refused(dataset: Path, snirf: Path) -> None:
    target = recording_path(dataset, "01", "tapping", 1)
    import_recording(snirf, target)
    (target.parent / EVENTS).write_text("onset\tduration\ttrial_type\n0\t1\tgo\n", encoding="utf-8")

    with pytest.raises(ValueError, match=f"{EVENTS} needs the columns onset and value"):
        read_bids_recording(target)


def test_positions_are_converted_to_mm(dataset: Path, snirf: Path, recording: Recording) -> None:
    target = recording_path(dataset, "01", "tapping", 1)
    import_recording(snirf, target)
    nirs = target.parent
    rows = ["name\ttype\tx\ty\tz", "S1\tsource\t1\t2\t3", "S2\tsource\t0\t0\t0"]
    rows += [f"D{k}\tdetector\t{k}.5\t0\tn/a" for k in (1, 2)] + ["D3\tdetector\t0\t0\t0"]
    (nirs / "sub-01_optodes.tsv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    (nirs / "sub-01_coordsystem.json").write_text(
        json.dumps({"NIRSCoordinateSystem": "Other", "NIRSCoordinateUnits": "cm"}), encoding="utf-8"
    )

    # D1 and D2 have no z, so no detector is numbered without a gap: no positions.
    assert read_bids_recording(target).montage is None

    rows[3:5] = [f"D{k}\tdetector\t{k}.5\t0\t0" for k in (1, 2)]
    (nirs / "sub-01_optodes.tsv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    montage = read_bids_recording(target).montage
    assert montage.sources[0] == (10.0, 20.0, 30.0)
    assert montage.detectors[:2] == ((15.0, 0.0, 0.0), (25.0, 0.0, 0.0))
    assert montage.pairs == ("S1_D1", "S2_D2")  # the recording's pairs these optodes cover


def test_an_unknown_age_is_none(dataset: Path, snirf: Path) -> None:
    target = recording_path(dataset, "01", "tapping", 1)
    import_recording(snirf, target)

    assert read_bids_recording(target).participant_age_years is None


def test_a_recording_placed_in_a_dataset_gets_its_bids_files_on_first_read(
    dataset: Path, snirf: Path, recording: Recording
) -> None:
    target = recording_path(dataset, "01", "tapping", 1)
    target.parent.mkdir(parents=True)
    shutil.copyfile(snirf, target)

    found = read_bids_recording(target)

    assert (target.parent / EVENTS).is_file()
    assert (target.parent / "sub-01_optodes.tsv").is_file()
    assert found.markers == recording.markers
    assert "sub-01\tn/a" in (dataset / "participants.tsv").read_text(encoding="utf-8")


def test_a_shared_events_file_is_read_and_never_shadowed(dataset: Path, snirf: Path) -> None:
    target = recording_path(dataset, "01", "tapping", 1)
    target.parent.mkdir(parents=True)
    shutil.copyfile(snirf, target)
    (dataset / "task-tapping_events.tsv").write_text("onset\tvalue\n1\tgo\n", encoding="utf-8")

    found = read_bids_recording(target)

    assert not (target.parent / EVENTS).exists()
    assert found.markers == (Marker(101.0, "go"),)


def _optodes(folder: Path, rows: list[str], units: str | None = "mm") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    tsv = folder / "preset_optodes.tsv"
    tsv.write_text("\n".join(["name\ttype\tx\ty\tz", *rows]) + "\n", encoding="utf-8")
    if units is not None:
        coordsystem = folder / "preset_coordsystem.json"
        coordsystem.write_text(json.dumps({"NIRSCoordinateUnits": units}), encoding="utf-8")
    return tsv


def test_a_chosen_optode_file_must_cover_every_pair(tmp_path: Path, recording: Recording) -> None:
    optodes = [f"S{k}\tsource\t{k}\t0\t0" for k in range(1, 5)]
    optodes += [f"D{k}\tdetector\t{k}\t3\t0" for k in range(1, 4)]

    with pytest.raises(ValueError, match="has no positions for S4_D4"):
        check_optodes(_optodes(tmp_path / "a", optodes), recording.channels)
    covering = optodes + ["D4\tdetector\t4\t3\t0"]
    montage = check_optodes(_optodes(tmp_path / "b", covering, "cm"), recording.channels)
    assert montage.pairs == ("S1_D1", "S2_D2", "S3_D3", "S4_D4")
    assert montage.distances_mm(montage.pairs).tolist() == [30.0] * 4
    with pytest.raises(ValueError, match="has no coordsystem.json with its units"):
        check_optodes(_optodes(tmp_path / "c", covering, None), recording.channels)
    gaps = [row for row in covering if not row.startswith("S2")]
    with pytest.raises(ValueError, match="without gaps"):
        check_optodes(_optodes(tmp_path / "d", gaps), recording.channels)
