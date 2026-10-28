"""Tests for app/views/colors.py: rest classes are neutral, the others take slots in order."""

from __future__ import annotations

from fnirs_analyses.app.theme import DATA_COLORS, NEUTRAL_CLASS
from fnirs_analyses.app.views.colors import class_colors, differs_color
from fnirs_analyses.classify.tasks import Task
from fnirs_analyses.core.protocol import Protocol, Role, TriggerEntry
from tests.fnirs_analyses import helpers

FIVE = Protocol(
    "five",
    (
        TriggerEntry(1, "rest", Role.REST),
        *(TriggerEntry(value, f"task {value}", Role.TASK) for value in range(2, 7)),
    ),
)


def test_rest_is_neutral_and_the_task_takes_the_first_slot() -> None:
    classes = helpers.REST_VS_TASK.resolve(helpers.SYNTHETIC_PROTOCOL)

    colors = class_colors(classes, helpers.SYNTHETIC_PROTOCOL)

    assert colors == (NEUTRAL_CLASS, DATA_COLORS[0])
    assert differs_color(colors) == DATA_COLORS[1]


def test_five_task_classes_take_five_slots() -> None:
    task = Task.from_scheme("which", {f"task {v}": [f"task {v}"] for v in range(2, 7)})

    colors = class_colors(task.resolve(FIVE), FIVE)

    assert colors == DATA_COLORS[:5]
    assert differs_color(colors) == DATA_COLORS[5]


def test_without_a_protocol_every_class_takes_a_slot() -> None:
    classes = helpers.REST_VS_TASK.resolve(helpers.SYNTHETIC_PROTOCOL)

    assert class_colors(classes, None) == DATA_COLORS[:2]


def test_a_class_with_rest_and_task_values_takes_a_slot() -> None:
    task = Task.from_scheme("mixed", {"mixed": ["rest", "task 2"], "other": ["task 3"]})

    assert class_colors(task.resolve(FIVE), FIVE) == DATA_COLORS[:2]
