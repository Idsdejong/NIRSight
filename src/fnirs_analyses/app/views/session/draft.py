"""The marker-map draft: the marker map as it is being edited in the Session tab, cell by cell.

Every cell is kept as typed, so half-typed input can be shown and checked. ``check()`` turns a
draft into a ``MarkerMap`` through core's constructors, so core stays the one rule for what a valid
map is; it also says which cells are wrong and why. The editor widget emits the edits;
``apply_edit()`` applies them. Pure: no Qt.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import StrEnum

from fnirs_analyses.core.events import MarkerEntry, MarkerMap, Role

ROLES: tuple[str, ...] = tuple(str(role) for role in Role)
ADDED_ROLE = str(Role.IGNORE)  # the role of a value added without a name yet


class Column(StrEnum):
    """A column of the editor; each is a field of ``DraftRow``."""

    VALUE = "value"
    NAME = "name"
    ROLE = "role"


@dataclass(frozen=True, slots=True)
class DraftRow:
    """A marker entry as typed: value, name and role."""

    value: str
    name: str
    role: str

    def cell(self, column: Column) -> str:
        """Return the text of ``column``."""
        return getattr(self, column.value)


@dataclass(frozen=True, slots=True)
class MarkersDraft:
    """The marker map being edited, a row per value."""

    rows: tuple[DraftRow, ...] = ()


@dataclass(frozen=True, slots=True)
class EditCell:
    """Set the text of one cell."""

    row: int
    column: Column
    text: str


@dataclass(frozen=True, slots=True)
class AddRow:
    """Add a row for the next free whole-number value."""


@dataclass(frozen=True, slots=True)
class RemoveRow:
    """Remove a row."""

    row: int


@dataclass(frozen=True, slots=True)
class AddValues:
    """Add a row for each of ``values``, e.g. the unmapped marker values seen so far."""

    values: tuple[str, ...]


Edit = EditCell | AddRow | RemoveRow | AddValues


@dataclass(frozen=True, slots=True)
class Problem:
    """Why a draft isn't a valid map: the row and column it marks (both None for the map as a
    whole) and what to do."""

    row: int | None
    column: Column | None
    text: str


@dataclass(frozen=True, slots=True)
class DraftCheck:
    """The map a draft stands for, or None with the problems that keep it from being one."""

    markers: MarkerMap | None
    problems: tuple[Problem, ...]


def draft_of(markers: MarkerMap) -> MarkersDraft:
    """Return a draft of ``markers``."""
    return MarkersDraft(
        tuple(DraftRow(entry.value, entry.name, str(entry.role)) for entry in markers.entries)
    )


def apply_edit(draft: MarkersDraft, edit: Edit) -> MarkersDraft:
    """Return ``draft`` with ``edit`` applied; ``AddRow`` takes the whole number after the highest
    whole-number value."""
    rows = draft.rows
    match edit:
        case EditCell(row=row, column=column, text=text):
            changed = replace(rows[row], **{column.value: text})
            return replace(draft, rows=(*rows[:row], changed, *rows[row + 1 :]))
        case AddRow():
            numbers = [int(row.value) for row in rows if row.value.strip().isdecimal()]
            return replace(draft, rows=(*rows, _added_row(str(max(numbers, default=0) + 1))))
        case RemoveRow(row=row):
            return replace(draft, rows=(*rows[:row], *rows[row + 1 :]))
        case AddValues(values=values):
            return replace(draft, rows=(*rows, *(_added_row(value) for value in values)))
        case _:
            raise ValueError(f"Unknown edit {edit!r}; add a case in apply_edit()")


def check(draft: MarkersDraft) -> DraftCheck:
    """Return the map ``draft`` stands for, or the problems: cells first (an empty value or one
    used twice, an empty name, an unknown role), then whatever core's constructors refuse."""
    problems = _cell_problems(draft)
    if problems:
        return DraftCheck(None, problems)
    try:
        markers = MarkerMap(
            tuple(
                MarkerEntry(row.value.strip(), row.name.strip(), Role(row.role))
                for row in draft.rows
            )
        )
    except ValueError as error:
        return DraftCheck(None, (Problem(None, None, str(error)),))
    return DraftCheck(markers, ())


def row_values(draft: MarkersDraft) -> set[str]:
    """Return the values of ``draft``'s rows, without surrounding space."""
    return {row.value.strip() for row in draft.rows}


def unmapped(markers: Sequence[str], draft: MarkersDraft) -> tuple[str, ...]:
    """Return the marker values in ``markers`` that no row of ``draft`` has, in order of first
    appearance."""
    known = row_values(draft)
    return tuple(value for value in dict.fromkeys(markers) if value not in known)


def _cell_problems(draft: MarkersDraft) -> tuple[Problem, ...]:
    problems: list[Problem] = []
    values = [row.value.strip() for row in draft.rows]
    for index, row in enumerate(draft.rows):
        value = values[index]
        if not value:
            problems.append(Problem(index, Column.VALUE, "Give the marker's value"))
        elif values.count(value) > 1:
            problems.append(Problem(index, Column.VALUE, f"Value {value} is used twice"))
        if not row.name.strip():
            problems.append(Problem(index, Column.NAME, "Give it a name"))
        if row.role not in ROLES:
            problems.append(Problem(index, Column.ROLE, f"Use one of {', '.join(ROLES)}"))
    return tuple(problems)


def _added_row(value: str) -> DraftRow:
    return DraftRow(value, f"marker {value}", ADDED_ROLE)
