"""Write BIDS datasets and recordings.

- ``create_dataset`` starts a dataset.
- ``import_recording`` (a file from outside) and ``finalize_capture`` (an LSL capture) add a
  recording. They refuse a target whose SNIRF exists, write the missing BIDS files and the
  ``scans.tsv`` row, and put the SNIRF in place last. The SNIRF is the commit point: a failure
  before it leaves no SNIRF, and calling again writes only what is still missing.
- ``complete_recording`` writes whichever BIDS files a recording lacks: ``events.tsv``/``.json``,
  ``channels.tsv``, ``nirs.json``, the subject's ``optodes.tsv``/``coordsystem.json`` (from the
  recording's own positions) and the participant row. A file that already applies
  (``find_sidecar``) is never written or replaced.
- ``write_positions`` is the one path that replaces files: the optode files that apply to a
  recording (else the subject's new ones), from a chosen pair of files or from edited positions.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path

import numpy as np

from fnirs_analyses.core.channels import parse_pair
from fnirs_analyses.core.events import blocks
from fnirs_analyses.core.json_files import read_json, write_json
from fnirs_analyses.core.montage import Montage, millimetres_per
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.formats import read_recording
from fnirs_analyses.formats.bids.paths import (
    DESCRIPTION,
    RECORDING_SUFFIX,
    build_name,
    capture_target,
    coordsystem_of,
    dataset_root,
    find_sidecar,
    parse_name,
    subject_folder,
)
from fnirs_analyses.formats.bids.tsv import MISSING, read_tsv, write_tsv
from fnirs_analyses.formats.snirf import read_measurement_time, read_snirf
from fnirs_analyses.formats.snirf_writer import SnirfWriter

BIDS_VERSION = "1.10.0"
EVENT_COLUMNS = ("onset", "duration", "trial_type", "value")
CHANNEL_COLUMNS = ("name", "type", "source", "detector", "wavelength_nominal", "units")
OPTODE_COLUMNS = ("name", "type", "x", "y", "z")
PathLike = str | os.PathLike[str]


def create_dataset(root: PathLike, name: str) -> Path:
    """Start a dataset at ``root``; raise ``FileExistsError`` if it already is one."""
    root = Path(root)
    if (root / DESCRIPTION).exists():
        raise FileExistsError(f"{root} is already a BIDS dataset")
    derivatives = root / "derivatives" / "nirsight"
    derivatives.mkdir(parents=True, exist_ok=True)
    write_json(
        root / DESCRIPTION, {"Name": name, "BIDSVersion": BIDS_VERSION, "DatasetType": "raw"}
    )
    write_tsv(root / "participants.tsv", ("participant_id", "age"), [])
    write_json(
        root / "participants.json",
        {"age": {"Description": "Age of the participant", "Units": "year"}},
    )
    (root / ".bidsignore").write_text(
        "nirsight.json\nstimulus.json\n", encoding="utf-8", newline="\n"
    )
    write_json(
        derivatives / DESCRIPTION,
        {
            "Name": "NIRsight",
            "BIDSVersion": BIDS_VERSION,
            "DatasetType": "derivative",
            "GeneratedBy": [{"Name": "NIRsight"}],
        },
    )
    return root


def import_recording(
    source: PathLike,
    target: PathLike,
    *,
    age: int | None = None,
    names: Mapping[str, str] | None = None,
) -> None:
    """Add the ``.snirf`` or ``.nirs`` file ``source`` to a dataset as ``target``.

    A SNIRF is copied byte for byte; a ``.nirs`` file is converted. ``names`` gives
    ``trial_type`` per marker value. Any BIDS files around ``source`` are ignored.
    """
    source, target = Path(source), Path(target).absolute()
    _refuse_existing(target)
    recording = read_recording(source)
    complete_recording(target, recording, age=age, names=names)
    is_snirf = source.suffix.lower() == ".snirf"
    _add_scan(target, read_measurement_time(source) if is_snirf else None)
    part = target.with_name(target.name + ".part")
    part.unlink(missing_ok=True)
    if is_snirf:
        shutil.copyfile(source, part)
    else:
        _write_snirf(part, recording, parse_name(target.name)[0]["sub"])
    os.replace(part, target)


def finalize_capture(
    capture: PathLike,
    *,
    age: int | None = None,
    names: Mapping[str, str] | None = None,
) -> Path:
    """Move a capture from ``sourcedata/nirsight/`` into place with its BIDS files; return the
    recording. Until the move succeeds the capture stays, and this can be called again."""
    capture = Path(capture).absolute()
    target = capture_target(capture)
    _refuse_existing(target)
    complete_recording(target, read_snirf(capture), age=age, names=names)
    _add_scan(target, read_measurement_time(capture))
    os.replace(capture, target)
    return target


def complete_recording(
    target: PathLike,
    recording: Recording,
    *,
    age: int | None = None,
    names: Mapping[str, str] | None = None,
) -> None:
    """Write the BIDS files that ``target`` lacks, from ``recording`` and the given facts.

    Positions come from the recording; without them no optode files are written. ``age`` is used
    only for a new participant row.
    """
    target = Path(target).absolute()
    if not target.name.endswith("_" + RECORDING_SUFFIX):
        raise ValueError(f"{target.name} is not a BIDS recording name (…_{RECORDING_SUFFIX})")
    target.parent.mkdir(parents=True, exist_ok=True)
    if find_sidecar(target, "events.tsv") is None:
        _write_events(target, recording, names or {})
    if find_sidecar(target, "channels.tsv") is None:
        _write_channels(target, recording)
    if find_sidecar(target, "nirs.json") is None:
        _write_nirs_json(target, recording)
    if find_sidecar(target, "optodes.tsv") is None and recording.montage is not None:
        tsv, coordsystem = _optode_files(target)
        _write_montage(tsv, coordsystem, recording.montage, _FROM_SNIRF)
    _add_participant(target, age)


def _refuse_existing(target: Path) -> None:
    if target.exists():
        raise FileExistsError(f"{target} exists; choose another run")


def _sibling(target: Path, suffix: str) -> Path:
    """Return the file with the recording's entities and ``suffix``."""
    return target.with_name(target.name.removesuffix(RECORDING_SUFFIX) + suffix)


