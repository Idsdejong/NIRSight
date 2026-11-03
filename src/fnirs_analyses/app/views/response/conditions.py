"""The Response conditions table, like TS's contrasts table: per condition whether its event
average is shown and its weight on the contrast page shown (+, −, off), then the pages.

Pure edits of ``ResponseSettings`` turn a click into the settings to send (``SetResponse``):
the first edit writes out the default page (every condition at +), after which a condition first
seen later is off on the pages there are. Rest values have no weight (they are the GLM's
baseline), but their averages can be shown, off by default.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

from fnirs_analyses.app.views.response.choice import ResponseChoice
from fnirs_analyses.core.events import Marker, MarkerMap, Role, conditions
from fnirs_analyses.session.snapshot import ContrastPage, ResponseSettings

WEIGHT_TEXT = {1: "+", -1: "−", 0: "off"}
_NEXT = {1: -1, -1: 0, 0: 1}  # a click cycles +, −, off
NO_CONDITIONS = "No conditions yet: a task-role value or an unmapped marker makes one"


@dataclass(frozen=True, slots=True)
class ConditionRow:
    """A condition: its marker value, its label (``"3 · task"``), whether its average is shown,
    and its weight on the page shown (None for a rest value, which has none)."""

    value: str
    label: str
    shown: bool
    weight: int | None


@dataclass(frozen=True, slots=True)
class ConditionsView:
    """The conditions table, the page shown (0-based) of ``n_pages``, conjunction, and a note
    when there are no conditions (``""`` otherwise)."""

    rows: tuple[ConditionRow, ...]
    page: int
    n_pages: int
    conjunction: bool
    note: str = ""

    @property
    def page_text(self) -> str:
        """Return ``"Page 1 of 2"``."""
        return f"Page {self.page + 1} of {self.n_pages}"


def task_conditions(marker_map: MarkerMap, markers: Sequence[Marker]) -> tuple[str, ...]:
    """Return the conditions with a GLM predictor: task-role values, then unmapped ones seen."""
    return conditions(marker_map, markers)


def rest_values(marker_map: MarkerMap) -> tuple[str, ...]:
    """Return the rest-role values, whose averages can be shown as a control."""
    return marker_map.values_with_role(Role.REST)


def shown_conditions(
    marker_map: MarkerMap, markers: Sequence[Marker], choice: ResponseChoice
) -> tuple[str, ...]:
    """Return the conditions whose averages are shown: the task conditions not hidden, then the
    rest values shown."""
    tasks = tuple(v for v in task_conditions(marker_map, markers) if v not in choice.hidden)
    return tasks + tuple(v for v in rest_values(marker_map) if v in choice.shown_rest)


def conditions_view(
    marker_map: MarkerMap,
    markers: Sequence[Marker],
    settings: ResponseSettings,
    choice: ResponseChoice,
) -> ConditionsView:
    """Return the table for the current conditions and pages; the page shown is clamped."""
    tasks = task_conditions(marker_map, markers)
    pages = settings.page_weights(tasks)
    page = min(choice.page, len(pages) - 1)
    rows = tuple(
        ConditionRow(value, marker_map.display(value), value not in choice.hidden, weight)
        for value, weight in ((v, pages[page].weight(v)) for v in tasks)
    ) + tuple(
        ConditionRow(value, marker_map.display(value), value in choice.shown_rest, None)
        for value in rest_values(marker_map)
    )
    return ConditionsView(
        rows, page, len(pages), choice.conjunction, "" if tasks else NO_CONDITIONS
    )


def cycled(
    settings: ResponseSettings, tasks: tuple[str, ...], page: int, value: str
) -> ResponseSettings:
    """Return ``settings`` with ``value``'s weight on ``page`` moved on: + to −, − to off, off
    to +."""
    pages = list(settings.page_weights(tasks))
    weights = dict(pages[page].weights)
    weight = _NEXT[weights.get(value, 0)]
    order = [*tasks, *(v for v in weights if v not in tasks)]
    weights[value] = weight
    pages[page] = ContrastPage(tuple((v, weights[v]) for v in order if weights.get(v, 0)))
    return replace(settings, pages=tuple(pages))


def added_page(settings: ResponseSettings, tasks: tuple[str, ...]) -> ResponseSettings:
    """Return ``settings`` with a new last page, every condition at +."""
    new = ContrastPage(tuple((value, 1) for value in tasks))
    return replace(settings, pages=(*settings.page_weights(tasks), new))


def removed_page(settings: ResponseSettings, tasks: tuple[str, ...], page: int) -> ResponseSettings:
    """Return ``settings`` without ``page``; the last page stays."""
    pages = settings.page_weights(tasks)
    if len(pages) <= 1:
        return settings
    return replace(settings, pages=pages[:page] + pages[page + 1 :])
