"""Convert the Sport2 finger-tapping dataset into a NIRsight BIDS dataset with the normal importer.

Each subject's SNIRF, whose stim groups 1–8 hold the triggers, goes through ``import_recording``
with the names of ``finger_tapping.MARKERS``, then ``write_positions`` puts that subject's
``optodes.tsv``/``coordsystem.json`` over the SNIRF's positions. Everything else the dataset
supplies is carried over: ``participants.tsv`` whole, ``participants.json`` and
``dataset_description.json`` merged, each subject's ``optodes.json``, sidecar keys the new files
lack, ``scans.tsv``'s ``acq_time``, ``sourcedata/`` and the in-folder ``.nirs`` exports (into
``sourcedata/``). The original
``events.tsv`` (one row of zeros) and ``channels.tsv`` are written again from the SNIRF.

The original numbers each subject's only run by the subject (``sub-Sub9`` has ``run-9``); the
conversion numbers runs per subject from ``run-01``.

A loss report lists every original file with its destination, and every JSON key or TSV column
an original has that its destination lacks. Run with
``uv run python -m tools.datasets.sport2_to_bids``.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from fnirs_analyses.core.json_files import read_json, write_json
from fnirs_analyses.formats.bids.paths import (
    DESCRIPTION,
    build_name,
    parse_name,
    recording_path,
)
from fnirs_analyses.formats.bids.tsv import read_tsv, write_tsv
from fnirs_analyses.formats.bids.write import (
    create_dataset,
    import_recording,
    write_positions,
)
from tools.datasets.finger_tapping import MARKERS

REPO_ROOT = Path(__file__).resolve().parents[2]

# EDIT THESE CONSTANTS
SOURCE = REPO_ROOT / "data" / "raw" / "Sport2FingerTapping"
TARGET = REPO_ROOT / "data" / "bids" / "sport2"


@dataclass
class Report:
    """Where each original file went (None: not carried over), with a note, and what was lost."""

    destinations: dict[Path, tuple[Path | None, str]] = field(default_factory=dict)
    missing: list[str] = field(default_factory=list)

    def carry(self, original: Path, destination: Path | None, note: str = "") -> None:
        self.destinations[original] = (destination, note)

    def lines(self, source: Path, target: Path) -> list[str]:
        """Return the report: every original file, then every lost key or column."""
        result = []
        for path in sorted(p for p in source.rglob("*") if p.is_file()):
            destination, note = self.destinations.get(path, (None, "not carried over"))
            where = destination.relative_to(target).as_posix() if destination else "-"
            result.append(f"{path.relative_to(source).as_posix()} -> {where}  {note}".rstrip())
        return result + (self.missing or ["No JSON key or TSV column was lost."])


def convert(source: Path, target: Path) -> Report:
    """Write the dataset at ``target`` from the Sport2 dataset at ``source``."""
    report = Report()
    description = read_json(source / DESCRIPTION)
    create_dataset(target, str(description.get("Name", target.name)))
    _merge_json(target / DESCRIPTION, description, replace=True)
    report.carry(source / DESCRIPTION, target / DESCRIPTION, "merged; the original's fields win")
    shutil.copyfile(source / "participants.tsv", target / "participants.tsv")
    report.carry(source / "participants.tsv", target / "participants.tsv")
    _carry_participant_descriptions(source / "participants.json", target / "participants.json")
    report.carry(
        source / "participants.json",
        target / "participants.json",
        "merged; null descriptions filled",
    )

    names = MARKERS.names()
    runs: Counter[str] = Counter()
    for recording in sorted(source.glob("sub-*/nirs/*_nirs.snirf")):
        entities, _ = parse_name(recording.name)
        subject = entities["sub"]
        runs[subject] += 1
        new = recording_path(target, subject, entities["task"], runs[subject])
        optodes = recording.parent / build_name({"sub": subject}, "optodes.tsv")
        import_recording(recording, new, names=names)
        if optodes.is_file():  # the original's positions, over the SNIRF's
            write_positions(new, optodes=optodes)
        report.carry(recording, new, "copied byte for byte")
        _carry_subject(source, recording, new, report)

    for path in sorted((source / "sourcedata").rglob("*")):
        if path.is_file():
            destination = target / path.relative_to(source)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, destination)
            report.carry(path, destination)

    for original, (destination, _) in report.destinations.items():
        if destination is not None and destination.suffix == original.suffix:
            report.missing += _lost(original, destination, source)
    return report


def _carry_subject(source: Path, recording: Path, new: Path, report: Report) -> None:
    """Carry the files next to ``recording`` and its ``scans.tsv`` row into ``new``'s dataset."""
    stem = recording.name.removesuffix("nirs.snirf")
    new_stem = new.name.removesuffix("nirs.snirf")
    for path in sorted(recording.parent.iterdir()):
        _, suffix = parse_name(path.name)
        if path == recording:
            continue
        if suffix == "nirs.nirs":
            destination = new.parents[2] / "sourcedata" / path.relative_to(source)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, destination)
            report.carry(path, destination, "in-folder .nirs export, kept as source data")
        elif suffix in ("optodes.tsv", "coordsystem.json"):
            report.carry(path, new.parent / path.name, "copied by the importer")
        elif suffix == "optodes.json":
            shutil.copyfile(path, new.parent / path.name)
            report.carry(path, new.parent / path.name)
        elif path.name.startswith(stem):
            destination = new.with_name(new_stem + suffix)
            note = "written from the SNIRF"
            if destination.suffix == ".json":
                _merge_json(destination, read_json(path), replace=False)
                note += "; the original's other keys added"
            report.carry(path, destination, note)
    subject = parse_name(recording.name)[0]["sub"]
    scans = recording.parents[1] / build_name({"sub": subject}, "scans.tsv")
    if scans.is_file():
        new_scans = new.parents[1] / scans.name
        _carry_acquisition_time(scans, recording, new_scans, new)
        report.carry(scans, new_scans, "acq_time carried over")


