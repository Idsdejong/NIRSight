"""Tests for app/views/colors.py: rest classes are neutral, the others take slots in order."""

from __future__ import annotations

from fnirs_analyses.app.theme import DATA_COLORS, NEUTRAL_CLASS
from fnirs_analyses.app.views.colors import class_colors, differs_color
from fnirs_analyses.classify.model import Classes
from fnirs_analyses.core.events import MarkerEntry, MarkerMap, Role
from tests.fnirs_analyses import helpers

FIVE = MarkerMap(
    (
        MarkerEntry("1", "rest", Role.REST),
        *(MarkerEntry(str(value), f"task {value}", Role.TASK) for value in range(2, 7)),
    )
)


def test_rest_is_neutral_and_the_task_takes_the_first_slot() -> None:
    colors = class_colors(helpers.REST_VS_TASK, helpers.SYNTHETIC_MARKERS)

    assert colors == (NEUTRAL_CLASS, DATA_COLORS[0])
    assert differs_color(colors) == DATA_COLORS[1]


def test_five_task_classes_take_five_slots() -> None:
    classes = Classes(tuple((f"task {v}", (f"task {v}",)) for v in range(2, 7)))

    colors = class_colors(classes, FIVE)

    assert colors == DATA_COLORS[:5]
    assert differs_color(colors) == DATA_COLORS[5]


def test_without_a_marker_map_every_class_takes_a_slot() -> None:
    assert class_colors(helpers.REST_VS_TASK, MarkerMap()) == DATA_COLORS[:2]


def test_a_class_with_rest_and_task_labels_takes_a_slot() -> None:
    classes = Classes((("mixed", ("rest", "task 2")), ("other", ("task 3",))))

    assert class_colors(classes, FIVE) == DATA_COLORS[:2]
