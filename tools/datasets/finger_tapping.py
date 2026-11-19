"""The finger tapping dataset of 2025: run discovery, the runs' exceptions, demographics,
the marker map (``MARKERS``), the classes rest vs tapping (``REST_VS_TAPPING``) and the label
schemes from coarse to fine (``LABEL_SCHEMES``, L1–L4 and L3b); Sport2 uses the same marker names.

Files live in ``<root>/Sxx/SxxRy_TRIM.nirs`` (or ``.snirf``); some names use ``S`` for ``R``
(``S07S2_TRIM.nirs``). S25 uses other trigger labels (0–5, ``S25_MARKERS``) and is never used for
development or replay. The exceptions come from the dataset's ``Experimental notes.txt``, corrected
where the files disagree with it.
"""

from __future__ import annotations

import math
import os
import re
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook

from fnirs_analyses.classify.model import Classes
from fnirs_analyses.core.events import MarkerEntry, MarkerMap, Role

EXCLUDED_SUBJECTS = frozenset({25})  # labels 0–5: never used

MARKERS = MarkerMap(
    (
        MarkerEntry("1", "initial rest", Role.BASELINE),
        MarkerEntry("2", "rest", Role.REST),
        MarkerEntry("3", "thumb", Role.TASK),
        MarkerEntry("4", "index", Role.TASK),
        MarkerEntry("5", "middle", Role.TASK),
        MarkerEntry("6", "ring", Role.TASK),
        MarkerEntry("7", "little", Role.TASK),
        MarkerEntry("8", "final rest", Role.IGNORE),
    )
)

# S25 marks every rest, the first and last too, with 0. It has its own dataset
# (finger_tapping_to_bids).
S25_MARKERS = MarkerMap(
    (
        MarkerEntry("0", "rest", Role.REST),
        MarkerEntry("1", "thumb", Role.TASK),
        MarkerEntry("2", "index", Role.TASK),
        MarkerEntry("3", "middle", Role.TASK),
        MarkerEntry("4", "ring", Role.TASK),
        MarkerEntry("5", "little", Role.TASK),
    )
)

# Rest blocks against any finger; Sport2 was converted with the same marker names.
REST_VS_TAPPING = Classes(
    (("rest", ("rest",)), ("tapping", ("thumb", "index", "middle", "ring", "little")))
)


@dataclass(frozen=True, slots=True)
class LabelScheme:
    """A grouping of the marker names into classes.

    "rest" is the between-trial rest (the marker name ``rest``), never the initial or final rest,
    which have names of their own.
    """

    name: str
    classes: Classes

    @property
    def chance(self) -> float:
        """Return the chance level: 1 / the classes, since the metric is balanced accuracy,
        whatever the class sizes."""
        return 1.0 / len(self.classes)


_REST = ("rest", ("rest",))
_THUMB = ("thumb", ("thumb",))
_OTHER_FINGER = ("other", ("index", "middle", "ring", "little"))
_INDEX_MIDDLE = ("index_middle", ("index", "middle"))
_RING_LITTLE = ("ring_little", ("ring", "little"))

L1 = LabelScheme("L1", REST_VS_TAPPING)
L2 = LabelScheme("L2", Classes((_REST, _THUMB, _OTHER_FINGER)))
L2B = LabelScheme("L2b", Classes((_THUMB, _OTHER_FINGER)))
L3B = LabelScheme("L3b", Classes((_THUMB, _INDEX_MIDDLE, _RING_LITTLE)))  # L3 without rest
L3 = LabelScheme("L3", Classes((_REST, _THUMB, _INDEX_MIDDLE, _RING_LITTLE)))
L4 = LabelScheme("L4", Classes((_INDEX_MIDDLE, _RING_LITTLE)))
LABEL_SCHEMES = {scheme.name: scheme for scheme in (L1, L2, L2B, L3B, L3, L4)}

TAPS_PER_GROUP = 5  # T I M R L: a run's fixed finger order repeats, so its trial groups do too

LONG_INITIAL_REST = "initial rest 120 s, final rest 5 s"
REST_AT_BOTH_ENDS = (
    "condition 1 is both initial and final rest (30 s each), no condition 8, "
    "condition 2 occurs 15 times"
)

