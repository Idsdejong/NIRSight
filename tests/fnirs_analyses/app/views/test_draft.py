"""Tests for app/views/session/draft.py: a draft round-trips a marker map, each edit, each problem
and the unmapped values."""

from __future__ import annotations

import pytest

from fnirs_analyses.app.views.session.draft import (
    AddRow,
    AddValues,
    Column,
    DraftRow,
    EditCell,
    MarkersDraft,
    Problem,
    RemoveRow,
    apply_edit,
    check,
    draft_of,
    unmapped,
)
from fnirs_analyses.core.events import MarkerEntry, MarkerMap, Role
from tests.fnirs_analyses import helpers

TEXT = MarkerMap(
    (
        MarkerEntry("rest", "rest", Role.REST),
        MarkerEntry("tap", "tapping", Role.TASK),
    )
)


@pytest.mark.parametrize("markers", [helpers.SYNTHETIC_MARKERS, TEXT, MarkerMap()])
def test_a_draft_stands_for_its_map(markers: MarkerMap) -> None:
    checked = check(draft_of(markers))

    assert checked.markers == markers
    assert checked.problems == ()


def test_a_draft_shows_each_entry_as_typed() -> None:
    assert draft_of(TEXT).rows == (
        DraftRow("rest", "rest", "rest"),
        DraftRow("tap", "tapping", "task"),
    )


def test_each_edit() -> None:
    draft = draft_of(helpers.SYNTHETIC_MARKERS)

    edited = apply_edit(draft, EditCell(1, Column.NAME, "pause"))
    assert edited.rows[1].name == "pause"
    assert edited.rows[0] == draft.rows[0]
    assert apply_edit(draft, AddRow()).rows[-1] == DraftRow("4", "marker 4", "ignore")
    assert [row.value for row in apply_edit(draft, RemoveRow(0)).rows] == ["2", "3"]
    added = apply_edit(draft, AddValues(("9", "go"))).rows[-2:]
    assert added == (DraftRow("9", "marker 9", "ignore"), DraftRow("go", "marker go", "ignore"))


def test_add_row_skips_values_that_are_not_whole_numbers() -> None:
    draft = MarkersDraft((DraftRow("x", "a", "rest"), DraftRow("7", "b", "rest")))

    assert apply_edit(draft, AddRow()).rows[-1].value == "8"
    assert apply_edit(MarkersDraft(), AddRow()).rows == (DraftRow("1", "marker 1", "ignore"),)


def test_values_and_names_are_trimmed() -> None:
    draft = MarkersDraft((DraftRow(" 3 ", " thumb ", "task"),))

    assert check(draft).markers == MarkerMap((MarkerEntry("3", "thumb", Role.TASK),))


def test_each_cell_problem() -> None:
    draft = MarkersDraft(
        (
            DraftRow("", "a", "rest"),
            DraftRow("2", " ", "rest"),
            DraftRow("2", "b", "group"),
        )
    )

    checked = check(draft)

    assert checked.markers is None
    assert checked.problems == (
        Problem(0, Column.VALUE, "Give the marker's value"),
        Problem(1, Column.VALUE, "Value 2 is used twice"),
        Problem(1, Column.NAME, "Give it a name"),
        Problem(2, Column.VALUE, "Value 2 is used twice"),
        Problem(2, Column.ROLE, "Use one of baseline, rest, task, ignore"),
    )


def test_two_values_may_share_a_name() -> None:
    draft = MarkersDraft((DraftRow("1", "rest", "rest"), DraftRow("8", "rest", "rest")))

    assert check(draft).markers is not None


def test_unmapped_lists_new_values_in_order_of_first_appearance() -> None:
    draft = draft_of(helpers.SYNTHETIC_MARKERS)

    assert unmapped(["1", "9", "rest", "9", "2"], draft) == ("9", "rest")
    assert unmapped([], draft) == ()
