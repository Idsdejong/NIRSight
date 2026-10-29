"""Selection slots persist, including intentional empty selections."""

from __future__ import annotations

from fnirs_analyses.app.theme import CHANNEL_COLORS, CONTEXT_SERIES
from fnirs_analyses.app.views.pairs import (
    PairSelection,
    deselect,
    follow,
    matching,
    pair_color,
    select,
    toggle,
)


def test_slots_and_context() -> None:
    selection = select(PairSelection(), (str(i) for i in range(9)))
    assert pair_color(selection, "8") == CONTEXT_SERIES
    selection = select(deselect(selection, ("1",)), ("new",))
    assert selection.slot("new") == 1
    assert pair_color(selection, "2") == CHANNEL_COLORS[2]
    assert toggle(selection, "new") == deselect(selection, ("new",))
    assert pair_color(selection, "missing") is None


def test_follow_and_filter() -> None:
    available = tuple(f"S{i}_D{i}" for i in range(10))
    selection = follow(None, available)
    assert selection.pairs == available[:6]
    assert follow(selection, available[4:]).pairs == available[4:6]
    assert follow(selection, ("other",)).pairs == ("other",)
    assert follow(PairSelection(), available).pairs == ()
    assert matching(available, "s2_") == ("S2_D2",)
    assert matching(available, "") == available