def _subject_entities(target: Path) -> dict[str, str]:
    entities, _ = parse_name(target.name)
    return {key: entities[key] for key in ("sub", "ses") if key in entities}


def _write_events(target: Path, recording: Recording, names: Mapping[str, str]) -> None:
    """One row per marker; ``duration`` until the next later marker (the block rule)."""
    first = float(recording.times[0])
    rows = [
        {
            "onset": repr(float(block.start) - first),
            "duration": repr(max(float(block.end) - float(block.start), 0.0)),
            "trial_type": names.get(block.value, block.value),
            "value": block.value,
        }
        for block in blocks(recording.markers, float(recording.times[-1]))
    ]
    write_tsv(_sibling(target, "events.tsv"), EVENT_COLUMNS, rows)
    levels: dict[str, list[str]] = {}
    for row in rows:
        values = levels.setdefault(row["trial_type"], [])
        if row["value"] not in values:
            values.append(row["value"])
    trial_type: dict[str, object] = {
        "Description": "The marker's name in the dataset's marker map when this file was "
        "written, or the raw value when it had none; NIRsight reads only value"
    }
    if levels:
        trial_type["Levels"] = {
            name: "marker value " + ", ".join(values) for name, values in levels.items()
        }
    write_json(
        _sibling(target, "events.json"),
        {
            "trial_type": trial_type,
            "value": {"Description": "The raw marker value, as the device or stream sent it"},
        },
    )


def _write_channels(target: Path, recording: Recording) -> None:
    rows = []
    for channel in recording.channels:
        source, detector = parse_pair(channel.pair) or (0, 0)
        rows.append(
            {
                "name": channel.name,
                "type": "NIRSCWAMPLITUDE",
                "source": f"S{source}",
                "detector": f"D{detector}",
                "wavelength_nominal": f"{channel.wavelength_nm:g}",
                "units": MISSING,
            }
        )
    write_tsv(_sibling(target, "channels.tsv"), CHANNEL_COLUMNS, rows)


def _write_nirs_json(target: Path, recording: Recording) -> None:
    optodes = [parse_pair(channel.pair) or (0, 0) for channel in recording.channels]
    write_json(
        _sibling(target, "nirs.json"),
        {
            "TaskName": parse_name(target.name)[0].get("task", MISSING),
            "SamplingFrequency": recording.sfreq,
            "NIRSChannelCount": len(recording.channels),
            "NIRSSourceOptodeCount": max(source for source, _ in optodes),
            "NIRSDetectorOptodeCount": max(detector for _, detector in optodes),
            "PowerLineFrequency": MISSING,
            "SoftwareFilters": MISSING,
            "RecordingDuration": recording.duration_seconds,
        },
    )