_FOLDER = re.compile(r"S(\d+)", re.IGNORECASE)
_FILE = re.compile(r"S(\d+)[RS](\d+)_TRIM(\.nirs|\.snirf)", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class Run:
    """A run of the dataset: subject and run numbers, its file and the exceptions that apply."""

    subject: int
    run: int
    path: Path
    notes: tuple[str, ...] = ()

    @property
    def name(self) -> str:
        """Return the run's name, e.g. ``"S01R1"``."""
        return f"S{self.subject:02d}R{self.run}"


def discover_runs(
    root: str | os.PathLike[str],
    *,
    extension: str = ".nirs",
    excluded: Collection[int] = EXCLUDED_SUBJECTS,
) -> tuple[Run, ...]:
    """Return every run under ``root``, sorted by subject and run.

    Reads ``Sxx/`` folders and the files in them named ``SxxRy_TRIM`` or ``SxxSy_TRIM`` with
    ``extension`` (any case); other files and folders are ignored, and ``excluded`` subjects
    skipped. A file whose subject differs from its folder's, or a run found twice, raises
    ``ValueError``.
    """
    root = Path(root)
    if not root.is_dir():
        raise ValueError(f"{root} is not a folder; point it at the dataset's Sxx folders")
    runs: dict[tuple[int, int], Run] = {}
    for folder in sorted(root.iterdir()):
        match = _FOLDER.fullmatch(folder.name)
        if match is None or not folder.is_dir():
            continue
        folder_subject = int(match[1])
        if folder_subject in excluded:
            continue
        for path in sorted(folder.iterdir()):
            file = _FILE.fullmatch(path.name)
            if file is None or file[3].lower() != extension or not path.is_file():
                continue
            subject, number = int(file[1]), int(file[2])
            if subject != folder_subject:
                raise ValueError(
                    f"{path}: a file of subject {subject} in the folder of subject "
                    f"{folder_subject}; move or rename it"
                )
            if (subject, number) in runs:
                raise ValueError(
                    f"{path}: run {number} of subject {subject} is also "
                    f"{runs[subject, number].path.name}; keep one of them"
                )
            runs[subject, number] = Run(subject, number, path, _notes(subject, number))
    return tuple(runs[key] for key in sorted(runs))


def find_run(root: str | os.PathLike[str], subject: int, run: int) -> Run:
    """Return one run under ``root``; raise ``ValueError`` when it is missing or excluded."""
    if subject in EXCLUDED_SUBJECTS:
        raise ValueError(f"Subject {subject} is excluded (other trigger labels); pick another")
    for found in discover_runs(root):
        if (found.subject, found.run) == (subject, run):
            return found
    raise ValueError(f"No run {run} of subject {subject} under {root}; check the numbers")


def read_ages(root: str | os.PathLike[str], subjects: Collection[int]) -> dict[int, int]:
    """Return whole-year ages for ``subjects`` from ``SubjectDemographics.xlsx`` under root.

    Read the first sheet's Subject and Age columns without modifying the workbook. Subject IDs
    are case-insensitive S-numbers. Missing, duplicate or invalid requested ages raise ValueError;
    there is no default age. Excluded subjects cannot be requested.
    """
    wanted = set(subjects)
    if any(type(subject) is not int or subject < 1 for subject in wanted):
        raise ValueError("Subject numbers must be positive integers")
    if wanted & EXCLUDED_SUBJECTS:
        raise ValueError("Subject 25 is excluded (other trigger labels); pick another")
    path = Path(root) / "SubjectDemographics.xlsx"
    if not path.is_file():
        raise ValueError(f"Missing {path}; supply the dataset's demographics workbook")
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = workbook.worksheets[0].iter_rows(values_only=True)
        header = tuple(next(rows, ()))
        if header.count("Subject") != 1 or header.count("Age") != 1:
            raise ValueError(f"{path}: expected one Subject and one Age column in the first row")
        subject_column, age_column = header.index("Subject"), header.index("Age")
        ages: dict[int, int] = {}
        for row_number, row in enumerate(rows, start=2):
            # The published sheet has a totals footer in other columns, with no subject or age.
            if row[subject_column] is None and row[age_column] is None:
                continue
            match = _FOLDER.fullmatch(str(row[subject_column]).strip())
            if match is None:
                raise ValueError(
                    f"{path}: row {row_number} has an invalid Subject; use S01, S02, …"
                )
            subject = int(match[1])
            if subject not in wanted:
                continue
            if subject in ages:
                raise ValueError(f"{path}: duplicate age for S{subject:02d}; keep one row")
            age = row[age_column]
            if (
                isinstance(age, bool)
                or not isinstance(age, (int, float))
                or not math.isfinite(age)
                or age <= 0
                or int(age) != age
            ):
                raise ValueError(
                    f"{path}: S{subject:02d} Age must be a positive whole number; got {age!r}"
                )
            ages[subject] = int(age)
        missing = sorted(wanted - ages.keys())
        if missing:
            names = ", ".join(f"S{subject:02d}" for subject in missing)
            raise ValueError(f"{path}: missing ages for {names}; complete the workbook")
        return ages
    finally:
        workbook.close()


def _notes(subject: int, run: int) -> tuple[str, ...]:
    """Return the exceptions in ``Experimental notes.txt`` that apply to a run."""
    # The notes file puts the long initial rest in S18, but the files show it in S19: a 120.064 s
    # baseline and a final rest under 5 s in both runs; S18's baseline is 20 s.
    if subject == 19:
        return (LONG_INITIAL_REST,)
    if subject == 20 or (subject == 2 and run >= 4):
        return (REST_AT_BOTH_ENDS,)
    return ()
