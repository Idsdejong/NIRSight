"""Fixtures for the app tests: the themed QApplication and the folders the dialogs start in.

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
    """Return dialog folders under ``tmp_path``."""
    from fnirs_analyses.app.tabs.base import AppFolders

    return AppFolders(
        tmp_path / "protocols",
        tmp_path / "bundles",
        tmp_path / "data",
        presets=tmp_path / "presets",
    )
