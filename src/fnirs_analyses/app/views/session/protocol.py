"""The protocol card's view: the protocol file combo, the draft in an editor, the actions on it,
and its state.

The combo lists the protocol files; the draft's file is selected, marked "· edited" when the draft
differs from it, and a draft in no file is listed as "· not saved". Each editor cell carries its
problem, so the widget can mark it; the problems are also listed below the editor.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from fnirs_analyses.app.protocol_files import ProtocolFile
from fnirs_analyses.app.views.common import Status, StatusLineView
from fnirs_analyses.app.views.formatting import values_text
from fnirs_analyses.app.views.session.draft import (
    ROLES,
    Column,
    DraftCheck,
    ProtocolDraft,
    check,
    group_values,
    row_values,
    unsaved,
)
from fnirs_analyses.session.snapshot import Snapshot

PROTOCOL_NOTE = (
    "A group gives several task values one name, for contrasts and model classes; separate groups "
    "with commas. Edits apply to the session as soon as they are valid; Save writes the file. A "
    "protocol change relabels and rescores at once; under the protocol baseline rule it can also "
    "move the baseline."
)
NO_PROTOCOL_NOTE = (
    "Without a protocol, triggers show as raw values, the baseline can only be the first N s, and "
    "scoring is off. New starts a protocol from the trigger values seen so far."
)
COLUMN_TITLES = ("Value", "Name", "Role", "Duration (s)", "Group")


class ChoiceKind(StrEnum):
    """What choosing an entry of the protocol combo does."""

    FILE = "file"  # read the file and use its protocol
    IN_USE = "in use"  # the draft, in no file: nothing
    NONE = "none"  # use no protocol
    OTHER = "other"  # pick another file


@dataclass(frozen=True, slots=True)
class ProtocolChoice:
    """An entry of the protocol combo; ``path`` is set for ``FILE``."""

    label: str
    kind: ChoiceKind
    path: str = ""


@dataclass(frozen=True, slots=True)
class EditorRow:
    """A row of the editor: its cells in ``Column`` order, and each cell's problem (``""`` when
    fine)."""

    cells: tuple[str, ...]
    problems: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class EditorView:
    """The editor: the protocol's name and its problem, the rows, the role choices, the groups
    (``"Groups: active (3–7)"``), the problems as status lines, and the unlabelled values the
    "Add unlabelled values" button adds (``()`` hides it)."""

    name: str
    name_problem: str
    rows: tuple[EditorRow, ...]
    roles: tuple[str, ...]
    groups: str
    problems: tuple[StatusLineView, ...]
    add_values: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class ProtocolActions:
    """Which of Save, Save as…, Delete and Revert can be used; New always can."""

    can_save: bool
    can_save_as: bool
    can_delete: bool
    can_revert: bool


@dataclass(frozen=True, slots=True)
class ProtocolView:
    """The protocol card.

    - ``selected``: index into ``choices`` of the draft, or of None without one.
    - ``error``: why the last file action failed (a file that can't be used, saved or deleted).
    - ``state``: None when the draft is saved; "Unsaved changes · in use by the session"; or, BAD,
      "Not applied: 2 problems · …" when it isn't a valid protocol.
    - ``editor``: None without a draft (no protocol).
    - ``unlabelled``: ``"Unlabelled values: none"``; ``""`` without a draft.
    """

    choices: tuple[ProtocolChoice, ...]
    selected: int
    error: StatusLineView | None
    state: StatusLineView | None
    editor: EditorView | None
    actions: ProtocolActions
    unlabelled: str
    note: str


def protocol_view(
    snapshot: Snapshot,
    files: Sequence[ProtocolFile],
    draft: ProtocolDraft | None,
    error: tuple[str, str] | None,
) -> ProtocolView:
    """Return the protocol card for ``draft`` (None: no protocol), with ``files`` in the combo.

    ``error`` is the label and text of the last failed file action (``("Not saved", "…")``), or
    None.
    """
    error_line = None if error is None else StatusLineView(Status.BAD, *error)
    if draft is None:
        choices = [_file_choice(file, edited=False) for file in files]
        choices += [
            ProtocolChoice("None", ChoiceKind.NONE),
            ProtocolChoice("Other file…", ChoiceKind.OTHER),
        ]
        actions = ProtocolActions(False, False, False, False)
        return ProtocolView(
            tuple(choices), len(choices) - 2, error_line, None, None, actions, "", NO_PROTOCOL_NOTE
        )
    checked = check(draft)
    changed = unsaved(draft, checked)
    choices, selected = _choices(files, draft, changed)
    missing = _unlabelled(snapshot, draft)
    listed = ", ".join(str(value) for value in missing) or "none"
    return ProtocolView(
        choices=choices,
        selected=selected,
        error=error_line,
        state=_state(checked, changed),
        editor=_editor(draft, checked, missing),
        actions=ProtocolActions(
            can_save=bool(draft.path) and checked.protocol is not None and changed,
            can_save_as=checked.protocol is not None,
            can_delete=bool(draft.path),
            can_revert=draft.saved is not None and changed,
        ),
        unlabelled=f"Unlabelled values: {listed}",
        note=PROTOCOL_NOTE,
    )


def _choices(
    files: Sequence[ProtocolFile], draft: ProtocolDraft, changed: bool
) -> tuple[tuple[ProtocolChoice, ...], int]:
    choices = []
    selected = None
    for index, file in enumerate(files):
        mine = bool(draft.path) and file.path == Path(draft.path)
        choices.append(_file_choice(file, edited=mine and changed))
        if mine:
            selected = index
    if selected is None:
        selected = len(choices)
        name = draft.name.strip() or "unnamed"
        choices.append(ProtocolChoice(f"{name} · not saved", ChoiceKind.IN_USE))
    choices += [
        ProtocolChoice("None", ChoiceKind.NONE),
        ProtocolChoice("Other file…", ChoiceKind.OTHER),
    ]
    return tuple(choices), selected


def _file_choice(file: ProtocolFile, edited: bool) -> ProtocolChoice:
    where = f"{file.path.parent.name}/{file.path.name}"
    if file.protocol is None:
        label = f"{where} · can't be read"
    else:
        label = f"{file.protocol.name} · {where}" + (" · edited" if edited else "")
    return ProtocolChoice(label, ChoiceKind.FILE, str(file.path))


def _state(checked: DraftCheck, changed: bool) -> StatusLineView | None:
    if not changed:
        return None
    if checked.protocol is None:
        n = len(checked.problems)
        problems = f"{n} problem" if n == 1 else f"{n} problems"
        return StatusLineView(
            Status.BAD, "Not applied", f"{problems} · the session keeps the last valid version"
        )
    return StatusLineView(None, "Unsaved changes", "in use by the session")


def _editor(draft: ProtocolDraft, checked: DraftCheck, missing: tuple[int, ...]) -> EditorView:
    cell_problems: dict[tuple[int, Column], str] = {}
    for problem in checked.problems:
        if problem.row is not None and problem.column is not None:
            cell_problems.setdefault((problem.row, problem.column), problem.text)
    rows = tuple(
        EditorRow(
            cells=tuple(row.cell(column) for column in Column),
            problems=tuple(cell_problems.get((index, column), "") for column in Column),
        )
        for index, row in enumerate(draft.rows)
    )
    groups = group_values(draft)
    groups_text = ", ".join(
        f"{name} ({values_text(sorted(values))})" if values else name
        for name, values in groups.items()
    )
    problems = tuple(
        StatusLineView(
            Status.BAD,
            "Protocol" if problem.row is None else f"Row {problem.row + 1}",
            problem.text,
        )
        for problem in checked.problems
    )
    return EditorView(
        name=draft.name,
        name_problem="" if draft.name.strip() else "Give the protocol a name",
        rows=rows,
        roles=ROLES,
        groups=f"Groups: {groups_text or 'none'}",
        problems=problems,
        add_values=missing,
    )


def _unlabelled(snapshot: Snapshot, draft: ProtocolDraft) -> tuple[int, ...]:
    """Return the trigger values seen so far that no row of ``draft`` has, sorted."""
    known = row_values(draft)
    return tuple(sorted({t.value for t in snapshot.triggers if t.value not in known}))
