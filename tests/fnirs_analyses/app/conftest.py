"""Fixtures for the app tests: the themed QApplication, the app's folders and a dataset in them.

Qt is imported inside the fixtures, so the view-model tests next to them run without it.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from PySide6.QtWidgets import QApplication

    from fnirs_analyses.app.tabs.base import AppFolders


@pytest.fixture
def themed(qapp: QApplication) -> QApplication:
    """Return pytest-qt's QApplication with the app's theme applied."""
    from fnirs_analyses.app.main import apply_theme

    apply_theme(qapp)
    return qapp


@pytest.fixture
def folders(tmp_path: Path) -> AppFolders:
    """Return the app's folders under ``tmp_path``."""
    from fnirs_analyses.app.tabs.base import AppFolders

    return AppFolders(tmp_path / "data", tmp_path / "recordings")


@pytest.fixture
def dataset(folders: AppFolders) -> Path:
    """Return the dataset ``study`` (task ``motor``) under ``folders.bids``, with two runs of the
    synthetic recording for sub-01, aged 30."""
    from fnirs_analyses.formats.bids.paths import recording_path
    from fnirs_analyses.formats.bids.write import import_recording
    from fnirs_analyses.session.dataset import new_dataset
    from tests.fnirs_analyses import helpers

    dataset = new_dataset(folders.bids, "study", "motor")
    recording = helpers.as_recording(helpers.synthetic_recording())
    snirf = helpers.write_snirf(recording, folders.data / "run.snirf")
    for run in (1, 2):
        import_recording(snirf, recording_path(dataset, "01", "motor", run), age=30)
    return dataset
