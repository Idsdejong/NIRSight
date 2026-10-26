"""SNIRF discovery, loading, and task-annotation normalization."""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING

import mne
import numpy as np

from .config import (
    DATA_ROOT,
    FINGER_NAMES,
    S25_REST_TRIGGERS,
    S25_SFREQ,
    S25_SUBJECT_ID,
    S25_TRIGGER_MAP,
    STANDARD_REST_TRIGGERS,
    STANDARD_SFREQ,
    STANDARD_TRIGGER_MAP,
    TARGET_SFREQ,
    SubjectInfo,
)

if TYPE_CHECKING:
    from mne import Epochs

_SUBJECT_PATTERN = re.compile(r"^S\d{2}$", re.IGNORECASE)
_RUN_PATTERN = re.compile(r"S\d{2}[RS](\d+)", re.IGNORECASE)


def _run_number(path: Path) -> int:
    """Extract a run number, treating the S07S2 typo as run 2."""

    match = _RUN_PATTERN.search(path.stem)
    return int(match.group(1)) if match else 10_000


def discover_runs(data_root: str | Path = DATA_ROOT) -> dict[str, SubjectInfo]:
    """Discover filtered SNIRF runs and return a subject registry.

    Only ``*_CC_filtered.snirf`` files are selected. The published ``S07S2``
    filename is sorted and exposed as run 2 without renaming participant data.
    """

    root = Path(data_root)
    if not root.is_dir():
        raise FileNotFoundError(f"Dataset directory does not exist: {root}")

    registry: dict[str, SubjectInfo] = {}
    for subject_dir in sorted(root.iterdir()):
        subject_id = subject_dir.name.upper()
        if not subject_dir.is_dir() or not _SUBJECT_PATTERN.fullmatch(subject_id):
            continue
        run_files = tuple(
            sorted(
                subject_dir.glob("*_CC_filtered.snirf"),
                key=lambda path: (_run_number(path), path.name),
            )
        )
        if not run_files:
            continue

        if subject_id == S25_SUBJECT_ID:
            sfreq = S25_SFREQ
            trigger_map = S25_TRIGGER_MAP
            rest_triggers = S25_REST_TRIGGERS
            notes = "Different NIRSport 2 hardware and sampling rate; OOD holdout only."
        else:
            sfreq = STANDARD_SFREQ
            trigger_map = STANDARD_TRIGGER_MAP
            rest_triggers = STANDARD_REST_TRIGGERS
            notes = ""
            if subject_id == "S02":
                notes = (
                    "Runs 4-6 combine initial and final rest in condition 1; "
                    "task annotations are unaffected."
                )
            elif subject_id == "S07":
                notes = "Run 2 is published as S07S2 instead of S07R2."
            elif subject_id == "S18":
                notes = "Long initial rest and short final rest; task annotations are unaffected."
            elif subject_id == "S20":
                notes = (
                    "Condition 1 combines initial and final rest; task annotations are unaffected."
                )
        registry[subject_id] = SubjectInfo(
            subject_id=subject_id,
            run_files=run_files,
            sfreq=sfreq,
            trigger_map=trigger_map,
            rest_triggers=rest_triggers,
            notes=notes,
        )
    return registry


def load_run(path: str | Path, *, preload: bool = True, verbose: str | bool | None = "ERROR"):
    """Load one preprocessed concentration SNIRF recording with MNE."""

    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"SNIRF run does not exist: {path}")
    if not path.name.endswith("_CC_filtered.snirf"):
        raise ValueError("Offline analysis requires an *_CC_filtered.snirf file")
    return mne.io.read_raw_snirf(path, preload=preload, verbose=verbose)


def _trigger_number(description: str) -> int | None:
    try:
        return int(float(description.strip()))
    except TypeError, ValueError:
        return None


def extract_task_annotations(
    raw,
    trigger_map: Mapping[int, int],
) -> tuple[np.ndarray, dict[str, int]]:
    """Convert task annotations to MNE events with stable class codes 1--5.

    MNE event code zero has special meaning, so finger label ``0`` is stored as
    event code ``1``. :func:`fnirs_offline.preprocessing.epochs_to_array`
    converts the codes back to zero-based labels.
    """

    events: list[list[int]] = []
    for annotation in raw.annotations:
        trigger = _trigger_number(str(annotation["description"]))
        if trigger not in trigger_map:
            continue
        label = trigger_map[trigger]
        sample = int(raw.time_as_index([float(annotation["onset"])], use_rounding=True)[0])
        events.append([sample + raw.first_samp, 0, label + 1])

    event_array = np.asarray(events, dtype=int)
    if not events:
        event_array = np.empty((0, 3), dtype=int)
    event_id = {name: label + 1 for label, name in enumerate(FINGER_NAMES)}
    return event_array, event_id


def load_subject_epochs(
    subject: SubjectInfo | str,
    *,
    data_root: str | Path = DATA_ROOT,
    tmin: float = 0.0,
    tmax: float = 10.0,
    target_sfreq: float | None = TARGET_SFREQ,
    preload: bool = True,
) -> Epochs:
    """Load, epoch, and concatenate every run for one participant."""

    if isinstance(subject, str):
        subject_id = subject.upper()
        registry = discover_runs(data_root)
        if subject_id not in registry:
            raise KeyError(f"Unknown subject: {subject_id}")
        subject = registry[subject_id]
    if not subject.run_files:
        raise ValueError(f"No runs found for {subject.subject_id}")

    # Local import prevents a module-level loading/preprocessing dependency cycle.
    from .preprocessing import create_epochs, resample_to_target

    run_epochs = []
    for run_index, run_file in enumerate(subject.run_files, start=1):
        raw = load_run(run_file, preload=preload)
        if target_sfreq is not None:
            raw = resample_to_target(raw, target_sfreq=target_sfreq, copy=False)
        epochs = create_epochs(raw, subject.trigger_map, tmin=tmin, tmax=tmax)
        with mne.use_log_level("ERROR"):
            epochs.metadata = _epoch_metadata(subject.subject_id, run_index, len(epochs))
        run_epochs.append(epochs)
    return mne.concatenate_epochs(run_epochs, add_offset=True, verbose="ERROR")


def _epoch_metadata(subject_id: str, run_index: int, count: int):
    try:
        import pandas as pd
    except ImportError:
        return None
    return pd.DataFrame({"subject_id": [subject_id] * count, "run": [run_index] * count})
