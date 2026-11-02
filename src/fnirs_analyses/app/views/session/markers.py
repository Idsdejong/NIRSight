"""The Markers card's view: the marker map's draft in an editor, its state, the unmapped values
seen in the recording and a note.

Each editor cell carries its problem, so the widget can mark it; the problems are also listed
below the editor. A valid draft is the session's marker map: edits apply at once.
"""

from __future__ import annotations

from dataclasses import dataclass

from fnirs_analyses.app.views.common import Status, StatusLineView
from fnirs_analyses.app.views.session.draft import (
    ROLES,
    Column,
    DraftCheck,
    MarkersDraft,
    check,
    unmapped,
)
from fnirs_analyses.session.snapshot import Snapshot

MARKERS_NOTE = (
    "Names and roles for the marker values in this recording. Edits apply to the session as soon "
    "as they are valid: they relabel, rescore and, under the baseline-markers rule, can move the "
    "baseline. A model's classes list the marker names they accept."
)
COLUMN_TITLES = ("Value", "Name", "Role")


@dataclass(frozen=True, slots=True)
class EditorRow:
    """A row of the editor: its cells in ``Column`` order, and each cell's problem (``""`` when
    fine)."""

    cells: tuple[str, ...]
    problems: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class EditorView:
    """The editor: the rows, the role choices, the problems as status lines, and the unmapped
    values the "Add unmapped values" button adds (``()`` hides it)."""

    rows: tuple[EditorRow, ...]
    roles: tuple[str, ...]
    problems: tuple[StatusLineView, ...]
    add_values: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class MarkersView:
    """The Markers card.

    - ``state``: None when the draft is valid (it is the session's map); BAD "Not applied: 2
      problems · …" when it isn't.
    - ``unmapped``: ``"Unmapped values: none"``.
    """

    state: StatusLineView | None
    editor: EditorView
    unmapped: str
    note: str


def markers_view(snapshot: Snapshot, draft: MarkersDraft) -> MarkersView:
    """Return the Markers card for ``draft``."""
    checked = check(draft)
    missing = unmapped([marker.value for marker in snapshot.markers], draft)
    return MarkersView(
        state=_state(checked),
        editor=_editor(draft, checked, missing),
        unmapped=f"Unmapped values: {', '.join(missing) or 'none'}",
        note=MARKERS_NOTE,
    )


def _state(checked: DraftCheck) -> StatusLineView | None:
    if checked.markers is not None:
        return None
    n = len(checked.problems)
    problems = f"{n} problem" if n == 1 else f"{n} problems"
    return StatusLineView(
        Status.BAD, "Not applied", f"{problems} · the session keeps the last valid map"
    )


def _editor(draft: MarkersDraft, checked: DraftCheck, missing: tuple[str, ...]) -> EditorView:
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
    problems = tuple(
        StatusLineView(
            Status.BAD,
            "Markers" if problem.row is None else f"Row {problem.row + 1}",
            problem.text,
        )
        for problem in checked.problems
    )
    return EditorView(rows=rows, roles=ROLES, problems=problems, add_values=missing)
