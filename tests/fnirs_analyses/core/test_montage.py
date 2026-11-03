"""Tests for core/montage.py: positions, distances, length units and edits as distances."""

from __future__ import annotations

import numpy as np
import pytest

from fnirs_analyses.core.montage import (
    End,
    Montage,
    default_end,
    millimetres_per,
    other_channels,
    patches,
    scaled,
    with_distance,
)


def montage() -> Montage:
    return Montage(
        sources=((0.0, 0.0, 0.0), (100.0, 0.0, 0.0)),
        detectors=((30.0, 0.0, 0.0), (100.0, 30.0, 40.0)),
        pairs=("S1_D1", "S2_D2", "S1_D2"),
    )


def test_distances_from_known_positions() -> None:
    distances = montage().distances_mm(["S2_D2", "S1_D1", "S1_D2"])

    np.testing.assert_allclose(distances, [50.0, 30.0, np.hypot(100.0, 50.0)])
    assert montage().distances_mm([]).shape == (0,)


def test_an_uncovered_pair_raises_and_is_named() -> None:
    with pytest.raises(ValueError, match="positions for S2_D1, aux"):
        montage().distances_mm(["S1_D1", "S2_D1", "aux"])


def test_pairs_are_normalised_and_positions_become_float_tuples() -> None:
    result = Montage([[0, 0, 0]], [np.array([1, 2, 2])], ["s01-d01"])

    assert result.pairs == ("S1_D1",)
    assert result.detectors == ((1.0, 2.0, 2.0),)
    assert result.distances_mm(["S1_D1"]) == pytest.approx([3.0])


@pytest.mark.parametrize(
    ("sources", "detectors", "pairs", "message"),
    [
        (((0, 0, 0),), ((1, 0, 0),), ("aux",), "'aux' is not a pair"),
        (((0, 0, 0),), ((1, 0, 0),), ("S2_D1",), "pair S2_D1 refers to an optode"),
        (((0, 0, 0),), ((1, 0, 0),), ("S1_D3",), "pair S1_D3 refers to an optode"),
        (((0, 0),), ((1, 0, 0),), ("S1_D1",), "source 1 has 2 coordinates"),
    ],
    ids=["not a pair", "no source", "no detector", "2-D position"],
)
def test_an_invalid_montage_raises(
    sources: tuple, detectors: tuple, pairs: tuple, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        Montage(sources, detectors, pairs)


@pytest.mark.parametrize(("unit", "factor"), [("mm", 1.0), ("cm", 10.0), (" M ", 1000.0)])
def test_millimetres_per(unit: str, factor: float) -> None:
    assert millimetres_per(unit) == factor


def test_an_unknown_unit_lists_the_known_ones() -> None:
    with pytest.raises(ValueError, match="Unknown length unit 'inch'; use one of mm, cm, m"):
        millimetres_per("inch")


# editing as distances (M12.8)

# Two patches: S1–D1–S2–D2 in a line 30 mm apart (D1 shared by S1 and S2), and S3–D3 far away.
EDITED = Montage(
    sources=((0.0, 0.0, 0.0), (60.0, 0.0, 0.0), (300.0, 0.0, 0.0)),
    detectors=((30.0, 0.0, 0.0), (90.0, 0.0, 0.0), (300.0, 40.0, 0.0)),
    pairs=("S1_D1", "S2_D1", "S2_D2", "S3_D3"),
)


def test_patches_are_the_connected_groups_of_optodes() -> None:
    assert patches(EDITED) == (("S1", "S2", "D1", "D2"), ("S3", "D3"))
    assert patches(EDITED, ("S1_D1", "S3_D3")) == (("S1", "D1"), ("S3", "D3"))


def test_a_move_gives_the_exact_distance_and_its_knock_on() -> None:
    moved = with_distance(EDITED, "S1_D1", 35.0, End.DETECTOR)

    distances = moved.distances_mm(moved.pairs)
    assert distances[0] == pytest.approx(35.0)
    assert distances[1] == pytest.approx(25.0)  # D1 moved 5 mm towards S2
    assert distances[2:].tolist() == pytest.approx([30.0, 40.0])
    assert moved.sources == EDITED.sources
    assert other_channels(EDITED, "S1_D1", End.DETECTOR) == ("S2_D1",)


def test_the_source_end_moves_along_the_line_from_the_detector() -> None:
    moved = with_distance(EDITED, "S3_D3", 10.0, End.SOURCE)

    assert moved.sources[2] == pytest.approx((300.0, 30.0, 0.0))
    assert moved.detectors == EDITED.detectors


def test_the_default_end_is_the_one_with_fewer_other_channels() -> None:
    assert default_end(EDITED, "S1_D1") is End.SOURCE  # S1 has none, D1 has S2_D1
    assert default_end(EDITED, "S2_D2") is End.DETECTOR
    assert default_end(EDITED, "S3_D3") is End.DETECTOR  # a tie


def test_scaling_sets_each_patchs_median_about_its_centroid() -> None:
    scaled_montage = scaled(EDITED, 33.0)

    first = scaled_montage.distances_mm(("S1_D1", "S2_D1", "S2_D2"))
    assert np.median(first) == pytest.approx(33.0)
    assert scaled_montage.distances_mm(("S3_D3",)).tolist() == pytest.approx([33.0])
    centroid = np.mean([*scaled_montage.sources[:2], *scaled_montage.detectors[:2]], axis=0)
    assert centroid == pytest.approx((45.0, 0.0, 0.0))


def test_impossible_edits_are_refused() -> None:
    with pytest.raises(ValueError, match="no positions for S1_D2"):
        with_distance(EDITED, "S1_D2", 30.0, End.DETECTOR)
    with pytest.raises(ValueError, match="must be > 0"):
        with_distance(EDITED, "S1_D1", 0.0, End.DETECTOR)
    with pytest.raises(ValueError, match="must be > 0"):
        scaled(EDITED, -1.0)
