"""Tests for classify/tasks.py: tasks, resolving them through a protocol, and their dicts."""

from __future__ import annotations

import pytest

from fnirs_analyses.classify.tasks import NO_CLASS, Classes, ClassSpec, Task, TaskClass
from fnirs_analyses.core.protocol import Group, Protocol, Role, TriggerEntry
from tests.fnirs_analyses import helpers

REST_VS_TASK = Task("rest vs task", (ClassSpec("rest", ("rest",)), ClassSpec("task", ("task",))))
GROUPED = Protocol(
    "grouped",
    (
        TriggerEntry(1, "baseline", Role.BASELINE),
        TriggerEntry(2, "rest", Role.REST),
        TriggerEntry(3, "a", Role.TASK),
        TriggerEntry(4, "b", Role.TASK),
    ),
    (Group("any task", (3, 4)),),
)


def test_resolve_gives_values_per_class_in_order() -> None:
    classes = REST_VS_TASK.resolve(helpers.SYNTHETIC_PROTOCOL)

    assert classes == Classes(
        (TaskClass("rest", ("rest",), (2,)), TaskClass("task", ("task",), (3,)))
    )
    assert classes.names == ("rest", "task")
    assert len(classes) == 2


def test_a_group_label_resolves_to_its_values_without_duplicates() -> None:
    task = Task("t", (ClassSpec("rest", ("rest",)), ClassSpec("any", ("any task", "a"))))

    classes = task.resolve(GROUPED)

    assert classes.classes[1].values == (3, 4)


def test_a_value_in_two_classes_is_refused() -> None:
    task = Task("t", (ClassSpec("x", ("a",)), ClassSpec("y", ("any task",))))

    with pytest.raises(ValueError, match="value 3 is in both 'x' and 'y'"):
        task.resolve(GROUPED)


def test_an_unknown_label_is_refused() -> None:
    task = Task("t", (ClassSpec("x", ("rest",)), ClassSpec("y", ("missing",))))

    with pytest.raises(ValueError, match="no trigger or group 'missing'"):
        task.resolve(GROUPED)


@pytest.mark.parametrize(
    ("classes", "match"),
    [
        ((ClassSpec("x", ("rest",)),), "a model needs 2 or more"),
        ((ClassSpec("x", ("rest",)), ClassSpec("x", ("task",))), "used twice"),
    ],
)
def test_invalid_tasks_are_refused(classes: tuple[ClassSpec, ...], match: str) -> None:
    with pytest.raises(ValueError, match=match):
        Task("t", classes)


def test_a_class_needs_labels() -> None:
    with pytest.raises(ValueError, match="no labels"):
        ClassSpec("x", ())


def test_from_scheme_keeps_the_scheme_order() -> None:
    task = Task.from_scheme("rest vs task", {"rest": ["rest"], "task": ("task",)})

    assert task == REST_VS_TASK


def test_dict_round_trips() -> None:
    classes = REST_VS_TASK.resolve(helpers.SYNTHETIC_PROTOCOL)

    assert Task.from_dict(REST_VS_TASK.to_dict()) == REST_VS_TASK
    assert Classes.from_dict(classes.to_dict()) == classes
    assert REST_VS_TASK.to_dict() == {
        "name": "rest vs task",
        "classes": [{"name": "rest", "labels": ["rest"]}, {"name": "task", "labels": ["task"]}],
    }


def test_from_dict_refuses_unknown_keys() -> None:
    with pytest.raises(ValueError, match="unknown keys"):
        Task.from_dict({**REST_VS_TASK.to_dict(), "extra": 1})


@pytest.mark.parametrize(("value", "index"), [(None, NO_CLASS), (1, NO_CLASS), (2, 0), (3, 1)])
def test_index_of(value: int | None, index: int) -> None:
    classes = REST_VS_TASK.resolve(helpers.SYNTHETIC_PROTOCOL)

    assert classes.index_of(value) == index