def write_positions(
    target: PathLike, *, optodes: PathLike | None = None, montage: Montage | None = None
) -> tuple[Path, Path]:
    """Replace the optode files that apply to the recording ``target`` (else write the subject's)
    and return them (``optodes.tsv``, ``coordsystem.json``).

    Give one of: ``optodes``, an ``optodes.tsv`` with its ``coordsystem.json`` next to it, both
    copied as they are; or ``montage``, written in mm, keeping the other fields of the
    ``coordsystem.json`` there is (landmarks converted to mm). Checking that the positions fit
    the recording is the caller's.
    """
    if (optodes is None) == (montage is None):
        raise ValueError("write_positions: give optodes or montage, not both or neither")
    target = Path(target).absolute()
    tsv, coordsystem = _optode_files(target)
    tsv.parent.mkdir(parents=True, exist_ok=True)
    if optodes is not None:
        given = Path(optodes)
        given_coordsystem = coordsystem_of(given)
        if not given_coordsystem.is_file():
            raise FileNotFoundError(
                f"{given.name} needs {given_coordsystem.name} next to it, with its units"
            )
        shutil.copyfile(given_coordsystem, coordsystem)
        shutil.copyfile(given, tsv)
    else:
        fields = dict(_FROM_EDITS)
        if coordsystem.is_file():
            fields = _in_mm(read_json(coordsystem)) | {"NIRSCoordinateUnits": "mm"}
        _write_montage(tsv, coordsystem, montage, fields)
    return tsv, coordsystem


_FROM_SNIRF = {
    "NIRSCoordinateSystem": "Other",
    "NIRSCoordinateUnits": "mm",
    "NIRSCoordinateSystemDescription": "Optode positions from the recording's SNIRF",
}
_FROM_EDITS = {**_FROM_SNIRF, "NIRSCoordinateSystemDescription": "Optode positions set in NIRsight"}


def _optode_files(target: Path) -> tuple[Path, Path]:
    """Return the optode files that apply to ``target``, else the subject's to write."""
    found = find_sidecar(target, "optodes.tsv")
    if found is not None:
        return found, coordsystem_of(found)
    entities = _subject_entities(target)
    return (
        target.parent / build_name(entities, "optodes.tsv"),
        target.parent / build_name(entities, "coordsystem.json"),
    )


def _in_mm(fields: Mapping[str, object]) -> dict[str, object]:
    """Return ``coordsystem.json`` fields with the landmarks in mm."""
    scale = millimetres_per(str(fields.get("NIRSCoordinateUnits", "mm")))
    landmarks = fields.get("AnatomicalLandmarkCoordinates")
    result = dict(fields)
    if scale != 1.0 and isinstance(landmarks, Mapping):
        result["AnatomicalLandmarkCoordinates"] = {
            name: [float(x) * scale for x in xyz] for name, xyz in landmarks.items()
        }
    return result


def _write_montage(
    tsv: Path, coordsystem: Path, montage: Montage, fields: Mapping[str, object]
) -> None:
    write_json(coordsystem, dict(fields))
    rows = [
        {"name": f"{letter}{k}", "type": kind, "x": repr(x), "y": repr(y), "z": repr(z)}
        for letter, kind, positions in (
            ("S", "source", montage.sources),
            ("D", "detector", montage.detectors),
        )
        for k, (x, y, z) in enumerate(positions, start=1)
    ]
    write_tsv(tsv, OPTODE_COLUMNS, rows)


def _add_participant(target: Path, age: int | None) -> None:
    """Add the subject's row when it has none; unknown columns get ``n/a``."""
    path = dataset_root(target) / "participants.tsv"
    subject = "sub-" + parse_name(target.name)[0]["sub"]
    columns, rows = read_tsv(path) if path.is_file() else (["participant_id", "age"], [])
    if any(row.get("participant_id") == subject for row in rows):
        return
    if age is not None and "age" not in columns:
        columns.append("age")
    rows.append({"participant_id": subject, "age": MISSING if age is None else age})
    write_tsv(path, columns, rows)


def _add_scan(target: Path, acquired: datetime | None) -> None:
    folder = subject_folder(target)
    path = folder / build_name(_subject_entities(target), "scans.tsv")
    filename = target.relative_to(folder).as_posix()
    columns, rows = read_tsv(path) if path.is_file() else (["filename", "acq_time"], [])
    if any(row.get("filename") == filename for row in rows):
        return
    when = acquired.strftime("%Y-%m-%dT%H:%M:%S") if acquired else MISSING
    rows.append({"filename": filename, "acq_time": when})
    write_tsv(path, columns, rows)


def _write_snirf(path: Path, recording: Recording, subject: str) -> None:
    writer = SnirfWriter(
        path,
        recording.channels,
        recording.sfreq,
        name=subject,
        montage=recording.montage,
        created=None,
    )
    try:
        writer.append(np.asarray(recording.times), np.asarray(recording.intensities))
        writer.add_markers(
            np.array([marker.time for marker in recording.markers], dtype=np.float64),
            [marker.value for marker in recording.markers],
        )
    finally:
        writer.close()
