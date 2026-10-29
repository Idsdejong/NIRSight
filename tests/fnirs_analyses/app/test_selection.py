"""The shared selection emits only when its value changes."""

from __future__ import annotations

import pytest
from pytestqt.qtbot import QtBot

from fnirs_analyses.app.selection import SharedPairs
from fnirs_analyses.app.views.pairs import PairSelection, select

pytestmark = pytest.mark.qt


def test_set_and_follow(qtbot: QtBot) -> None:
    shared = SharedPairs()
    seen = []
    shared.changed.connect(lambda: seen.append(shared.selection))
    shared.follow(())
    shared.follow(tuple(str(i) for i in range(10)))
    assert len(shared.selection.pairs) == 6
    shared.set(shared.selection)
    assert len(seen) == 1
    shared.set(PairSelection())
    shared.follow(("new",))
    assert shared.selection == PairSelection() and len(seen) == 2
    shared.set(select(shared.selection, ("old",)))
    shared.follow(("new",))
    assert shared.selection.pairs == ("new",)
