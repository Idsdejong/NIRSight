"""The protocol draft: a protocol as it is being edited in the Session tab, cell by cell.

Every cell is kept as typed, so half-typed input can be shown and checked. ``check()`` turns a
draft into a ``Protocol`` through core's constructors, so core stays the one rule for what a valid
protocol is; it also says which cells are wrong and why. The editor widget emits the edits;
``apply_edit()`` applies them. Pure: no Qt.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import StrEnum

from fnirs_analyses.core.protocol import Group, Protocol, Role, TriggerEntry

NEW_NAME = "New protocol"
ROLES: tuple[str, ...] = tuple(str(role) for role in Role)
ADDED_ROLE = str(Role.IGNORE)  # the role of a value added without a name yet


class Column(StrEnum):
    """A column of the editor; each is a field of ``DraftRow``."""

    VALUE = "value"
    NAME = "name"
    ROLE = "role"
    DURATION = "duration"
    GROUPS = "groups"


@dataclass(frozen=True, slots=True)
class DraftRow:
    """A trigger entry as typed: value, name, role, duration in s (``""`` for none) and its groups
    (``"a, b"``, ``""`` for none)."""

    value: str
    name: str
    role: str
    duration: str = ""
    groups: str = ""

    def cell(self, column: Column) -> str:
        """Return the text of ``column``."""
        return getattr(self, column.value)


@dataclass(frozen=True, slots=True)
class ProtocolDraft:
    """A protocol being edited: its name and rows, its file (``""`` for none) and the protocol as
    last opened or saved (None: never saved)."""

    name: str
    rows: tuple[DraftRow, ...]
    path: str = ""
    saved: Protocol | None = None


@dataclass(frozen=True, slots=True)
class Rename:
    """Rename the protocol."""

    name: str


@dataclass(frozen=True, slots=True)
class EditCell:
    """Set the text of one cell."""

    row: int
    column: Column
    text: str


@dataclass(frozen=True, slots=True)
class AddRow:
    """Add a row for the next free value."""


@dataclass(frozen=True, slots=True)
class RemoveRow:
    """Remove a row."""

    row: int


@dataclass(frozen=True, slots=True)
class AddValues:
    """Add a row for each of ``values``, e.g. the unlabelled trigger values seen so far."""

    values: tuple[int, ...]


Edit = Rename | EditCell | AddRow | RemoveRow | AddValues


@dataclass(frozen=True, slots=True)
class Problem:
    """Why a draft isn't a valid protocol: the row and column it marks (both None for the protocol
    as a whole) and what to do."""

    row: int | None
    column: Column | None
    text: str


@dataclass(frozen=True, slots=True)
class DraftCheck:
    """The protocol a draft stands for, or None with the problems that keep it from being one."""

    protocol: Protocol | None
    problems: tuple[Problem, ...]


def draft_of(protocol: Protocol, path: str = "") -> ProtocolDraft:
    """Return a draft of ``protocol``, saved as it is, in the file at ``path`` (``""``: none)."""
    rows = tuple(
        DraftRow(
            value=str(entry.value),
            name=entry.name,
            role=str(entry.role),
            duration="" if entry.duration_seconds is None else f"{entry.duration_seconds:g}",
            groups=", ".join(
                group.name for group in protocol.groups if entry.value in group.values
            ),
        )
        for entry in protocol.entries
    )
    return ProtocolDraft(protocol.name, rows, path, protocol)


def new_draft(values: Sequence[int]) -> ProtocolDraft:
    """Return a new, unsaved draft with a row per value (ignored until named), or for value 1."""
    return ProtocolDraft(
        NEW_NAME, tuple(_added_row(value) for value in sorted(set(values)) or (1,))
    )


def apply_edit(draft: ProtocolDraft, edit: Edit) -> ProtocolDraft:
    """Return ``draft`` with ``edit`` applied; ``AddRow`` takes the value after the highest."""
    rows = draft.rows
    match edit:
        case Rename(name=name):
            return replace(draft, name=name)
        case EditCell(row=row, column=column, text=text):
            changed = replace(rows[row], **{column.value: text})
            return replace(draft, rows=(*rows[:row], changed, *rows[row + 1 :]))
        case AddRow():
            values = [value for value in (_whole(row.value) for row in rows) if value is not None]
            return replace(draft, rows=(*rows, _added_row(max(values, default=0) + 1)))
        case RemoveRow(row=row):
            return replace(draft, rows=(*rows[:row], *rows[row + 1 :]))
        case AddValues(values=values):
            return replace(draft, rows=(*rows, *(_added_row(value) for value in values)))
        case _:
            raise ValueError(f"Unknown edit {edit!r}; add a case in apply_edit()")


def check(draft: ProtocolDraft) -> DraftCheck:
    """Return the protocol ``draft`` stands for, or the problems: cells first (a value that isn't
    a whole number or is used twice, an empty or repeated name, a group named like a trigger, a
    duration that isn't positive, an unknown role), then whatever core's constructors refuse."""
    problems = _cell_problems(draft)
    if problems:
        return DraftCheck(None, problems)
    try:
        protocol = _protocol(draft)
    except ValueError as error:
        return DraftCheck(None, (Problem(None, None, str(error)),))
    return DraftCheck(protocol, ())


def unsaved(draft: ProtocolDraft, checked: DraftCheck) -> bool:
    """Return whether ``draft`` differs from its saved version (an invalid draft always does)."""
    return checked.protocol is None or checked.protocol != draft.saved


def row_values(draft: ProtocolDraft) -> set[int]:
    """Return the whole-number values of ``draft``'s rows."""
    return {value for value in (_whole(row.value) for row in draft.rows) if value is not None}


def group_values(draft: ProtocolDraft) -> dict[str, list[int]]:
    """Return each group name, in order of first appearance, with its whole-number values in row
    order."""
    groups: dict[str, list[int]] = {}
    for row in draft.rows:
        value = _whole(row.value)
        for name in group_names(row.groups):
            groups.setdefault(name, [])
            if value is not None:
                groups[name].append(value)
    return groups


def group_names(text: str) -> list[str]:
    """Return the group names in ``"a, b"``, without blanks."""
    return [name.strip() for name in text.split(",") if name.strip()]


# checking


def _cell_problems(draft: ProtocolDraft) -> tuple[Problem, ...]:
    problems: list[Problem] = []
    if not draft.name.strip():
        problems.append(Problem(None, None, "Give the protocol a name"))
    values = [_whole(row.value) for row in draft.rows]
    names = [row.name.strip() for row in draft.rows]
    for index, row in enumerate(draft.rows):
        problems.extend(_row_problems(index, row, values, names))
    return tuple(problems)


def _row_problems(
    index: int, row: DraftRow, values: list[int | None], names: list[str]
) -> list[Problem]:
    problems: list[Problem] = []
    value, name = values[index], names[index]
    if value is None:
        problems.append(Problem(index, Column.VALUE, "Use a whole number"))
    elif values.count(value) > 1:
        problems.append(Problem(index, Column.VALUE, f"Value {value} is used twice"))
    if not name:
        problems.append(Problem(index, Column.NAME, "Give it a name"))
    elif names.count(name) > 1:
        problems.append(Problem(index, Column.NAME, f"The name '{name}' is used twice"))
    if row.role not in ROLES:
        problems.append(Problem(index, Column.ROLE, f"Use one of {', '.join(ROLES)}"))
    if row.duration.strip() and not _positive(row.duration):
        problems.append(
            Problem(index, Column.DURATION, "Use a positive number of seconds, or none")
        )
    clashes = [group for group in group_names(row.groups) if group in names]
    if clashes:
        problems.append(
            Problem(index, Column.GROUPS, f"A group can't have a trigger's name: {clashes[0]}")
        )
    return problems


def _protocol(draft: ProtocolDraft) -> Protocol:
    entries = tuple(
        TriggerEntry(
            value=int(row.value.strip()),
            name=row.name.strip(),
            role=Role(row.role),
            duration_seconds=float(row.duration) if row.duration.strip() else None,
        )
        for row in draft.rows
    )
    groups = tuple(Group(name, tuple(values)) for name, values in group_values(draft).items())
    return Protocol(draft.name.strip(), entries, groups)


def _whole(text: str) -> int | None:
    try:
        return int(text.strip())
    except ValueError:
        return None


def _positive(text: str) -> bool:
    try:
        return float(text) > 0 and float(text) != float("inf")
    except ValueError:
        return False


def _added_row(value: int) -> DraftRow:
    return DraftRow(str(value), f"trigger {value}", ADDED_ROLE)
