"""Subjects and the inclusion rule: which recordings an experiment reads, from the dataset itself.

The rule is fixed in advance and replicable from code, not from a list: a subject is included when
every run used has at most ``MAX_BAD_PAIRS`` pairs flagged bad by the program's frozen baseline
flags. It counts all the pairs the flags cover (``BaselineQuality.counts``), so it doesn't depend
on what a model reads.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from fnirs_analyses.analysis.quality import Flag
from fnirs_analyses.core.baseline import BaselineRule
from fnirs_analyses.formats.bids.paths import list_recordings, parse_name
from fnirs_analyses.session.dataset import prepare_recording
from fnirs_analyses.session.preparation import PreparedRun

MAX_BAD_PAIRS = 2


@dataclass(frozen=True, slots=True)
class SubjectInclusion:
    """What the rule found for a subject.

    - ``runs``: the runs used.
    - ``bad_pairs``: the pairs flagged bad in each run.
    - ``included``: True when no run has more than the rule's maximum.
    """

    subject: str
    runs: tuple[Path, ...]
    bad_pairs: tuple[int, ...]
    included: bool


def subject_runs(dataset: str | os.PathLike[str]) -> dict[str, tuple[Path, ...]]:
    """Return each subject's recordings in run order, by subject label, in listing order."""
    runs: dict[str, list[tuple[int, Path]]] = {}
    for path in list_recordings(dataset):
        entities, _ = parse_name(path.name)
        runs.setdefault(entities["sub"], []).append((int(entities.get("run", "1")), path))
    return {subject: tuple(path for _, path in sorted(found)) for subject, found in runs.items()}


def first_runs(dataset: str | os.PathLike[str], count: int) -> dict[str, tuple[Path, ...]]:
    """Return each subject's ``count`` lowest-numbered runs; a subject with fewer is left out."""
    return {
        subject: runs[:count]
        for subject, runs in subject_runs(dataset).items()
        if len(runs) >= count
    }


def bad_pair_count(prepared: PreparedRun) -> int:
    """Return the pairs flagged bad in the run's frozen baseline flags, whatever a model reads.

    Raise ``ValueError`` when the run has no flags: the rule can't be applied to it.
    """
    if prepared.flags is None:
        name = "The run" if prepared.ref is None else prepared.ref.describe()
        raise ValueError(f"{name} has no quality flags, so the inclusion rule can't be applied")
    return prepared.flags.counts()[Flag.BAD]


def apply_inclusion(
    runs: Mapping[str, Sequence[Path]],
    *,
    max_bad_pairs: int = MAX_BAD_PAIRS,
    baseline_rule: BaselineRule | None = None,
) -> list[SubjectInclusion]:
    """Return what the rule finds for each subject's ``runs``, in the order given.

    ``baseline_rule`` replaces the dataset's rule when given, as it does in training.
    """
    found = []
    for subject, paths in runs.items():
        counts = tuple(bad_pair_count(prepare_recording(path, baseline_rule)) for path in paths)
        found.append(SubjectInclusion(subject, tuple(paths), counts, max(counts) <= max_bad_pairs))
    return found


def included_subjects(inclusions: Sequence[SubjectInclusion]) -> list[SubjectInclusion]:
    """Return the subjects the rule includes, in the order given."""
    return [inclusion for inclusion in inclusions if inclusion.included]
