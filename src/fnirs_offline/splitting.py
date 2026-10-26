"""Leakage-safe subject-level splitting and S25 holdout loading."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy as np

from .config import DATA_ROOT, S25_SUBJECT_ID, TARGET_SFREQ


def create_cv_splits(
    data: Sequence[object] | np.ndarray,
    labels: Sequence[int] | np.ndarray,
    subject_ids: Sequence[str] | np.ndarray,
    *,
    n_splits: int = 5,
) -> list[tuple[np.ndarray, np.ndarray]]:
    """Create GroupKFold indices while excluding the designated OOD subject."""

    from sklearn.model_selection import GroupKFold

    labels_array = np.asarray(labels)
    groups = np.asarray(subject_ids)
    if len(data) != len(labels_array) or len(labels_array) != len(groups):
        raise ValueError("data, labels, and subject_ids must have equal length")
    if np.any(np.char.upper(groups.astype(str)) == S25_SUBJECT_ID):
        raise ValueError("S25 is an out-of-distribution holdout and cannot enter cross-validation")
    unique_subjects = np.unique(groups)
    if n_splits < 2 or n_splits > len(unique_subjects):
        raise ValueError("n_splits must be between 2 and the number of subjects")

    splitter = GroupKFold(n_splits=n_splits)
    splits = list(splitter.split(np.zeros(len(labels_array)), labels_array, groups))
    for train_indices, test_indices in splits:
        overlap = set(groups[train_indices]) & set(groups[test_indices])
        if overlap:
            raise RuntimeError(f"Subject leakage detected: {sorted(overlap)}")
    return splits


def get_s25_test_data(
    data_root: str | Path = DATA_ROOT,
    *,
    target_sfreq: float = TARGET_SFREQ,
) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Load S25, remap its triggers, resample it, and return arrays."""

    from .loading import discover_runs, load_subject_epochs
    from .preprocessing import epochs_to_array

    registry = discover_runs(data_root)
    if S25_SUBJECT_ID not in registry:
        raise FileNotFoundError(f"{S25_SUBJECT_ID} is missing from {data_root}")
    epochs = load_subject_epochs(registry[S25_SUBJECT_ID], target_sfreq=target_sfreq)
    return epochs_to_array(epochs)
