"""Tests for tools/datasets/sport2_to_bids.py on a one-subject dataset shaped like Sport2."""

from __future__ import annotations

import json
from pathlib import Path

from fnirs_analyses.core.json_files import write_json
from fnirs_analyses.formats.bids.read import read_bids_recording
from tests.fnirs_analyses import helpers
from tools.datasets.sport2_to_bids import convert

STEM = "sub-Sub3_task-Motor_run-3_"


def sport2_like(root: Path) -> Path:
    """Write a dataset with Sport2's layout: one subject whose only run is numbered 3."""
    nirs = root / "sub-Sub3" / "nirs"
    nirs.mkdir(parents=True)
    write_json(root / "dataset_description.json", {"Name": "Sport2", "BIDSVersion": "1.10.0"})
    (root / "participants.tsv").write_text(
        "participant_id\tgender\tage\nsub-Sub3\tM\t19\n", encoding="utf-8"
    )
    (root / "participants.json").write_text('{"gender": null, "age": null}', encoding="utf-8")
    (root / "sub-Sub3" / "sub-Sub3_scans.tsv").write_text(
        f"filename\tacq_time\nnirs/{STEM}nirs.snirf\t2024-11-20 10:12:39\n", encoding="utf-8"
    )
    synthetic = helpers.synthetic_recording(n_pairs=2)
    helpers.write_snirf(helpers.as_recording(synthetic), nirs / f"{STEM}nirs.snirf")
    helpers.write_nirs(nirs / f"{STEM}nirs.nirs", synthetic)
    write_json(nirs / f"{STEM}nirs.json", {"TaskName": "Motor", "Manufacturer": "NIRx"})
    (nirs / f"{STEM}events.tsv").write_text("onset\tduration\ttrial_type\tvalue\n0\t0\t0\t0\n")
    write_json(nirs / f"{STEM}events.json", {"onset": {"Description": "Onset"}})
    (nirs / f"{STEM}channels.tsv").write_text("name\ttype\tsource\tdetector\n", encoding="utf-8")
    (nirs / "sub-Sub3_optodes.tsv").write_text(
        "name\ttype\tx\ty\tz\nS1\tsource\t0\t0\t0\nS2\tsource\t9\t0\t0\n"
        "D1\tdetector\t3\t0\t0\nD2\tdetector\t12\t0\t0\n",
        encoding="utf-8",
    )
    write_json(nirs / "sub-Sub3_coordsystem.json", {"NIRSCoordinateUnits": "cm", "Nz": [0, 1]})
    write_json(nirs / "sub-Sub3_optodes.json", {"name": {"Description": "Optode name"}})
    (root / "sourcedata").mkdir()
    (root / "sourcedata" / "Sub3M.snirf").write_bytes(b"original")
    return root


def test_everything_is_carried_over_and_the_run_starts_at_one(tmp_path: Path) -> None:
    source = sport2_like(tmp_path / "raw")
    target = tmp_path / "bids" / "sport2"

    report = convert(source, target)

    lines = report.lines(source, target)
    assert not any("not carried over" in line for line in lines)
    assert lines[-1] == "No JSON key or TSV column was lost."
    new = target / "sub-Sub3" / "nirs" / "sub-Sub3_task-Motor_run-01_nirs.snirf"
    recording = read_bids_recording(new)
    assert recording.participant_age_years == 19
    assert [marker.value for marker in recording.markers][:3] == ["1", "3", "2"]
    assert recording.montage.distances_mm(["S1_D1", "S2_D2"]).tolist() == [30.0, 30.0]
    events = (new.parent / "sub-Sub3_task-Motor_run-01_events.tsv").read_text(encoding="utf-8")
    assert events.splitlines()[1:3] == ["0.0\t20.0\tinitial rest\t1", "20.0\t10.0\tthumb\t3"]
    sidecar = json.loads(new.with_name("sub-Sub3_task-Motor_run-01_nirs.json").read_text("utf-8"))
    assert sidecar["Manufacturer"] == "NIRx" and sidecar["NIRSChannelCount"] == 4
    assert (target / "participants.tsv").read_bytes() == (source / "participants.tsv").read_bytes()
    gender = json.loads((target / "participants.json").read_text(encoding="utf-8"))["gender"]
    assert gender == {"Description": "gender, as recorded"}
    assert (target / "sub-Sub3" / "sub-Sub3_scans.tsv").read_text(encoding="utf-8").splitlines()[
        1
    ] == "nirs/sub-Sub3_task-Motor_run-01_nirs.snirf\t2024-11-20T10:12:39"
    assert (target / "sourcedata" / "Sub3M.snirf").read_bytes() == b"original"
    assert (target / "sourcedata" / "sub-Sub3" / "nirs" / f"{STEM}nirs.nirs").is_file()
    assert (new.parent / "sub-Sub3_optodes.json").is_file()
