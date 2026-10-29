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

from tests.fnirs_analyses.helpers import DATASET_DIR, REPO_ROOT

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SNIRF_DIR = REPO_ROOT / "data" / "FingerTappingDataset_Published2025"
SEED = 20251027


def pytest_runtest_setup(item: pytest.Item) -> None:
    if item.get_closest_marker("lsl") is not None and "CI" in os.environ:
        pytest.skip("LSL multicast tests run locally, outside CI")
    if item.get_closest_marker("data") is not None and not DATASET_DIR.is_dir():
        pytest.skip(f"needs the dataset in {DATASET_DIR}")


@pytest.fixture
def s01_nirs() -> Callable[[int], Path]:
    """Return a function giving the path of S01's run ``run`` as a Homer ``.nirs`` file.

    The function skips the test when the file is missing.
    """

    def path(run: int) -> Path:
        return _existing(DATASET_DIR / "S01" / f"S01R{run}_TRIM.nirs")

    return path


@pytest.fixture
def s01_snirf() -> Callable[[int], Path]:
    """Return a function giving the path of the SNIRF copy of S01's run ``run``.

    The function skips the test when the file is missing.
    """

    def path(run: int) -> Path:
        return _existing(SNIRF_DIR / "S01" / f"S01R{run}_TRIM.snirf")

    return path


def _existing(file: Path) -> Path:
    if not file.is_file():
        pytest.skip(f"needs {file}")
    return file


@pytest.fixture
def rng() -> np.random.Generator:
    """Return a random generator with a fixed seed."""
    return np.random.default_rng(SEED)
