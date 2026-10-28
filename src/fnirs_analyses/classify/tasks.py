"""Tasks: what a model tells apart, as named classes of protocol labels.

A ``Task`` names its classes by protocol entry or group names (``{"rest": ["rest"]}``), so it reads
the same with any protocol that has those names. ``Task.resolve()`` turns it into ``Classes``:
the trigger values per class, in the order of the model's probability columns.

Tasks and classes sit inside bundles, so they have no file header of their own.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from fnirs_analyses.core.json_files import (
    check_keys,
    require_list,
    require_number,
    require_object,
    require_text,
)
from fnirs_analyses.core.protocol import Protocol

NO_CLASS = -1  # a label in none of the task's classes, or no label yet


@dataclass(frozen=True, slots=True)
class ClassSpec:
    """A class as the user names it: protocol entry or group names, e.g. ``("rest",)``."""

    name: str
    labels: tuple[str, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "labels", tuple(self.labels))
        if not self.name.strip():
            raise ValueError(f"A class with labels {list(self.labels)} has an empty name")
        if not self.labels:
            raise ValueError(f"Class '{self.name}' has no labels; give it one or more")


@dataclass(frozen=True, slots=True)
class TaskClass:
    """A resolved class: its name, the labels it was given and the trigger values they stand for."""

    name: str
    labels: tuple[str, ...]
    values: tuple[int, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "labels", tuple(self.labels))
        object.__setattr__(self, "values", tuple(int(value) for value in self.values))


@dataclass(frozen=True, slots=True)
class Classes:
    """A task resolved through a protocol; class ``i`` is column ``i`` of the probabilities."""

    classes: tuple[TaskClass, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "classes", tuple(self.classes))

    @property
    def names(self) -> tuple[str, ...]:
        """Return the class names in column order."""
        return tuple(task_class.name for task_class in self.classes)

    def __len__(self) -> int:
        return len(self.classes)

    def index_of(self, value: int | None) -> int:
        """Return the class index of a trigger value; ``NO_CLASS`` for None or a value in none."""
        if value is None:
            return NO_CLASS
        for index, task_class in enumerate(self.classes):
            if value in task_class.values:
                return index
        return NO_CLASS

    def to_dict(self) -> list[dict[str, object]]:
        """Return ``[{"name", "labels", "values"}, ...]`` in column order."""
        return [
            {"name": c.name, "labels": list(c.labels), "values": list(c.values)}
            for c in self.classes
        ]

    @classmethod
    def from_dict(cls, data: Sequence[Mapping[str, object]]) -> Classes:
        """Return the classes stored by ``to_dict()``; unknown and missing keys are errors."""
        classes = []
        for item in require_list(data, "The classes"):
            item = require_object(item, "A class")
            check_keys(item, ("name", "labels", "values"), "A class")
            classes.append(
                TaskClass(
                    name=require_text(item["name"], "A class name"),
                    labels=tuple(
                        require_text(label, "A class label")
                        for label in require_list(item["labels"], "A class's 'labels'")
                    ),
                    values=tuple(
                        int(require_number(value, "A class value"))
                        for value in require_list(item["values"], "A class's 'values'")
                    ),
                )
            )
        return cls(tuple(classes))


@dataclass(frozen=True, slots=True)
class Task:
    """What a model tells apart: two or more named classes of protocol labels."""

    name: str
    classes: tuple[ClassSpec, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "classes", tuple(self.classes))
        if not self.name.strip():
            raise ValueError("A task needs a name")
        if len(self.classes) < 2:
            raise ValueError(
                f"Task '{self.name}' has {len(self.classes)} class(es); a model needs 2 or more"
            )
        names = [spec.name for spec in self.classes]
        duplicates = sorted({name for name in names if names.count(name) > 1})
        if duplicates:
            raise ValueError(
                f"Task '{self.name}': class names {duplicates} are used twice; make them unique"
            )

    @classmethod
    def from_scheme(cls, name: str, scheme: Mapping[str, Sequence[str]]) -> Task:
        """Return the task with one class per scheme entry: ``{class name: labels}``, in order."""
        return cls(name, tuple(ClassSpec(key, tuple(labels)) for key, labels in scheme.items()))

    def resolve(self, protocol: Protocol) -> Classes:
        """Return the classes with their trigger values in ``protocol``.

        A class's values are those of its labels, in order and without duplicates. Raise
        ``ValueError`` for a label the protocol lacks, or a value in two classes.
        """
        resolved = []
        owner: dict[int, str] = {}
        for spec in self.classes:
            values = dict.fromkeys(
                value for label in spec.labels for value in protocol.values_for(label)
            )
            for value in values:
                if value in owner:
                    raise ValueError(
                        f"Task '{self.name}': value {value} is in both '{owner[value]}' and "
                        f"'{spec.name}'; give each value one class"
                    )
                owner[value] = spec.name
            resolved.append(TaskClass(spec.name, spec.labels, tuple(values)))
        return Classes(tuple(resolved))

    def to_dict(self) -> dict[str, object]:
        """Return ``{"name", "classes": [{"name", "labels"}, ...]}``."""
        return {
            "name": self.name,
            "classes": [{"name": spec.name, "labels": list(spec.labels)} for spec in self.classes],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> Task:
        """Return the task stored by ``to_dict()``; unknown and missing keys are errors."""
        check_keys(data, ("name", "classes"), "A task")
        specs = []
        for item in require_list(data["classes"], "A task's 'classes'"):
            item = require_object(item, "A task class")
            check_keys(item, ("name", "labels"), "A task class")
            labels = require_list(item["labels"], "A task class's 'labels'")
            specs.append(
                ClassSpec(
                    require_text(item["name"], "A task class name"),
                    tuple(require_text(label, "A task class label") for label in labels),
                )
            )
        return cls(require_text(data["name"], "The task name"), tuple(specs))
