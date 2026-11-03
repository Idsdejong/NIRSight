"""The montage map's layout: patches, projection seen from outside, the inverse move, flat and
collinear montages."""

from __future__ import annotations

import math

import numpy as np
import pytest

from fnirs_analyses.app.views.montage import PATCH_GAP_MM, montage_layout
from fnirs_analyses.core.montage import Montage


def _grid(x: float) -> tuple[list[tuple[float, float, float]], ...]:
    """Return a 2×2 grid of sources and detectors on the side of a head at ``x``: a vertical
    plane ``x = const`` (y anterior, z superior), so the patch's normal is ±x."""
    sources = [(x, 0.0, 0.0), (x, 30.0, 30.0)]
    detectors = [(x, 30.0, 0.0), (x, 0.0, 30.0)]
    return sources, detectors


def _two_patches() -> Montage:
    left_s, left_d = _grid(-70.0)
    right_s, right_d = _grid(70.0)
    pairs = ("S1_D1", "S1_D2", "S2_D1", "S2_D2", "S3_D3", "S3_D4", "S4_D3", "S4_D4")
    return Montage(tuple(left_s + right_s), tuple(left_d + right_d), pairs)


def test_patches_are_the_connected_groups_left_to_right() -> None:
    layout = montage_layout(_two_patches())

    assert len(layout.patches) == 2
    patch = {optode.name: optode.patch for optode in layout.optodes}
    assert {patch[name] for name in ("S1", "S2", "D1", "D2")} == {0}
    assert {patch[name] for name in ("S3", "S4", "D3", "D4")} == {1}
    left = max(o.point[0] for o in layout.optodes if o.patch == 0)
    right = min(o.point[0] for o in layout.optodes if o.patch == 1)
    assert right - left == pytest.approx(PATCH_GAP_MM)


def test_each_patch_is_seen_from_outside_with_superior_up() -> None:
    layout = montage_layout(_two_patches())
    left, right = layout.patches

    # Seen from the left, anterior (+y) is on the map's left; from the right, on its right.
    np.testing.assert_allclose(left.right, (0.0, -1.0, 0.0), atol=1e-9)
    np.testing.assert_allclose(right.right, (0.0, 1.0, 0.0), atol=1e-9)
    for patch in layout.patches:
        np.testing.assert_allclose(patch.up, (0.0, 0.0, 1.0), atol=1e-9)


def test_map_distances_are_the_planar_distances() -> None:
    montage = _two_patches()
    layout = montage_layout(montage)

    for segment, distance in zip(layout.segments, montage.distances_mm(montage.pairs), strict=True):
        drawn = math.dist(segment.source, segment.detector)
        assert drawn == pytest.approx(distance)


def test_a_move_on_the_map_maps_back_to_3d_keeping_the_depth() -> None:
    patch = montage_layout(_two_patches()).patches[1]
    position = (72.0, 10.0, 5.0)

    moved = patch.moved(position, 4.0, -3.0)

    before, after = patch.to_map(position), patch.to_map(moved)
    assert after == pytest.approx((before[0] + 4.0, before[1] - 3.0))
    assert moved[0] == pytest.approx(position[0])  # the depth along the patch's normal


def test_a_flat_layout_is_one_plane_seen_from_above() -> None:
    montage = Montage(
        ((0.0, 0.0, 0.0), (60.0, 0.0, 0.0)),
        ((30.0, 0.0, 0.0), (30.0, 30.0, 0.0)),
        ("S1_D1", "S2_D1", "S1_D2", "S2_D2"),
    )

    layout = montage_layout(montage)

    (patch,) = layout.patches
    np.testing.assert_allclose(patch.right, (1.0, 0.0, 0.0), atol=1e-9)
    np.testing.assert_allclose(patch.up, (0.0, 1.0, 0.0), atol=1e-9)
    points = {optode.name: optode.point for optode in layout.optodes}
    assert points["S2"][0] - points["S1"][0] == pytest.approx(60.0)
    assert points["D2"][1] - points["D1"][1] == pytest.approx(30.0)


def test_collinear_pairs_and_a_subset_of_pairs() -> None:
    montage = Montage(
        ((100.0, 0.0, 0.0), (200.0, 0.0, 0.0)),
        ((130.0, 0.0, 0.0), (230.0, 0.0, 0.0)),
        ("S1_D1", "S2_D2"),
    )

    layout = montage_layout(montage, ("S2_D2", "S9_D9"))

    assert [segment.pair for segment in layout.segments] == ["S2_D2"]
    assert [optode.name for optode in layout.optodes] == ["S2", "D2"]
    (segment,) = layout.segments
    assert segment.detector[0] - segment.source[0] == pytest.approx(30.0)
    assert len(montage_layout(montage).patches) == 2