def _merge_json(path: Path, original: dict[str, object], *, replace: bool) -> None:
    """Add the original's keys to the JSON file at ``path``; with ``replace`` they win."""
    current = read_json(path)
    merged = {**current, **original} if replace else {**original, **current}
    write_json(path, merged)


def _carry_participant_descriptions(original: Path, path: Path) -> None:
    """Merge the original column descriptions; a null one becomes ours, or a plain description."""
    current = read_json(path)
    for column, description in read_json(original).items():
        if description is None:
            description = current.get(column, {"Description": f"{column}, as recorded"})
        current[column] = description
    write_json(path, current)


def _carry_acquisition_time(scans: Path, recording: Path, new_scans: Path, new: Path) -> None:
    """Copy the original row's ``acq_time`` into ``new``'s row, in BIDS form (``T`` separator)."""
    _, rows = read_tsv(scans)
    original = recording.relative_to(scans.parent).as_posix()
    times = [row["acq_time"] for row in rows if row["filename"] == original and "acq_time" in row]
    if not times:
        return
    columns, new_rows = read_tsv(new_scans)
    for row in new_rows:
        if row["filename"] == new.relative_to(new_scans.parent).as_posix():
            row["acq_time"] = times[0].replace(" ", "T")
    write_tsv(new_scans, columns, new_rows)


def _lost(original: Path, destination: Path, source: Path) -> list[str]:
    """Return a line per JSON key or TSV column of ``original`` that ``destination`` lacks."""
    if original.suffix == ".json":
        lost = set(read_json(original)) - set(read_json(destination))
        kind = "key"
    elif original.suffix == ".tsv":
        lost = set(read_tsv(original)[0]) - set(read_tsv(destination)[0])
        kind = "column"
    else:
        return []
    name = original.relative_to(source).as_posix()
    return [f"LOST {kind} {item!r} of {name}" for item in sorted(lost)]


def validate(dataset: Path) -> None:
    """Print the official validator's issue counts for ``dataset`` and its errors."""
    validator = shutil.which("bids-validator-deno")
    if validator is None:
        print("bids-validator-deno is not installed; run `uv sync` to validate.")
        return
    result = subprocess.run(
        [validator, str(dataset), "--format", "json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    issues = json.loads(result.stdout)["issues"]["issues"]
    print(f"Validator: {Counter(issue['severity'] for issue in issues)}")
    for issue in issues:
        if issue["severity"] == "error":
            print(f"  {issue['code']}: {issue.get('location', '')} {issue.get('subCode', '')}")


def main() -> None:
    report = convert(SOURCE, TARGET)
    print("\n".join(report.lines(SOURCE, TARGET)))
    validate(TARGET)


if __name__ == "__main__":
    main()
