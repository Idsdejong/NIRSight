"""Events: markers at times, the one block rule, and the marker map that names marker values.

A marker is a raw value (a string, since LSL markers can be text) at a time. Markers are stored
raw and translated when used: the marker map gives each value a name and a role, and a change to
it applies at once to every marker, old and new. An unmapped value shows as itself and has no
role.

The block rule: a marker's block runs from its time to the next strictly later marker of any
value; markers at the same time share that end, and the last block runs to the end given (None
while live). Shading, the baseline, scoring and the views all use ``blocks``; nothing reads a
duration.

The marker map is embedded in session settings, so it has no file header of its own.

Conditions (Response): a value with the task role, or an unmapped value once seen. Rest and
baseline values are the GLM's implicit baseline; ignored values are left out.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

import numpy as np

from fnirs_analyses.core.json_files import check_keys, require_object, require_text


@dataclass(frozen=True, slots=True)
class Marker:
    """A marker value at a time in s, on the clock of whatever holds it."""

    time: float
    value: str


class MarkerLog:
    """Markers in time order; markers with equal times keep their arrival order.

    Markers can arrive late, so ``add`` inserts each at its place in time rather than at the end.
    """

    def __init__(self, markers: Iterable[Marker] = ()) -> None:
        self._times: list[float] = []
        self._markers: list[Marker] = []
        self._cached: tuple[Marker, ...] | None = ()
        for marker in markers:
            self._insert(marker)

    def __len__(self) -> int:
        return len(self._markers)

    def add(self, times: Sequence[float] | np.ndarray, values: Sequence[str] | np.ndarray) -> None:
        """Insert markers given as parallel sequences of times (s) and values."""
        if len(times) != len(values):
            raise ValueError(
                f"MarkerLog.add: got {len(times)} times and {len(values)} values; "
                "pass one value per time"
            )
        for time, value in zip(times, values, strict=True):
            self._insert(Marker(float(time), str(value)))

    @property
    def markers(self) -> tuple[Marker, ...]:
        """Return all markers in time order, as a tuple that is safe to hand to another thread.

        The same tuple is returned until a marker is added, so callers may cache by identity.
        """
        if self._cached is None:
            self._cached = tuple(self._markers)
        return self._cached

    def _insert(self, marker: Marker) -> None:
        index = bisect_right(self._times, marker.time)
        self._times.insert(index, marker.time)
        self._markers.insert(index, marker)
        self._cached = None


@dataclass(frozen=True, slots=True)
class Block:
    """A marker's block in s on the markers' clock; ``end`` None while it still runs."""

    start: float
    end: float | None
    value: str


def blocks(markers: Sequence[Marker], end: float | None) -> tuple[Block, ...]:
    """Return one block per marker, in order: until the next strictly later marker, else ``end``.

    Markers at the same time share their end. ``markers`` are in time order, as a ``MarkerLog``
    gives them.
    """
    ends: dict[float, float | None] = {}
    later = end
    for marker in reversed(markers):
        if marker.time not in ends:
            ends[marker.time] = later
            later = marker.time
    return tuple(Block(marker.time, ends[marker.time], marker.value) for marker in markers)


class Role(StrEnum):
    """What a marker's block is for: the baseline, rest, a task, or nothing (ignored)."""

    BASELINE = "baseline"
    REST = "rest"
    TASK = "task"
    IGNORE = "ignore"


@dataclass(frozen=True, slots=True)
class MarkerEntry:
    """A marker value's name and role."""

    value: str
    name: str
    role: Role

    def __post_init__(self) -> None:
        if not self.value.strip():
            raise ValueError("A marker entry has an empty value; give it the marker's value")
        if not self.name.strip():
            raise ValueError(f"Marker {self.value} has an empty name; give it a name")


@dataclass(frozen=True, slots=True)
class MarkerMap:
    """The names and roles of marker values, one entry per value."""

    entries: tuple[MarkerEntry, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "entries", tuple(self.entries))
        seen = set()
        for entry in self.entries:
            if entry.value in seen:
                raise ValueError(f"Marker {entry.value} has two entries; keep one")
            seen.add(entry.value)

    def entry(self, value: str) -> MarkerEntry | None:
        """Return the entry for a marker value, or None when it is unmapped."""
        return next((entry for entry in self.entries if entry.value == value), None)

    def name(self, value: str) -> str:
        """Return a value's name; the value itself when it is unmapped."""
        entry = self.entry(value)
        return value if entry is None else entry.name

    def role(self, value: str) -> Role | None:
        """Return a value's role; None when it is unmapped."""
        entry = self.entry(value)
        return None if entry is None else entry.role

    def display(self, value: str) -> str:
        """Return a value as shown to the user: ``"3 · task A"``, or ``"3"`` when unmapped."""
        entry = self.entry(value)
        return value if entry is None else f"{value} · {entry.name}"

    def values_with_role(self, role: Role) -> tuple[str, ...]:
        """Return the values whose entry has ``role``, in entry order."""
        return tuple(entry.value for entry in self.entries if entry.role == role)

    def names(self) -> dict[str, str]:
        """Return ``{value: name}`` for the mapped values."""
        return {entry.value: entry.name for entry in self.entries}

    def translate(self, markers: Sequence[Marker]) -> tuple[Marker, ...]:
        """Return the markers with their values replaced by their names, at the same times."""
        names = self.names()
        return tuple(
            Marker(marker.time, names.get(marker.value, marker.value)) for marker in markers
        )

    def to_dict(self) -> dict[str, dict[str, str]]:
        """Return ``{"3": {"name": "task A", "role": "task"}, ...}`` in entry order."""
        return {
            entry.value: {"name": entry.name, "role": str(entry.role)} for entry in self.entries
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> MarkerMap:
        """Return the map stored by ``to_dict()``; raise ``ValueError`` if it isn't valid."""
        entries = []
        for value, item in require_object(data, "The marker map").items():
            item = require_object(item, f"Marker {value}")
            check_keys(item, ("name", "role"), f"Marker {value}")
            entries.append(
                MarkerEntry(
                    str(value),
                    require_text(item["name"], f"Marker {value}'s name"),
                    _role(item["role"], str(value)),
                )
            )
        return cls(tuple(entries))


def conditions(
    marker_map: MarkerMap, markers: Sequence[Marker], roles: Iterable[Role] = (Role.TASK,)
) -> tuple[str, ...]:
    """Return the marker values that are conditions: those with one of ``roles``, in map order,
    then the unmapped values among ``markers``, numbers in numeric order before other text."""
    wanted = set(roles)
    mapped = tuple(entry.value for entry in marker_map.entries if entry.role in wanted)
    unmapped = {marker.value for marker in markers if marker_map.entry(marker.value) is None}
    return mapped + tuple(sorted(unmapped, key=_value_order))


def onsets(markers: Sequence[Marker], value: str) -> tuple[float, ...]:
    """Return the times of the markers with ``value``, in time order."""
    return tuple(marker.time for marker in markers if marker.value == value)


def _value_order(value: str) -> tuple[int, float, str]:
    try:
        return (0, float(value), value)
    except ValueError:
        return (1, 0.0, value)


def _role(role: object, value: str) -> Role:
    try:
        return Role(role)
    except ValueError:
        roles = ", ".join(Role)
        raise ValueError(f"Marker {value} has role {role!r}; use one of {roles}") from None
