"""Convert the published finger-tapping dataset (SNIRF) into NIRsight BIDS datasets.

Two datasets come out, because a dataset has one marker map and S25's values mean something else
(its 1 is the thumb, the others' 1 is the initial rest):

- ``finger-tapping-2025``: S01–S24, 67 runs, with the marker map ``MARKERS``;
- ``finger-tapping-2025-s25``: S25, 2 runs, with ``S25_MARKERS``. The recordings keep their raw
  marker values, and S25 stays out of the main dataset's list of recordings.

In each, a ``SxxRy_TRIM.snirf`` goes through ``import_recording``, byte for byte, as a recording;
its ``_CC_filtered`` twin goes to ``derivatives/satori/``; the demographics workbook's columns go
to ``participants.tsv``; and ``nirsight.json`` holds the marker map and baseline rule. Files with
no BIDS place (the notes, the workbook, S02's event averages) are kept in ``sourcedata/``.

``trial_type`` follows the marker map, except for rests only their position tells apart: in S02R4–R6
and S20 the last condition 1 is the final rest, and in S25 the first and last 0 are the initial and
final rest. ``value`` always stays the raw marker.

A report lists every original file with its destination. A dataset already there is refused: delete
it to convert again. Run with ``uv run python -m tools.datasets.finger_tapping_to_bids``.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from openpyxl import load_workbook

from fnirs_analyses.core.baseline import BaselineMarkers, BaselineRule, FirstSeconds
from fnirs_analyses.core.events import MarkerMap
from fnirs_analyses.core.json_files import read_json, write_json
from fnirs_analyses.formats.bids.paths import DESCRIPTION, recording_path
from fnirs_analyses.formats.bids.tsv import read_tsv, write_tsv
from fnirs_analyses.formats.bids.write import BIDS_VERSION, create_dataset, import_recording
from fnirs_analyses.session.dataset import DatasetConfig, save_config
from fnirs_analyses.session.settings import SessionSettings
from tools.datasets.finger_tapping import (
    EXCLUDED_SUBJECTS,
    MARKERS,
    REST_AT_BOTH_ENDS,
    S25_MARKERS,
    Run,
    discover_runs,
)
from tools.datasets.sport2_to_bids import Report, validate

REPO_ROOT = Path(__file__).resolve().parents[2]

# EDIT THESE CONSTANTS
SOURCE = REPO_ROOT / "data" / "raw" / "FingerTappingDataset_Published2025"
TARGET = REPO_ROOT / "data" / "bids" / "finger-tapping-2025"
TARGET_S25 = REPO_ROOT / "data" / "bids" / "finger-tapping-2025-s25"

TASK = "tapping"
WORKBOOK = "SubjectDemographics.xlsx"
NOTES = "Experimental notes.txt"
FILTERED = "derivatives/satori"

# From the paper's title page and its data availability and ethics statements. It states no
# licence for the data, so the description has no License field.
DESCRIPTION_FIELDS = {
    "Authors": ["Haroon Khan", "Hammad Nazeer", "Peyman Mirtaheri"],
    "HowToAcknowledge": (
        "Cite Khan, Nazeer & Mirtaheri (2026), Open access individual finger movement dataset "
        "with fNIRS, Frontiers in Human Neuroscience 20."
    ),
    "ReferencesAndLinks": [
        "https://doi.org/10.3389/fnhum.2026.1747655",
        "https://figshare.com/s/6298861b1dc6be936d73?file=59576999",
    ],
    "EthicsApprovals": [
        "Sikt (formerly NSD), reference 647457",
        "Regional Committees for Medical and Health Research Ethics (REK), Norway, ref. 322236",
    ],
}
TASK_DESCRIPTION = (
    "Tapping one finger of the right hand at a time (thumb, index, middle, ring, little), "
    "10 s blocks between rests; three blocks per finger in a run."
)
# Device and Source tags of the S01–S24 files; S25's maker from its tags, its model from the paper.
EQUIPMENT = {
    "Manufacturer": "NIRx",
    "ManufacturersModelName": "NIRScoutX 64x32",
    "SourceType": "LED",
}
EQUIPMENT_S25 = {
    "Manufacturer": "NIRx Medizintechnik GmbH",
    "ManufacturersModelName": "NIRSport 2",
}
# Workbook column -> participants.tsv column, with its description.
PARTICIPANT_COLUMNS = {
    "Age": ("age", "Age of the participant"),
    "Gender": ("gender", "Gender, as recorded (M, F)"),
    "Hand dominance": ("handedness", "Hand dominance, as recorded"),
    "Education": ("education", "Highest education, as recorded"),
    "Runs": ("runs", "The number of runs in the published dataset"),
}

README = """\
# {name}

