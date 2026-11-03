"""Montages: optode positions in mm and the source–detector pairs they cover.

A recording's montage comes from its dataset's BIDS optode files (``optodes.tsv`` with
``coordsystem.json``). Beer–Lambert needs its distances; maps need its positions. Readers convert
their length unit to mm with ``millimetres_per()``, so a ``Montage`` is always in mm.

Positions are edited as distances (M12.8): ``with_distance`` moves one end of a channel along
its line, ``scaled`` sizes each patch (``patches``: the connected groups of optodes) about its
centroid. Both return a new ``Montage``; an optode's other channels change with it.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import StrEnum

import numpy as np

from fnirs_analyses.core.channels import pair_name, parse_pair

Position = tuple[float, float, float]

MILLIMETRES_PER_UNIT = {"mm": 1.0, "cm": 10.0, "m": 1000.0}


class End(StrEnum):
    """The end of a channel that an edit moves."""

    SOURCE = "source"
    DETECTOR = "detector"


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


def optode_names(pair: str) -> tuple[str, str]:
    """Return a pair's optodes by name: ``"S1_D3"`` gives ``("S1", "D3")``."""
    optodes = parse_pair(pair)
    if optodes is None:
        raise ValueError(f"'{pair}' is not a pair; write it as S1_D3")
    return f"S{optodes[0]}", f"D{optodes[1]}"


def position(montage: Montage, name: str) -> Position:
    """Return the position of the optode ``"S1"`` or ``"D3"``."""
    number = int(name[1:])
    return (montage.sources if name[0] == "S" else montage.detectors)[number - 1]


def patches(montage: Montage, pairs: Sequence[str] | None = None) -> tuple[tuple[str, ...], ...]:
    """Return the connected groups of optodes (``"S1"``, ``"D3"``) of ``pairs`` (default: every
    pair), each sources first by number, the groups in the order of their first optode."""
    shown = montage.pairs if pairs is None else tuple(pairs)
    edges = [optode_names(pair) for pair in shown]
    names = sorted({name for edge in edges for name in edge}, key=_optode_order)
    parent = {name: name for name in names}

    def root(name: str) -> str:
        while parent[name] != name:
            parent[name] = parent[parent[name]]
            name = parent[name]
        return name

    for a, b in edges:
        parent[root(a)] = root(b)
    groups: dict[str, list[str]] = {}
    for name in names:
        groups.setdefault(root(name), []).append(name)
    return tuple(tuple(group) for group in groups.values())


def other_channels(montage: Montage, pair: str, end: End) -> tuple[str, ...]:
    """Return the montage's other pairs that share ``pair``'s ``end`` optode."""
    moved = optode_names(pair)[end is End.DETECTOR]
    return tuple(p for p in montage.pairs if p != pair and moved in optode_names(p))


def default_end(montage: Montage, pair: str) -> End:
    """Return the end of ``pair`` with fewer other channels, the detector on a tie."""
    sources = len(other_channels(montage, pair, End.SOURCE))
    detectors = len(other_channels(montage, pair, End.DETECTOR))
    return End.SOURCE if sources < detectors else End.DETECTOR


def with_distance(montage: Montage, pair: str, distance_mm: float, end: End) -> Montage:
    """Return ``montage`` with ``pair``'s ``end`` moved along the channel's line so the pair is
    ``distance_mm`` apart: ``q = p + d · (q − p) / |q − p|``. Raise ``ValueError`` for a pair
    the montage doesn't cover, a distance that isn't > 0, or optodes at one point."""
    if pair not in montage.pairs:
        raise ValueError(f"The montage has no positions for {pair}")
    if not (np.isfinite(distance_mm) and distance_mm > 0):
        raise ValueError(f"A distance must be > 0 mm; got {distance_mm:g}")
    source, detector = optode_names(pair)
    kept, moved = (source, detector) if end is End.DETECTOR else (detector, source)
    p = np.asarray(position(montage, kept))
    q = np.asarray(position(montage, moved))
    length = float(np.linalg.norm(q - p))
    if length == 0:
        raise ValueError(f"{pair}'s optodes are at one point; its line has no direction")
    return _moved(montage, {moved: tuple(float(x) for x in p + distance_mm * (q - p) / length)})


def scaled(montage: Montage, median_mm: float) -> Montage:
    """Return ``montage`` with each patch scaled about the centroid of its optodes so the median
    distance of its channels is ``median_mm``: ``x = c + s · (x − c)``."""
    if not (np.isfinite(median_mm) and median_mm > 0):
        raise ValueError(f"A distance must be > 0 mm; got {median_mm:g}")
    new: dict[str, Position] = {}
    for group in patches(montage):
        members = set(group)
        inside = [p for p in montage.pairs if optode_names(p)[0] in members]
        median = float(np.median(montage.distances_mm(inside)))
        if median == 0:
            raise ValueError("A patch's optodes are at one point; it can't be scaled")
        points = np.array([position(montage, name) for name in group])
        centre = points.mean(axis=0)
        for name, point in zip(group, points, strict=True):
            x, y, z = centre + median_mm / median * (point - centre)
            new[name] = (float(x), float(y), float(z))
    return _moved(montage, new)


def _moved(montage: Montage, new: dict[str, Position]) -> Montage:
    sources = tuple(new.get(f"S{k}", xyz) for k, xyz in enumerate(montage.sources, start=1))
    detectors = tuple(new.get(f"D{k}", xyz) for k, xyz in enumerate(montage.detectors, start=1))
    return replace(montage, sources=sources, detectors=detectors)


def _optode_order(name: str) -> tuple[bool, int]:
    return name[0] != "S", int(name[1:])
