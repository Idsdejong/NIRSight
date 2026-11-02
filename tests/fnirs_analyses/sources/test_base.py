"""Tests for sources/base.py: chunks."""

from __future__ import annotations

import math

import numpy as np
import pytest

from fnirs_analyses.sources.base import Chunk


def test_an_empty_chunk() -> None:
    chunk = Chunk.empty(3)

    assert chunk.is_empty
    assert chunk.values.shape == (0, 3)
    assert chunk.marker_values.dtype.kind == "U"
    assert math.isnan(chunk.arrival_time)


def test_a_chunk_with_only_markers_is_not_empty() -> None:
    chunk = Chunk(np.empty(0), np.empty((0, 2)), np.array([1.0]), np.array([3]))

    assert not chunk.is_empty


@pytest.mark.parametrize(
    ("times", "values", "marker_times", "marker_values", "message"),
    [
        (np.zeros(3), np.zeros((2, 2)), np.empty(0), np.empty(0), "values"),
        (np.zeros(3), np.zeros(3), np.empty(0), np.empty(0), "values"),
        (np.zeros(0), np.zeros((0, 2)), np.zeros(2), np.zeros(1), "marker"),
    ],
    ids=["rows", "1-D values", "markers"],
)
def test_a_mismatched_shape_raises(
    times: np.ndarray,
    values: np.ndarray,
    marker_times: np.ndarray,
    marker_values: np.ndarray,
    message: str,
) -> None:
    with pytest.raises(ValueError, match=message):
        Chunk(times, values, marker_times, marker_values)