BIDS conversion of the published finger-tapping fNIRS dataset ("Open access individual finger
movement dataset with fNIRS", Khan, Nazeer & Mirtaheri 2026), made with
`tools.datasets.finger_tapping_to_bids`. {scope}

## Files

- `sub-*/nirs/*_nirs.snirf`: the published `SxxRy_TRIM.snirf` files, byte for byte. Each holds raw
  intensities and Satori's dOD, HbO and HbR columns; `channels.tsv` lists the raw intensities.
- `derivatives/satori/`: the published `_TRIM_CC_filtered.snirf` files: filtered HbO and HbR.
- `sourcedata/`: the original notes and demographics workbook{sourcedata}.

## Metadata

`acq_time` is the file's measurement time where it has one and `n/a` otherwise: S01–S24 hold a
time zone name there. The other tags of the S01–S24 files don't describe the participant either
(`SubjectID` 1 and `Age` 30 throughout, an export date), so `participants.tsv` comes from the
workbook. The data have no stated licence: check with the authors before sharing them on.

## Events

`value` is the raw marker in the SNIRF; `duration` runs until the next marker.

{events}
"""

SCOPE_MAIN = (
    "It holds S01–S24, recorded with a NIRScout at 3.90625 Hz. S25, recorded with a NIRSport 2 at "
    "10.1725 Hz under other marker values, is the dataset `finger-tapping-2025-s25`."
)
SCOPE_S25 = (
    "It holds S25 alone, recorded with a NIRSport 2 at 10.1725 Hz. S01–S24, recorded with a "
    "NIRScout at 3.90625 Hz under other marker values, are the dataset `finger-tapping-2025`."
)
EVENTS_MAIN = """\
| Value | Event | Duration |
|---|---|---|
| 1 | initial rest | 20 s |
| 2 | rest | 10 s, 16 times |
| 3, 4, 5, 6, 7 | thumb, index, middle, ring, little | 10 s, 3 times each |
| 8 | final rest | 20 s |

Exceptions, from `sourcedata/Experimental notes.txt` and corrected where the files disagree:

- sub-19: initial rest 120 s, final rest about 5 s, value 2 occurs 15 times. The notes say S18, but
  S18's initial rest is 20 s.
- sub-02 run 4–6 and sub-20: value 1 is both the initial and the final rest (30 s each), value 2
  occurs 15 times, and there is no value 8. Those final rests have the `trial_type` `final rest`."""
EVENTS_S25 = """\
| Value | Event | Duration |
|---|---|---|
| 0 | rest | 15 s between blocks; the first and last are `initial rest` and `final rest` |
| 1, 2, 3, 4, 5 | thumb, index, middle, ring, little | 10 s, 3 times each |

The initial rest lasts 30 s in the files; the notes say 20 s."""


def read_demographics(root: Path) -> dict[int, dict[str, str]]:
    """Return the workbook's rows by subject number, with the ``participants.tsv`` columns.

    Rows without a subject (the totals footer) are skipped; a missing column or a repeated subject
    raises ``ValueError``."""
    workbook = load_workbook(root / WORKBOOK, read_only=True, data_only=True)
    try:
        rows = workbook.worksheets[0].iter_rows(values_only=True)
        header = list(next(rows))
        missing = {"Subject", *PARTICIPANT_COLUMNS} - set(header)
        if missing:
            raise ValueError(f"{WORKBOOK} has no column {', '.join(sorted(missing))}")
        people: dict[int, dict[str, str]] = {}
        for row in rows:
            values = dict(zip(header, row, strict=True))
            if values["Subject"] is None:
                continue
            subject = int(str(values["Subject"]).strip().lstrip("sS"))
            if subject in people:
                raise ValueError(f"{WORKBOOK} has S{subject:02d} twice; keep one row")
            people[subject] = {
                column: str(values[original])
                for original, (column, _) in PARTICIPANT_COLUMNS.items()
            }
        return people
    finally:
        workbook.close()


def convert(source: Path, target: Path, target_s25: Path) -> Report:
    """Write both datasets from the published dataset at ``source``; a target there is refused."""
    for path in (target, target_s25):
        if path.exists():
            raise FileExistsError(f"{path} exists; delete it to convert again")
    people = read_demographics(source)
    runs = discover_runs(source, extension=".snirf", excluded=())
    _check_runs(runs, people)
    main = [run for run in runs if run.subject not in EXCLUDED_SUBJECTS]
    s25 = [run for run in runs if run.subject in EXCLUDED_SUBJECTS]

    report = Report()
    _start_dataset(target, main, people, MARKERS, BaselineMarkers(), (SCOPE_MAIN, EVENTS_MAIN), "")
    _start_dataset(
        target_s25, s25, people, S25_MARKERS, FirstSeconds(), (SCOPE_S25, EVENTS_S25), " S25"
    )
    for run in main:
        new = _add_run(run, target, MARKERS, EQUIPMENT, report)
        if REST_AT_BOTH_ENDS in run.notes:
            _name_rests(new, value="1", last="final rest")
    for run in s25:
        new = _add_run(run, target_s25, S25_MARKERS, EQUIPMENT_S25, report)
        _name_rests(new, value="0", first="initial rest", last="final rest")
    _carry_other_files(source, target, target_s25, report)
    return report


def _check_runs(runs: tuple[Run, ...], people: dict[int, dict[str, str]]) -> None:
    """Raise ``ValueError`` unless the folders hold the subjects and run counts of the workbook."""
    found: dict[int, int] = {}
    for run in runs:
        found[run.subject] = found.get(run.subject, 0) + 1
    listed = {subject: int(person["runs"]) for subject, person in people.items()}
    if found != listed:
        different = sorted(
            subject
            for subject in found.keys() | listed.keys()
            if found.get(subject) != listed.get(subject)
        )
        names = ", ".join(f"S{subject:02d}" for subject in different)
        raise ValueError(f"The folders and {WORKBOOK} differ on the runs of {names}")


def _start_dataset(
    target: Path,
    runs: list[Run],
    people: dict[int, dict[str, str]],
    markers: MarkerMap,
    baseline: BaselineRule,
    readme: tuple[str, str],
    suffix: str,
) -> None:
    """Create a dataset with its description, participants, settings and README."""
    name = f"Open access individual finger movement dataset with fNIRS{suffix}"
    create_dataset(target, name)
    save_config(target, DatasetConfig(TASK, SessionSettings(markers, baseline)))
    write_json(target / DESCRIPTION, read_json(target / DESCRIPTION) | DESCRIPTION_FIELDS)
    _write_participants(target, sorted({run.subject for run in runs}), people)
    scope, events = readme
    (target / "README.md").write_text(
        README.format(
            name=name,
            scope=scope,
            events=events,
            sourcedata="" if suffix else ", and S02's event averages",
        ),
        encoding="utf-8",
        newline="\n",
    )
    _start_filtered(target / FILTERED)


def _write_participants(
    target: Path, subjects: list[int], people: dict[int, dict[str, str]]
) -> None:
    columns = [column for column, _ in PARTICIPANT_COLUMNS.values()]
    rows = [{"participant_id": f"sub-{subject:02d}", **people[subject]} for subject in subjects]
    write_tsv(target / "participants.tsv", ["participant_id", *columns], rows)
    described = {
        column: {"Description": description} for column, description in PARTICIPANT_COLUMNS.values()
    }
    described["age"]["Units"] = "year"
    write_json(target / "participants.json", described)


def _start_filtered(folder: Path) -> None:
    """Describe the derivative of the filtered files, with the pipeline their tags name."""
    folder.mkdir(parents=True)
    write_json(
        folder / DESCRIPTION,
        {
            "Name": "The published _TRIM_CC_filtered files",
            "BIDSVersion": BIDS_VERSION,
            "DatasetType": "derivative",
            "GeneratedBy": [
                {
                    "Name": "Satori",
                    "Version": "2.2 (SatoriVersion tag 224)",
                    "Description": (
                        "Spike removal, conversion to haemoglobin, Butterworth filter 0.01-0.5 Hz, "
                        "normalization and baseline zeroing. Tags: PreProcessing RAW "
                        "_SRi10l5t3p5I0p5MON_CV10p; PreProcessing CC "
                        "_TLPBW0p5s_THPBW0p01s_ZNORM_BLZA10."
                    ),
                }
            ],
            "SourceDatasets": [{"URL": DESCRIPTION_FIELDS["ReferencesAndLinks"][1]}],
        },
    )


def _add_run(
    run: Run, target: Path, markers: MarkerMap, equipment: dict[str, str], report: Report
) -> Path:
    """Import a run and copy its filtered twin; return the new recording."""
    new = recording_path(target, f"{run.subject:02d}", TASK, run.run)
    import_recording(run.path, new, names=markers.names())
    report.carry(run.path, new, "copied byte for byte")
    sidecar = new.with_name(new.name.removesuffix("nirs.snirf") + "nirs.json")
    write_json(sidecar, read_json(sidecar) | equipment | {"TaskDescription": TASK_DESCRIPTION})

    filtered = run.path.with_name(f"{run.path.stem}_CC_filtered.snirf")
    copy = (
        target
        / FILTERED
        / new.relative_to(target).parent
        / new.name.replace("_nirs.snirf", "_desc-ccfiltered_nirs.snirf")
    )
    copy.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(filtered, copy)
    report.carry(filtered, copy, "copied byte for byte")
    return new


def _name_rests(recording: Path, value: str, *, first: str = "", last: str = "") -> None:
    """Give the run's first and last rows, which must have ``value``, the given ``trial_type``."""
    stem = recording.name.removesuffix("nirs.snirf")
    events = recording.with_name(stem + "events.tsv")
    columns, rows = read_tsv(events)
    for row, name in ((rows[0], first), (rows[-1], last)):
        if not name:
            continue
        if row["value"] != value:
            raise ValueError(f"{events.name}: expected value {value}, got {row['value']}")
        row["trial_type"] = name
    write_tsv(events, columns, rows)

    sidecar = recording.with_name(stem + "events.json")
    described = read_json(sidecar)
    levels: dict[str, str] = {}
    for row in rows:
        levels[row["trial_type"]] = f"marker value {row['value']}"
    described["trial_type"] = {
        "Description": (
            "The marker's name in the dataset's marker map, except that rests with the same "
            "value are named by their position in the run; NIRsight reads only value"
        ),
        "Levels": levels,
    }
    write_json(sidecar, described)


def _carry_other_files(source: Path, target: Path, target_s25: Path, report: Report) -> None:
    """Keep what has no BIDS place in ``sourcedata/``; S25's dataset gets the notes and workbook."""
    for path in sorted(source.rglob("*")):
        if path.is_file() and path.suffix.lower() != ".snirf":
            copy = target / "sourcedata" / path.relative_to(source)
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, copy)
            report.carry(path, copy, "kept as source data")
    (target_s25 / "sourcedata").mkdir()
    for name in (NOTES, WORKBOOK):
        shutil.copyfile(source / name, target_s25 / "sourcedata" / name)


def main() -> int:
    """Convert, print the report and validate; return 1 when a dataset is already there."""
    try:
        report = convert(SOURCE, TARGET, TARGET_S25)
    except FileExistsError as error:
        print(f"error: {error}")
        return 1
    print("\n".join(report.lines(SOURCE, TARGET.parent)))
    for dataset in (TARGET, TARGET_S25):
        print(dataset.name)
        validate(dataset)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
