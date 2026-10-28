"""Tests for app/views/session/draft.py: a draft round-trips a protocol, each edit, each problem,
new drafts and unsaved changes."""

from __future__ import annotations

import dataclasses

import pytest

from fnirs_analyses.app.views.session.draft import (
    NEW_NAME,
    AddRow,
    AddValues,
    Column,
    DraftRow,
    EditCell,
    Problem,
    ProtocolDraft,
    RemoveRow,
    Rename,
    apply_edit,
    check,
    draft_of,
    group_values,
    new_draft,
    unsaved,
)
from fnirs_analyses.core.protocol import Group, Protocol, Role, TriggerEntry
from tests.fnirs_analyses import helpers

GROUPED = Protocol(
    "grouped",
    (
        TriggerEntry(1, "baseline", Role.BASELINE, 20.0),
        TriggerEntry(2, "rest", Role.REST),
        TriggerEntry(3, "left", Role.TASK, 10.5),
        TriggerEntry(4, "right", Role.TASK, 10.5),
    ),
    (Group("active", (3, 4)), Group("sides", (4,))),
)


@pytest.mark.parametrize("protocol", [helpers.SYNTHETIC_PROTOCOL, GROUPED], ids=["plain", "groups"])
def test_a_draft_stands_for_its_protocol(protocol: Protocol) -> None:
    draft = draft_of(protocol, "protocols/p.json")

    checked = check(draft)

    assert checked.protocol == protocol
    assert checked.problems == ()
    assert (draft.path, draft.saved) == ("protocols/p.json", protocol)
    assert not unsaved(draft, checked)


def test_a_draft_shows_durations_and_groups_as_typed() -> None:
    rows = draft_of(GROUPED).rows

    assert rows[0] == DraftRow("1", "baseline", "baseline", "20", "")
    assert rows[1] == DraftRow("2", "rest", "rest", "", "")
    assert rows[3] == DraftRow("4", "right", "task", "10.5", "active, sides")


def test_each_edit() -> None:
    draft = draft_of(GROUPED)

    assert apply_edit(draft, Rename("other")).name == "other"
    edited = apply_edit(draft, EditCell(1, Column.NAME, "pause"))
    assert edited.rows[1].name == "pause"
    assert edited.rows[0] == draft.rows[0]
    assert apply_edit(draft, AddRow()).rows[-1] == DraftRow("5", "trigger 5", "ignore")
    assert [row.value for row in apply_edit(draft, RemoveRow(0)).rows] == ["2", "3", "4"]
    added = apply_edit(draft, AddValues((9, 10))).rows[-2:]
    assert [row.value for row in added] == ["9", "10"]


def test_add_row_skips_values_that_are_not_numbers() -> None:
    draft = ProtocolDraft("p", (DraftRow("x", "a", "rest"), DraftRow("7", "b", "rest")))

    assert apply_edit(draft, AddRow()).rows[-1].value == "8"
    assert apply_edit(ProtocolDraft("p", ()), AddRow()).rows == (
        DraftRow("1", "trigger 1", "ignore"),
    )


def test_groups_parse_in_order_of_first_appearance() -> None:
    draft = ProtocolDraft(
        "p",
        (
            DraftRow("1", "a", "task", groups="late, early"),
            DraftRow("2", "b", "task", groups=" early ,, "),
        ),
    )

    assert group_values(draft) == {"late": [1], "early": [1, 2]}
    assert check(draft).protocol.groups == (Group("late", (1,)), Group("early", (1, 2)))


def edited(column: Column, text: str, row: int = 1) -> ProtocolDraft:
    return apply_edit(draft_of(GROUPED), EditCell(row, column, text))


@pytest.mark.parametrize(
    ("column", "text", "problem"),
    [
        (Column.VALUE, "2.5", "Use a whole number"),
        (Column.VALUE, "", "Use a whole number"),
        (Column.NAME, " ", "Give it a name"),
        (Column.ROLE, "pause", "Use one of baseline, rest, task, ignore"),
        (Column.DURATION, "0", "Use a positive number of seconds, or none"),
        (Column.DURATION, "ten", "Use a positive number of seconds, or none"),
        (Column.GROUPS, "left", "A group can't have a trigger's name: left"),
    ],
)
def test_a_bad_cell_is_marked(column: Column, text: str, problem: str) -> None:
    checked = check(edited(column, text))

    assert checked.protocol is None
    assert checked.problems == (Problem(1, column, problem),)


def test_a_value_used_twice_marks_both_rows() -> None:
    checked = check(edited(Column.VALUE, "3"))

    assert checked.problems == (
        Problem(1, Column.VALUE, "Value 3 is used twice"),
        Problem(2, Column.VALUE, "Value 3 is used twice"),
    )


def test_a_name_used_twice_marks_both_rows() -> None:
    checked = check(edited(Column.NAME, "left"))

    assert [problem.row for problem in checked.problems] == [1, 2]
    assert checked.problems[0].text == "The name 'left' is used twice"


def test_an_empty_protocol_name_is_a_protocol_problem() -> None:
    checked = check(apply_edit(draft_of(GROUPED), Rename("")))

    assert checked.problems == (Problem(None, None, "Give the protocol a name"),)


def test_a_blank_duration_means_none() -> None:
    checked = check(edited(Column.DURATION, " ", row=0))

    assert checked.protocol.entries[0].duration_seconds is None


def test_a_new_draft_has_a_row_per_value_seen() -> None:
    draft = new_draft([3, 1, 3])

    assert draft.name == NEW_NAME
    assert [row.value for row in draft.rows] == ["1", "3"]
    assert draft.rows[0] == DraftRow("1", "trigger 1", "ignore")
    assert (draft.path, draft.saved) == ("", None)
    assert check(draft).protocol is not None
    assert [row.value for row in new_draft([]).rows] == ["1"]


def test_unsaved_changes() -> None:
    draft = draft_of(GROUPED)
    renamed = apply_edit(draft, Rename("other"))
    invalid = apply_edit(draft, Rename(""))
    back = apply_edit(renamed, Rename("grouped"))
    never_saved = dataclasses.replace(draft, saved=None)

    assert unsaved(renamed, check(renamed))
    assert unsaved(invalid, check(invalid))
    assert not unsaved(back, check(back))
    assert unsaved(never_saved, check(never_saved))
