"""BIDS file names and where things live in a dataset.

A name is entities and a suffix: ``sub-01_task-motor_run-01_nirs.snirf`` has the entities
``sub``, ``task`` and ``run`` and the suffix ``nirs.snirf`` (extension included). The dataset root
is the nearest folder holding ``dataset_description.json``.
"""

from __future__ import annotations

import os
from pathlib import Path

ENTITIES = ("sub", "ses", "task", "acq", "run")
DESCRIPTION = "dataset_description.json"
RECORDING_SUFFIX = "nirs.snirf"


def parse_name(name: str) -> tuple[dict[str, str], str]:
    """Return a file name's entities and suffix; raise ``ValueError`` for a non-BIDS name."""
    *pairs, suffix = name.split("_")
    entities = {}
    for pair in pairs:
        key, separator, value = pair.partition("-")
        if not separator or not key or not value:
            raise ValueError(f"{name} is not a BIDS file name: '{pair}' is not key-value")
        entities[key] = value
    return entities, suffix


def build_name(entities: dict[str, str], suffix: str) -> str:
    """Return the file name for ``entities`` (in BIDS order) and ``suffix``."""
    unknown = set(entities) - set(ENTITIES)
    if unknown:
        raise ValueError(f"Unknown BIDS entities {sorted(unknown)}; use {', '.join(ENTITIES)}")
    pairs = [f"{key}-{entities[key]}" for key in ENTITIES if key in entities]
    return "_".join([*pairs, suffix])


def dataset_root(path: str | os.PathLike[str]) -> Path:
    """Return the dataset holding ``path``, which need not exist yet."""
    path = Path(path).absolute()
    for folder in path.parents:
        if (folder / DESCRIPTION).is_file():
            return folder
    raise ValueError(f"{path} is not inside a BIDS dataset (no {DESCRIPTION} above it)")


def recording_path(dataset: str | os.PathLike[str], subject: str, task: str, run: int) -> Path:
    """Return the path of a new recording: ``sub-<subject>/nirs/…_run-<NN>_nirs.snirf``."""
    entities = {"sub": subject, "task": task, "run": f"{run:02d}"}
    return Path(dataset) / f"sub-{subject}" / "nirs" / build_name(entities, RECORDING_SUFFIX)


def subject_folder(recording: str | os.PathLike[str]) -> Path:
    """Return the folder of a recording's ``scans.tsv``: the subject's, or its session's."""
    recording = Path(recording)
    entities, _ = parse_name(recording.name)
    folder = dataset_root(recording) / f"sub-{entities['sub']}"
    return folder / f"ses-{entities['ses']}" if "ses" in entities else folder


def coordsystem_of(optodes: str | os.PathLike[str]) -> Path:
    """Return the ``coordsystem.json`` that goes with an ``optodes.tsv``: the same entities, in the
    same folder."""
    optodes = Path(optodes)
    return optodes.with_name(optodes.name.removesuffix("optodes.tsv") + "coordsystem.json")


def capture_path(recording: str | os.PathLike[str]) -> Path:
    """Return where an LSL capture for ``recording`` is written until it is finalized."""
    recording = Path(recording)
    return dataset_root(recording) / "sourcedata" / "nirsight" / recording.name


def capture_target(capture: str | os.PathLike[str]) -> Path:
    """Return the recording a capture becomes, from its file name (the inverse of
    ``capture_path``)."""
    capture = Path(capture)
    entities, _ = parse_name(capture.name)
    folder = capture.parents[2] / f"sub-{entities['sub']}"
    if "ses" in entities:
        folder = folder / f"ses-{entities['ses']}"
    return folder / "nirs" / capture.name


def list_recordings(dataset: str | os.PathLike[str]) -> list[Path]:
    """Return the dataset's recordings, sorted."""
    dataset = Path(dataset)
    pattern = f"*_{RECORDING_SUFFIX}"
    found = [*dataset.glob(f"sub-*/nirs/{pattern}"), *dataset.glob(f"sub-*/ses-*/nirs/{pattern}")]
    return sorted(found)


def taken_runs(dataset: str | os.PathLike[str], subject: str, task: str) -> frozenset[int]:
    """Return the run numbers a subject and task have; captures not yet finalized count."""
    dataset = Path(dataset)
    captures = (dataset / "sourcedata" / "nirsight").glob(f"*_{RECORDING_SUFFIX}")
    runs = set()
    for path in [*list_recordings(dataset), *captures]:
        entities, _ = parse_name(path.name)
        if entities.get("sub") == subject and entities.get("task") == task:
            run = entities.get("run", "")
            if run.isdigit():
                runs.add(int(run))
    return frozenset(runs)


def next_run(dataset: str | os.PathLike[str], subject: str, task: str) -> int:
    """Return the next free run number for a subject and task (after the highest taken)."""
    return max(taken_runs(dataset, subject, task), default=0) + 1


def find_sidecar(recording: str | os.PathLike[str], suffix: str) -> Path | None:
    """Return the file with ``suffix`` (``"events.tsv"``) that applies to ``recording``, or None.

    A file applies when its entities are a subset of the recording's. The search walks from the
    recording's folder up to the dataset root; the first folder with an applicable file wins, and
    two applicable files in one folder raise ``ValueError``. Nothing is merged.
    """
    recording = Path(recording).absolute()
    wanted = parse_name(recording.name)[0].items()
    root = dataset_root(recording)
    folder = recording.parent
    while True:
        found = []
        if folder.is_dir():
            for path in folder.glob(f"*{suffix}"):
                try:
                    entities, found_suffix = parse_name(path.name)
                except ValueError:
                    continue
                if found_suffix == suffix and entities.items() <= wanted:
                    found.append(path)
        if len(found) > 1:
            names = ", ".join(sorted(path.name for path in found))
            raise ValueError(f"Both {names} apply to {recording.name}; keep one")
        if found:
            return found[0]
        if folder == root:
            return None
        folder = folder.parent
