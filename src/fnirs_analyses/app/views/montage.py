"""The montage map's pure layout and view: optodes and channels in 2D map mm, and what each channel
shows.

- Patches are the connected components of the source–detector graph of the pairs shown.
- Each patch is projected onto its own best-fit plane (PCA), seen from outside the head: the
  normal points away from the montage's centroid, and superior (+z) is up; a horizontal patch has
  anterior (+y) up instead. A patch whose optodes lie on a line, or a flat ``z = 0`` layout, is
  seen from above. Right on the map is then the plane's ``up × normal``.
- Patches sit left to right by their centroid's x, ``PATCH_GAP_MM`` apart, all at one scale.

Each patch keeps its plane's axes, so a move of (du, dv) on the map maps back to 3D
(``Patch.moved``), keeping the depth along the normal.
"""

from __future__ import annotations

import functools
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from fnirs_analyses.core.montage import Montage, Position, optode_names, patches, position

Point = tuple[float, float]

PATCH_GAP_MM = 25.0
_FLAT = 1e-6  # a singular value this small (relative to the largest) is no extent
_STEEP = 0.3  # a plane whose normal is this close to vertical uses anterior as up


@dataclass(frozen=True, slots=True)
class Patch:
    """A connected group of optodes on its own plane: its 3D centroid, the plane's right and up
    axes (unit vectors, in mm space), and where the centroid sits on the map."""

    centroid: Position
    right: Position
    up: Position
    offset: Point

    def to_map(self, position: Position) -> Point:
        """Return where ``position`` (mm) is drawn on the map."""
        relative = np.subtract(position, self.centroid)
        return (
            float(relative @ self.right) + self.offset[0],
            float(relative @ self.up) + self.offset[1],
        )

    def moved(self, position: Position, du: float, dv: float) -> Position:
        """Return ``position`` moved by ``(du, dv)`` map mm along the plane; its depth stays."""
        x, y, z = np.add(position, du * np.asarray(self.right) + dv * np.asarray(self.up))
        return float(x), float(y), float(z)


@dataclass(frozen=True, slots=True)
class MapOptode:
    """An optode on the map: ``"S1"`` or ``"D3"``, its point and its patch's index."""

    name: str
    point: Point
    patch: int

    @property
    def is_source(self) -> bool:
        """Return whether the optode is a source."""
        return self.name.startswith("S")


@dataclass(frozen=True, slots=True)
class MapSegment:
    """A channel on the map: its pair and the points of its source and detector."""

    pair: str
    source: Point
    detector: Point


@dataclass(frozen=True, slots=True)
class MontageLayout:
    """The optodes in pairs (sources, then detectors, by number), the channels in the order
    given, and the patches left to right."""

    optodes: tuple[MapOptode, ...]
    segments: tuple[MapSegment, ...]
    patches: tuple[Patch, ...]

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        """Return ``(left, bottom, right, top)`` in map mm around every optode."""
        xs = [optode.point[0] for optode in self.optodes]
        ys = [optode.point[1] for optode in self.optodes]
        return min(xs), min(ys), max(xs), max(ys)


@dataclass(frozen=True, slots=True)
class ChannelMark:
    """How the map draws a channel: its color, an outline (ROI), a highlight (the editor's
    knock-on channels), a label at its middle (``""`` for none) and its hover text."""

    pair: str
    color: str
    outlined: bool = False
    highlighted: bool = False
    label: str = ""
    tooltip: str = ""


@dataclass(frozen=True, slots=True)
class MapView:
    """A montage map: the layout and a mark per segment; ``empty`` says why there is no map
    (``""`` when there is one)."""

    layout: MontageLayout | None
    marks: tuple[ChannelMark, ...]
    empty: str = ""


@functools.lru_cache(maxsize=8)
def montage_layout(montage: Montage, pairs: tuple[str, ...] | None = None) -> MontageLayout:
    """Return the map layout of ``pairs`` (default: every pair of ``montage``) in that order;
    pairs the montage doesn't cover are left out."""
    shown = tuple(p for p in (montage.pairs if pairs is None else pairs) if p in montage.pairs)
    if not shown:
        return MontageLayout((), (), ())
    groups = [list(group) for group in patches(montage, shown)]
    names = sorted((name for group in groups for name in group), key=_order)
    positions = {name: position(montage, name) for name in names}
    everything = np.array(list(positions.values()))
    middle = everything.mean(axis=0)
    planes = [_plane(np.array([positions[n] for n in group]), middle) for group in groups]
    order = sorted(range(len(groups)), key=lambda index: planes[index][0][0])
    laid: list[Patch] = []
    patch_of: dict[str, int] = {}
    left = 0.0
    for placed, index in enumerate(order):
        centroid, right, up = planes[index]
        flat = Patch(centroid, right, up, (0.0, 0.0))
        points = [flat.to_map(positions[name]) for name in groups[index]]
        xs, ys = [x for x, _ in points], [y for _, y in points]
        offset = (left - min(xs), -(min(ys) + max(ys)) / 2)
        laid.append(Patch(centroid, right, up, offset))
        left += max(xs) - min(xs) + PATCH_GAP_MM
        patch_of.update(dict.fromkeys(groups[index], placed))
    points = {name: laid[patch_of[name]].to_map(positions[name]) for name in names}
    return MontageLayout(
        tuple(MapOptode(name, points[name], patch_of[name]) for name in names),
        tuple(MapSegment(pair, *(points[n] for n in optode_names(pair))) for pair in shown),
        tuple(laid),
    )


def _order(name: str) -> tuple[bool, int]:
    return name[0] != "S", int(name[1:])


def _plane(points: np.ndarray, middle: np.ndarray) -> tuple[Position, Position, Position]:
    """Return a patch's centroid and its plane's right and up axes, seen from outside."""
    centroid = points.mean(axis=0)
    _, singular, axes = np.linalg.svd(points - centroid)
    largest = max(float(singular[0]), 1.0)
    along = axes[0] if singular[0] > _FLAT * largest else None
    outward = centroid - middle
    if len(singular) > 1 and singular[1] > _FLAT * largest and len(points) > 2:
        normal = axes[2]
    else:  # a line or a point: seen from above (a vertical line from the front)
        normal = _across(along, (np.array([0.0, 0.0, 1.0]), np.array([0.0, 1.0, 0.0])))
    spread = float(np.linalg.norm(points - centroid, axis=1).max())
    if np.linalg.norm(outward) > _FLAT * max(spread, 1.0) and abs(normal @ outward) > _FLAT:
        normal = normal if normal @ outward > 0 else -normal
    elif normal[2] < 0 or (normal[2] == 0 and normal[1] < 0):
        normal = -normal
    up = _across(normal, (np.array([0.0, 0.0, 1.0]),), _STEEP)
    if up is None:
        up = _across(normal, (np.array([0.0, 1.0, 0.0]), np.array([1.0, 0.0, 0.0])))
    right = np.cross(up, normal)
    return _tuple(centroid), _tuple(right), _tuple(up)


def _across(
    axis: np.ndarray | None, candidates: Sequence[np.ndarray], least: float = _FLAT
) -> np.ndarray | None:
    """Return the first candidate's part across ``axis`` (a unit vector, or None for any), as a
    unit vector; None when every candidate lies along ``axis``."""
    for candidate in candidates:
        across = candidate if axis is None else candidate - (candidate @ axis) * axis
        length = float(np.linalg.norm(across))
        if length > least:
            return across / length
    return None


def _tuple(vector: np.ndarray) -> Position:
    x, y, z = (float(value) for value in vector)
    return x, y, z
