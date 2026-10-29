"""Montages: optode positions in mm and the source–detector pairs they cover.

A montage comes from the file when it has positions, else from a montage file
(``montages/*.json``). Beer–Lambert needs its distances; maps need its positions. File readers
convert their length unit to mm with ``millimetres_per()``, so a ``Montage`` is always in mm.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from fnirs_analyses.core.channels import pair_name, parse_pair
from fnirs_analyses.core.json_files import check_header, header, read_json, write_json

Position = tuple[float, float, float]

FORMAT = "fnirs-analyses/montage"
VERSION = 1
MILLIMETRES_PER_UNIT = {"mm": 1.0, "cm": 10.0, "m": 1000.0}


def millimetres_per(unit: str) -> float:
    """Return how many mm one ``unit`` is (``"cm"`` gives 10); raise for an unknown unit."""
    try:
        return MILLIMETRES_PER_UNIT[unit.strip().lower()]
    except KeyError:
        known = ", ".join(MILLIMETRES_PER_UNIT)
        raise ValueError(f"Unknown length unit {unit!r}; use one of {known}") from None


@dataclass(frozen=True, slots=True)
class Montage:
    """Optode positions in mm and the pairs they cover.

    Source *k* (1-based, as in pair names) is ``sources[k - 1]``; likewise for detectors. Pairs are
    normalised to ``"S1_D3"``.
    """

    name: str
    sources: tuple[Position, ...]
    detectors: tuple[Position, ...]
    pairs: tuple[str, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "sources", _positions(self.sources, "source"))
        object.__setattr__(self, "detectors", _positions(self.detectors, "detector"))
        object.__setattr__(self, "pairs", tuple(self._normalised(pair) for pair in self.pairs))

    def distances_mm(self, pairs: Sequence[str]) -> np.ndarray:
        """Return the source–detector distance per pair in mm, ``(len(pairs),)``."""
        covered = set(self.pairs)
        missing = [pair for pair in pairs if pair not in covered]
        if missing:
            raise ValueError(
                f"Montage '{self.name}' has no positions for {', '.join(missing)}; "
                "use a montage that covers these pairs"
            )
        optodes = [parse_pair(pair) for pair in pairs]
        sources = np.array([self.sources[source - 1] for source, _ in optodes], dtype=float)
        detectors = np.array([self.detectors[detector - 1] for _, detector in optodes], dtype=float)
        return np.linalg.norm(sources.reshape(-1, 3) - detectors.reshape(-1, 3), axis=1)

    def missing(self, pairs: Sequence[str]) -> tuple[str, ...]:
        """Return the requested pair names that this montage does not cover, in order."""
        covered = set(self.pairs)
        return tuple(pair for pair in pairs if pair not in covered)

    def to_dict(self) -> dict[str, object]:
        """Return the montage as a JSON-ready dict in mm, header included."""
        return {
            **header(FORMAT, VERSION),
            "name": self.name,
            "units": "mm",
            "sources": [list(position) for position in self.sources],
            "detectors": [list(position) for position in self.detectors],
            "pairs": list(self.pairs),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> Montage:
        """Return the montage stored in ``data``; positions must be in mm."""
        check_header(data, FORMAT, VERSION)
        missing = [
            key for key in ("name", "units", "sources", "detectors", "pairs") if key not in data
        ]
        if missing:
            raise ValueError(f"A montage needs {', '.join(missing)}")
        if data["units"] != "mm":
            raise ValueError(f"Montage files store positions in mm; got units {data['units']!r}")
        return cls(
            name=str(data["name"]),
            sources=tuple(tuple(position) for position in data["sources"]),
            detectors=tuple(tuple(position) for position in data["detectors"]),
            pairs=tuple(str(pair) for pair in data["pairs"]),
        )

    def _normalised(self, pair: str) -> str:
        optodes = parse_pair(pair)
        if optodes is None:
            raise ValueError(f"Montage '{self.name}': '{pair}' is not a pair; write it as S1_D3")
        source, detector = optodes
        if not 1 <= source <= len(self.sources) or not 1 <= detector <= len(self.detectors):
            raise ValueError(
                f"Montage '{self.name}': pair {pair} refers to an optode it has no position for "
                f"({len(self.sources)} sources, {len(self.detectors)} detectors)"
            )
        return pair_name(source, detector)


def load_montage(path: str | os.PathLike[str]) -> Montage:
    """Return the montage stored in a JSON file."""
    try:
        return Montage.from_dict(read_json(path))
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error


def save_montage(montage: Montage, path: str | os.PathLike[str]) -> None:
    """Write a montage to a JSON file."""
    write_json(path, montage.to_dict())


def _positions(positions: Sequence[Sequence[float]], kind: str) -> tuple[Position, ...]:
    result = []
    for number, position in enumerate(positions, start=1):
        if len(position) != 3:
            raise ValueError(
                f"The position of {kind} {number} has {len(position)} coordinates; give 3"
            )
        x, y, z = (float(coordinate) for coordinate in position)
        result.append((x, y, z))
    return tuple(result)
