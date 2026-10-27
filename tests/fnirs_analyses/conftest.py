"""Fixtures and marker handling for the fnirs_analyses tests.

Tests marked ``data`` need the published dataset under ``data/`` and skip when it is missing, as
in CI. Qt tests run offscreen.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from tests.fnirs_analyses.helpers import REPO_ROOT

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

DATASET_DIR = REPO_ROOT / "data" / "NIRS-FingerTappingDataset_Published2025"
SEED = 20251027


def pytest_runtest_setup(item: pytest.Item) -> None:
    if item.get_closest_marker("data") is not None and not DATASET_DIR.is_dir():
        pytest.skip(f"needs the dataset in {DATASET_DIR}")


@pytest.fixture
def s01_nirs() -> Callable[[int], Path]:
    """Return a function giving the path of S01's run ``run`` as a Homer ``.nirs`` file.

    The function skips the test when the file is missing.
    """

    def path(run: int) -> Path:
        file = DATASET_DIR / "S01" / f"S01R{run}_TRIM.nirs"
        if not file.is_file():
            pytest.skip(f"needs {file}")
        return file

    return path


@pytest.fixture
def rng() -> np.random.Generator:
    """Return a random generator with a fixed seed."""
    return np.random.default_rng(SEED)
