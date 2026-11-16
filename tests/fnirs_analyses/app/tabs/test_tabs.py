"""Tests for app/tabs: the registry's order, and every tab builds."""

from __future__ import annotations

import pytest
from pytestqt.qtbot import QtBot

from fnirs_analyses.app.tabs import TABS
from fnirs_analyses.app.tabs.base import AppFolders, TabContext
from fnirs_analyses.session.factory import FileSpec

pytestmark = pytest.mark.qt


def context(folders: AppFolders) -> TabContext:
    return TabContext(
        submit=lambda command: None,
        open_source=lambda source: None,
        source=lambda: FileSpec("run.nirs"),
        folders=folders,
    )


def test_the_tabs_come_in_the_guides_order() -> None:
    assert list(TABS) == [
        "Session",
        "Signals",
        "Pipeline",
        "Quality",
        "Response",
        "Classify",
        "Experiment",
    ]


@pytest.mark.parametrize("name", list(TABS))
def test_every_tab_builds(qtbot: QtBot, folders: AppFolders, name: str) -> None:
    tab = TABS[name](context(folders))
    qtbot.addWidget(tab)

    assert not tab.grab().isNull()
