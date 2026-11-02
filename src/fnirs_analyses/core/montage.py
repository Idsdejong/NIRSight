"""Montages: optode positions in mm and the source–detector pairs they cover.

A recording's montage comes from its dataset's BIDS optode files (``optodes.tsv`` with
``coordsystem.json``). Beer–Lambert needs its distances; maps need its positions. Readers convert
their length unit to mm with ``millimetres_per()``, so a ``Montage`` is always in mm.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from fnirs_analyses.core.channels import pair_name, parse_pair

Position = tuple[float, float, float]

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
                f"No optode positions for {', '.join(missing)}; the optode files must cover "
                "these pairs"
            )
        optodes = [parse_pair(pair) for pair in pairs]
        sources = np.array([self.sources[source - 1] for source, _ in optodes], dtype=float)
        detectors = np.array([self.detectors[detector - 1] for _, detector in optodes], dtype=float)
        return np.linalg.norm(sources.reshape(-1, 3) - detectors.reshape(-1, 3), axis=1)

    def missing(self, pairs: Sequence[str]) -> tuple[str, ...]:
        """Return the requested pair names that this montage does not cover, in order."""
        covered = set(self.pairs)
        return tuple(pair for pair in pairs if pair not in covered)

    def _normalised(self, pair: str) -> str:
        optodes = parse_pair(pair)
        if optodes is None:
            raise ValueError(f"Montage: '{pair}' is not a pair; write it as S1_D3")
        source, detector = optodes
        if not 1 <= source <= len(self.sources) or not 1 <= detector <= len(self.detectors):
            raise ValueError(
                f"Montage: pair {pair} refers to an optode it has no position for "
                f"({len(self.sources)} sources, {len(self.detectors)} detectors)"
            )
        return pair_name(source, detector)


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
