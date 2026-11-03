"""The import form, and the new recording it shares with the stream capture: the dataset, subject,
run, age and optode file, what the dataset already holds for them, and why the recording can't be
made yet. Pure: the facts come from ``session.dataset.subject_facts``.

The run is the next free one until the user picks another; choosing another dataset or subject
goes back to the next free one.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from fnirs_analyses.session.dataset import SubjectFacts

LABEL = re.compile(r"^[A-Za-z0-9]+$")
NO_POSITIONS = "None: Hb is unavailable; an optodes.tsv (with its coordsystem.json) gives them"


@dataclass(frozen=True, slots=True)
class TargetInputs:
    """The new recording as the user has set it; ``run`` None is the next free run, ``age`` None
    is not set, ``optodes`` ``""`` is none."""

    dataset: Path | None = None
    subject: str = ""
    run: int | None = None
    age: int | None = None
    optodes: str = ""


@dataclass(frozen=True, slots=True)
class TargetView:
    """The new recording's fields: the run shown, its name (``""`` until known), the age field and
    its note, where positions come from, whether an optode file is asked for, and the problem that
    keeps it from being made (``""``: none)."""

    run: int
    name: str
    age_enabled: bool
    age_note: str
    positions: str
    asks_optodes: bool
    problem: str

    @property
    def ready(self) -> bool:
        """Return whether the recording can be made."""
        return not self.problem


@dataclass(frozen=True, slots=True)
class ImportFormView:
    """The import dialog: the file, the datasets (``-1``: none chosen) and the new recording."""

    file: str
    datasets: tuple[str, ...]
    dataset: int
    target: TargetView


def target_view(
    inputs: TargetInputs,
    facts: SubjectFacts | None,
    *,
    file_positions: bool = False,
    error: str | None = None,
) -> TargetView:
    """Return the fields for ``inputs``. ``facts`` are the dataset's for the subject (None until a
    dataset and a valid subject are chosen, or when ``error`` says why they couldn't be read);
    ``file_positions`` says whether the file being imported has positions."""
    subject = inputs.subject
    run = inputs.run or (1 if facts is None else facts.next_run)
    name = "" if facts is None else f"sub-{subject}_task-{facts.task}_run-{run:02d}"
    if facts is not None and facts.participant:
        age = "unknown" if facts.age is None else f"{facts.age} years"
        age_enabled, age_note = False, f"From participants.tsv: {age}"
    else:
        age_enabled, age_note = True, "Optional; written to participants.tsv"
    asks_optodes = False
    if facts is not None and facts.positions:
        positions = f"From sub-{subject}'s optodes.tsv"
    elif file_positions:
        positions = "From the file; written as the subject's optodes.tsv"
    else:
        asks_optodes = True
        positions = f"From {Path(inputs.optodes).name}" if inputs.optodes else NO_POSITIONS
    return TargetView(
        run, name, age_enabled, age_note, positions, asks_optodes, _problem(inputs, facts, error)
    )


def import_form_view(
    file: str, datasets: tuple[Path, ...], dataset: Path | None, target: TargetView
) -> ImportFormView:
    """Return the import dialog for ``file`` into ``dataset``, one of ``datasets``."""
    return ImportFormView(
        file,
        tuple(path.name for path in datasets),
        datasets.index(dataset) if dataset in datasets else -1,
        target,
    )


def subject_valid(subject: str) -> bool:
    """Return whether ``subject`` is a BIDS label (letters and digits)."""
    return bool(LABEL.match(subject))


def _problem(inputs: TargetInputs, facts: SubjectFacts | None, error: str | None) -> str:
    if inputs.dataset is None:
        return "Choose a dataset"
    if not inputs.subject:
        return "Enter a subject label"
    if not subject_valid(inputs.subject):
        return "A subject label has only letters and digits (BIDS)"
    if error:
        return error
    if facts is None:
        return "Reading the dataset…"
    if inputs.run in facts.runs:
        return (
            f"Run {inputs.run:02d} of sub-{inputs.subject} exists; run {facts.next_run:02d} is free"
        )
    return ""
