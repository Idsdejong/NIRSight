"""A batch's inputs and record: the runs read and prepared once, and settings.json's content."""

from __future__ import annotations

import logging
import platform
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from fnirs_analyses.batch.settings import FORMAT, VERSION, BatchRun, BatchSettings
from fnirs_analyses.classify.evaluation import Fold
from fnirs_analyses.classify.runs import PreparedRun, prepare_run
from fnirs_analyses.classify.training import check_alike
from fnirs_analyses.core.json_files import header
from fnirs_analyses.core.provenance import file_sha256, git_dirty, package_versions
from fnirs_analyses.formats import read_recording

logger = logging.getLogger(__name__)

PACKAGES = ("numpy", "scipy", "scikit-learn", "xgboost", "joblib", "h5py")


@dataclass(frozen=True, slots=True, eq=False)
class BatchInput:
    """An input run with its hash, prepared, or the reason it was left out."""

    run: BatchRun
    sha256: str
    prepared: PreparedRun | None
    excluded: str = ""


def read_inputs(settings: BatchSettings, runs: Sequence[BatchRun]) -> dict[str, BatchInput]:
    """Return every run by name, prepared or with the reason it was left out."""
    inputs: dict[str, BatchInput] = {}
    first = None
    for run in runs:
        if run.name in inputs:
            raise ValueError(f"Run {run.name} is listed twice; list each run once")
        sha256 = file_sha256(run.path)
        try:
            # The run's name, not the file's, so every table and message names it the same way.
            recording = replace(read_recording(run.path), name=run.name)
            if first is not None:
                check_alike(first, recording)
            prepared = prepare_run(
                recording,
                settings.protocol,
                settings.baseline_rule,
                settings.thresholds,
                participant_age_years=run.participant_age_years,
                processing_sample_rate_hz=settings.processing_sample_rate_hz,
            )
        except ValueError as error:
            logger.warning("%s left out: %s", run.name, error)
            inputs[run.name] = BatchInput(run, sha256, None, str(error))
            continue
        first = recording if first is None else first
        inputs[run.name] = BatchInput(run, sha256, prepared)
    return inputs


def batch_record(
    settings: BatchSettings,
    inputs: dict[str, BatchInput],
    folds: Sequence[Fold],
    repo_root: str | Path | None,
    commit: str | None,
    started: datetime,
) -> dict[str, object]:
    """Return settings.json's content: the settings, inputs, folds and provenance."""
    in_folds = {fold.group for fold in folds}
    usable: dict[str, int] = {}
    for item in inputs.values():
        usable.setdefault(item.run.group, 0)
        usable[item.run.group] += item.prepared is not None
    return {
        **header(FORMAT, VERSION),
        **settings.to_dict(),
        "inputs": [
            {
                "group": item.run.group,
                "name": item.run.name,
                "file": item.run.path.name,
                "sha256": item.sha256,
                "notes": list(item.run.notes),
                "participant_age_years": item.run.participant_age_years,
                "excluded": item.excluded or None,
            }
            for item in inputs.values()
        ],
        "folds": [
            {"group": f.group, "name": f.name, "train": list(f.train), "test": f.test}
            for f in folds
        ],
        "groups_without_a_fold": [
            {"group": group, "reason": f"{count} usable run(s); {settings.evaluation} needs more"}
            for group, count in usable.items()
            if group not in in_folds
        ],
        "python": platform.python_version(),
        "packages": package_versions(PACKAGES),
        "git_commit": commit,
        "git_dirty": None if repo_root is None else git_dirty(repo_root),
        "started": started.isoformat(timespec="seconds"),
        "finished": None,
    }


def new_folder(root: Path, started: datetime, name: str) -> Path:
    """Create and return ``<root>/<YYYY-MM-DD_HH-MM-SS>_<name>``, suffixed ``_2``, … when taken."""
    stem = f"{started.strftime('%Y-%m-%d_%H-%M-%S')}_{name}"
    root.mkdir(parents=True, exist_ok=True)
    for number in range(1, 1000):
        folder = root / (stem if number == 1 else f"{stem}_{number}")
        try:
            folder.mkdir()
        except FileExistsError:
            continue
        return folder
    raise RuntimeError(f"{root}: 999 batch folders named {stem}; choose another name")
