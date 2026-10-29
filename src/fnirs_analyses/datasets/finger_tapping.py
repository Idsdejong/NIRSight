"""The finger tapping dataset of 2025: run discovery, the runs' exceptions and the label schemes.

Files live in ``<root>/Sxx/SxxRy_TRIM.nirs``; some names use ``S`` for ``R`` (``S07S2_TRIM.nirs``).
S25 uses other trigger labels (0–5) and is never used. The exceptions come from the dataset's
``Experimental notes.txt``, corrected where the files disagree with it. A label scheme names
classes of protocol labels (``protocols/finger_tapping_2025.json``); ``Task.from_scheme`` turns one
into a task.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

EXCLUDED_SUBJECTS = frozenset({25})  # labels 0–5: never used
SINGLE_RUN_SUBJECTS = frozenset({15, 23})  # dropped from per-subject schemes
LABEL_SCHEMES: dict[str, dict[str, tuple[str, ...]]] = {
    "rest vs tapping": {"rest": ("rest",), "tapping": ("tapping",)},
    "which finger": {name: (name,) for name in ("thumb", "index", "middle", "ring", "little")},
}

LONG_INITIAL_REST = "initial rest 120 s, final rest 5 s"
REST_AT_BOTH_ENDS = (
    "condition 1 is both initial and final rest (30 s each), no condition 8, "
    "condition 2 occurs 15 times"
)

_FOLDER = re.compile(r"S(\d+)", re.IGNORECASE)
_FILE = re.compile(r"S(\d+)[RS](\d+)_TRIM\.nirs", re.IGNORECASE)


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


def discover_runs(root: str | os.PathLike[str]) -> tuple[Run, ...]:
    """Return every run under ``root``, sorted by subject and run.

    Reads ``Sxx/`` folders and the files in them named ``SxxRy_TRIM.nirs`` or ``SxxSy_TRIM.nirs``
    (any case); other files and folders are ignored, and excluded subjects skipped. A file whose
    subject differs from its folder's, or a run found twice, raises ``ValueError``.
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
        if folder_subject in EXCLUDED_SUBJECTS:
            continue
        for path in sorted(folder.iterdir()):
            file = _FILE.fullmatch(path.name)
            if file is None or not path.is_file():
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


def _notes(subject: int, run: int) -> tuple[str, ...]:
    """Return the exceptions in ``Experimental notes.txt`` that apply to a run."""
    # The notes file puts the long initial rest in S18, but the files show it in S19: a 120.064 s
    # baseline and a final rest under 5 s in both runs; S18's baseline is 20 s.
    if subject == 19:
        return (LONG_INITIAL_REST,)
    if subject == 20 or (subject == 2 and run >= 4):
        return (REST_AT_BOTH_ENDS,)
    return ()
