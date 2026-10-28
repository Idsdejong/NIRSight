"""Tests for app/tabs: the registry's order, and placeholders that say what comes and when."""

from __future__ import annotations

import pytest
from pytestqt.qtbot import QtBot

from fnirs_analyses.app.tabs import TABS
from fnirs_analyses.app.tabs.base import AppFolders, PlaceholderTab, TabContext
from fnirs_analyses.session.factory import FileSpec

pytestmark = pytest.mark.qt

PLACEHOLDERS = {"Signals": "M7.1", "Pipeline": "M10.3", "Quality": "M7.2", "Response": "M12"}


def context(folders: AppFolders) -> TabContext:
    return TabContext(
        submit=lambda command: None,
        open_source=lambda source: None,
        source=lambda: FileSpec("run.nirs"),
        folders=folders,
    )


def test_the_tabs_come_in_the_guides_order() -> None:
    assert list(TABS) == ["Session", "Signals", "Pipeline", "Quality", "Response", "Classify"]


@pytest.mark.parametrize(("name", "milestone"), PLACEHOLDERS.items())
def test_a_placeholder_names_its_milestone(
    qtbot: QtBot,
    folders: AppFolders,
    name: str,
    milestone: str,
) -> None:
    tab = TABS[name](context(folders))
    qtbot.addWidget(tab)

    assert isinstance(tab, PlaceholderTab)
    assert tab.text.endswith(f"Comes in {milestone}.")


@pytest.mark.parametrize("name", list(TABS))
def test_every_tab_builds(qtbot: QtBot, folders: AppFolders, name: str) -> None:
    tab = TABS[name](context(folders))
    qtbot.addWidget(tab)

    assert not tab.grab().isNull()
