"""Tests for core/montage.py: positions, distances and the JSON file."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.core.montage import Montage, load_montage, millimetres_per, save_montage


def montage() -> Montage:
    return Montage(
        name="two pairs",
        sources=((0.0, 0.0, 0.0), (100.0, 0.0, 0.0)),
        detectors=((30.0, 0.0, 0.0), (100.0, 30.0, 40.0)),
        pairs=("S1_D1", "S2_D2", "S1_D2"),
    )


def test_distances_from_known_positions() -> None:
    distances = montage().distances_mm(["S2_D2", "S1_D1", "S1_D2"])

    np.testing.assert_allclose(distances, [50.0, 30.0, np.hypot(100.0, 50.0)])
    assert montage().distances_mm([]).shape == (0,)


def test_an_uncovered_pair_raises_and_is_named() -> None:
    with pytest.raises(ValueError, match="no positions for S2_D1, aux"):
        montage().distances_mm(["S1_D1", "S2_D1", "aux"])


def test_pairs_are_normalised_and_positions_become_float_tuples() -> None:
    result = Montage("m", [[0, 0, 0]], [np.array([1, 2, 2])], ["s01-d01"])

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
        Montage("m", sources, detectors, pairs)


def test_save_then_load_gives_an_equal_montage(tmp_path: Path) -> None:
    path = tmp_path / "montage.json"

    save_montage(montage(), path)

    assert load_montage(path) == montage()


def test_a_montage_file_in_another_unit_is_rejected(tmp_path: Path) -> None:
    data = montage().to_dict()
    data["units"] = "cm"

    with pytest.raises(ValueError, match="in mm; got units 'cm'"):
        Montage.from_dict(data)


@pytest.mark.parametrize(("unit", "factor"), [("mm", 1.0), ("cm", 10.0), (" M ", 1000.0)])
def test_millimetres_per(unit: str, factor: float) -> None:
    assert millimetres_per(unit) == factor


def test_an_unknown_unit_lists_the_known_ones() -> None:
    with pytest.raises(ValueError, match="Unknown length unit 'inch'; use one of mm, cm, m"):
        millimetres_per("inch")
