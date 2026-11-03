"""Shared fixtures and marker handling for runtime and tool tests.

Tests marked ``data`` need the published dataset under ``data/raw/`` and skip when it is missing, as
in CI. Qt tests run offscreen.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.processing.presets import Preset
from tests.fnirs_analyses import helpers
from tests.fnirs_analyses.helpers import DATASET_DIR, REPO_ROOT

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SNIRF_DIR = REPO_ROOT / "data" / "raw" / "FingerTappingDataset_Published2025"
# Turbo-Satori 2.2.2's exports of TS_SOURCE, one folder per filter setting (spec "TS facts").
TS_EXPORT_DIR = REPO_ROOT / "data" / "raw" / "comparison-data"
TS_SOURCE = (
    REPO_ROOT
    / "data"
    / "raw"
    / "Sport2FingerTapping"
    / "sub-Sub1"
    / "nirs"
    / "sub-Sub1_task-Motor_run-1_nirs.nirs"
)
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


@pytest.fixture
def test_kinds(monkeypatch: pytest.MonkeyPatch) -> None:
    """Register the test-only stage kinds (``helpers.TEST_KINDS``) for one test."""
    helpers.register_test_kinds(monkeypatch)


@pytest.fixture
def placeholder_preset(test_kinds: None) -> Preset:
    """Return a preset with an enabled placeholder method: REFERENCE plus a test-only stage."""
    return helpers.placeholder_preset()


@pytest.fixture
def ts_source() -> Path:
    """Return the ``.nirs`` file TS played back for its exports; skip the test when it's missing."""
    return _existing(TS_SOURCE)


@pytest.fixture
def ts_export() -> Callable[[str], Path]:
    """Return a function giving the folder of one TS export (``"none"``, ``"default"``, ...).

    The function skips the test when the folder is missing.
    """

    def folder(name: str) -> Path:
        path = TS_EXPORT_DIR / name
        if not path.is_dir():
            pytest.skip(f"needs the TS export {path}")
        return path

    return folder
