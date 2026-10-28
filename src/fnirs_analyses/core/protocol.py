"""Protocols: what trigger values mean.

A protocol maps each trigger value to a name, a role and an optional duration, and defines groups
of values under a name of their own. It is user-supplied (``protocols/*.json``); without one, the
engine shows raw trigger values and doesn't score.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

from fnirs_analyses.core.json_files import check_header, header, read_json, write_json

FORMAT = "fnirs-analyses/protocol"
VERSION = 1

_ENTRY_FIELDS = ("value", "name", "role", "duration_seconds")


class Role(StrEnum):
    """What a trigger's block is for: the baseline, rest, a task, or nothing (ignored)."""

    BASELINE = "baseline"
    REST = "rest"
    TASK = "task"
    IGNORE = "ignore"


@dataclass(frozen=True, slots=True)
class TriggerEntry:
    """A trigger value's name, role and optional block duration in s."""

    value: int
    name: str
    role: Role
    duration_seconds: float | None = None

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError(f"Trigger {self.value} has an empty name; give it a name")
        if self.duration_seconds is not None and self.duration_seconds <= 0:
            raise ValueError(
                f"Trigger {self.value} ({self.name}) has duration {self.duration_seconds} s; "
                "use a positive duration or leave it out"
            )


@dataclass(frozen=True, slots=True)
class Group:
    """A name for several trigger values, e.g. all task values."""

    name: str
    values: tuple[int, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "values", tuple(int(value) for value in self.values))
        if not self.name.strip():
            raise ValueError(f"A group with values {list(self.values)} has an empty name")


@dataclass(frozen=True, slots=True)
class Protocol:
    """Trigger entries, one per value, and groups of values.

    Entry and group names are unique together, so ``values_for(name)`` finds either.
    """

    name: str
    entries: tuple[TriggerEntry, ...]
    groups: tuple[Group, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "entries", tuple(self.entries))
        object.__setattr__(self, "groups", tuple(self.groups))
        if not self.name.strip():
            raise ValueError("The protocol has an empty name; give it a name")
        self._check_values()
        self._check_names()
        self._check_groups()

    def entry(self, value: int) -> TriggerEntry | None:
        """Return the entry for a trigger value, or None when the protocol doesn't have it."""
        return next((entry for entry in self.entries if entry.value == value), None)

    def display(self, value: int) -> str:
        """Return a value as shown to the user: ``"3 · task A"``, or ``"3"`` without an entry."""
        entry = self.entry(value)
        return f"{value} · {entry.name}" if entry is not None else str(value)

    def values_for(self, name: str) -> tuple[int, ...]:
        """Return the values an entry name (one value) or a group name (its values) stands for."""
        for entry in self.entries:
            if entry.name == name:
                return (entry.value,)
        for group in self.groups:
            if group.name == name:
                return group.values
        known = ", ".join(self._names())
        raise ValueError(f"Protocol '{self.name}' has no trigger or group '{name}'; known: {known}")

    def values_with_role(self, role: Role) -> tuple[int, ...]:
        """Return the values whose entry has ``role``, in entry order."""
        return tuple(entry.value for entry in self.entries if entry.role == role)

    def to_dict(self) -> dict[str, object]:
        """Return the protocol as a JSON-ready dict, header included."""
        return {
            **header(FORMAT, VERSION),
            "name": self.name,
            "triggers": [_entry_to_dict(entry) for entry in self.entries],
            "groups": {group.name: list(group.values) for group in self.groups},
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> Protocol:
        """Return the protocol stored in ``data``; raise ``ValueError`` if it isn't valid."""
        check_header(data, FORMAT, VERSION)
        if "name" not in data or "triggers" not in data:
            raise ValueError("A protocol needs 'name' and 'triggers'")
        groups = data.get("groups", {})
        return cls(
            name=str(data["name"]),
            entries=tuple(_entry_from_dict(entry) for entry in _trigger_list(data["triggers"])),
            groups=tuple(Group(str(name), tuple(values)) for name, values in groups.items()),
        )

    def _names(self) -> list[str]:
        return [entry.name for entry in self.entries] + [group.name for group in self.groups]

    def _check_values(self) -> None:
        seen = set()
        for entry in self.entries:
            if entry.value in seen:
                raise ValueError(
                    f"Protocol '{self.name}': trigger value {entry.value} has two entries; keep one"
                )
            seen.add(entry.value)

    def _check_names(self) -> None:
        seen = set()
        for name in self._names():
            if name in seen:
                raise ValueError(
                    f"Protocol '{self.name}': the name '{name}' is used twice; trigger and group "
                    "names must be unique"
                )
            seen.add(name)

    def _check_groups(self) -> None:
        values = {entry.value for entry in self.entries}
        for group in self.groups:
            for value in group.values:
                if value not in values:
                    raise ValueError(
                        f"Protocol '{self.name}': group '{group.name}' has value {value}, which "
                        "has no trigger entry; add an entry or remove the value"
                    )


def load_protocol(path: str | os.PathLike[str]) -> Protocol:
    """Return the protocol stored in a JSON file."""
    try:
        return Protocol.from_dict(read_json(path))
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error


def save_protocol(protocol: Protocol, path: str | os.PathLike[str]) -> None:
    """Write a protocol to a JSON file."""
    write_json(path, protocol.to_dict())


def _entry_to_dict(entry: TriggerEntry) -> dict[str, object]:
    data: dict[str, object] = {"value": entry.value, "name": entry.name, "role": str(entry.role)}
    if entry.duration_seconds is not None:
        data["duration_seconds"] = entry.duration_seconds
    return data


def _entry_from_dict(data: Mapping[str, object]) -> TriggerEntry:
    unknown = [key for key in data if key not in _ENTRY_FIELDS]
    if unknown:
        raise ValueError(
            f"Trigger entry {dict(data)} has unknown fields {unknown}; "
            f"use {', '.join(_ENTRY_FIELDS)}"
        )
    missing = [key for key in ("value", "name", "role") if key not in data]
    if missing:
        raise ValueError(f"Trigger entry {dict(data)} is missing {', '.join(missing)}")
    value = int(data["value"])
    duration = data.get("duration_seconds")
    return TriggerEntry(
        value=value,
        name=str(data["name"]),
        role=_role(data["role"], value),
        duration_seconds=None if duration is None else float(duration),
    )


def _role(role: object, value: int) -> Role:
    try:
        return Role(role)
    except ValueError:
        roles = ", ".join(Role)
        raise ValueError(f"Trigger {value} has role {role!r}; use one of {roles}") from None


def _trigger_list(data: object) -> Sequence[Mapping[str, object]]:
    if not isinstance(data, list):
        raise ValueError(f"A protocol's 'triggers' must be a list; got {type(data).__name__}")
    return data
