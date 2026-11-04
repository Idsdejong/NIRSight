"""Tests for classify/windows.py: the grid, window bounds, training labels and the marker at each
end."""

from __future__ import annotations

import numpy as np
import pytest

from fnirs_analyses.classify.model import NO_CLASS
from fnirs_analyses.classify.windows import (
    WindowSpec,
    expected_classes,
    first_end_from,
    first_index_from,
    grid_ends,
    label_margins,
    marker_in_force,
    window_bounds,
)
from fnirs_analyses.core.events import Marker
from tests.fnirs_analyses import helpers

# Translated markers: the values are names.
MARKERS = (
    Marker(0.0, "baseline"),
    Marker(20.0, "task"),
    Marker(30.0, "rest"),
    Marker(45.0, "task"),
)


@pytest.mark.parametrize(
    ("spec", "first_end"),
    [
        (WindowSpec(10.0, 1.0, 5.0), 30.5),
        (WindowSpec(10.0, 2.0, 5.0), 30.0),
        (WindowSpec(10.0, 0.5, 5.0), 30.25),
        (WindowSpec(10.0, 3.0, 5.0), 32.5),
        (WindowSpec(10.0, 1.0, 12.0), 30.5),
    ],
)
def test_the_first_end_puts_label_times_half_a_step_off_the_baseline_end(
    spec: WindowSpec, first_end: float
) -> None:
    found = spec.first_end(20.0)

    assert found == first_end
    steps = (found - spec.delay_seconds - 20.0) / spec.step_seconds
    assert steps % 1 == pytest.approx(0.5)
    assert found >= 20.0 + spec.window_seconds > found - spec.step_seconds


def test_the_first_end_is_exact_with_awkward_floats() -> None:
    for step in (0.1, 0.2, 0.3, 0.7, 1.1):
        spec = WindowSpec(10.0, step, 5.0)

        found = spec.first_end(19.968)

        assert found >= 19.968 + 10.0 > found - step


@pytest.mark.parametrize(
    "spec",
    [
        {"window_seconds": 0.0},
        {"step_seconds": -1.0},
        {"delay_seconds": -0.5},
        {"window_seconds": float("inf")},
    ],
)
def test_invalid_specs_are_refused(spec: dict[str, float]) -> None:
    with pytest.raises(ValueError):
        WindowSpec(**spec)


def test_spec_dict_round_trips() -> None:
    spec = WindowSpec(8.0, 0.5, 4.0)

    assert WindowSpec.from_dict(spec.to_dict()) == spec
    with pytest.raises(ValueError, match="unknown keys"):
        WindowSpec.from_dict({**spec.to_dict(), "extra": 1})


def test_grid_ends_stop_at_the_newest_time_inclusive() -> None:
    ends = grid_ends(30.0, 1.0, 0, 33.0)

    np.testing.assert_array_equal(ends, [30.0, 31.0, 32.0, 33.0])
    assert grid_ends(30.0, 1.0, 0, 29.99).size == 0


def test_grid_ends_start_at_the_given_index() -> None:
    np.testing.assert_array_equal(grid_ends(30.0, 1.0, 2, 34.5), [32.0, 33.0, 34.0])
    assert grid_ends(30.0, 1.0, 9, 34.5).size == 0


def test_grid_ends_are_the_exact_grid_expression() -> None:
    first, step = 29.968, 0.1

    ends = grid_ends(first, step, 3, 40.0)

    expected = [first + k * step for k in range(3, 3 + len(ends))]
    assert ends.tolist() == expected


@pytest.mark.parametrize(
    ("time", "index"), [(29.0, 0), (30.0, 0), (30.001, 1), (31.999, 2), (32.0, 2)]
)
def test_first_index_from(time: float, index: int) -> None:
    assert first_index_from(30.0, 1.0, time) == index
    assert first_end_from(30.0, 1.0, time) == 30.0 + index


def test_first_index_from_matches_the_grid_with_awkward_floats() -> None:
    first, step = 29.968, 0.1
    for k in range(200):
        end = first + k * step
        assert first_index_from(first, step, end) == k
        assert first_index_from(first, step, np.nextafter(end, np.inf)) == k + 1
        assert first_end_from(first, step, end) == end
        assert grid_ends(first, step, first_index_from(first, step, end), end).tolist() == [end]


def test_window_bounds_include_the_start_and_exclude_the_end() -> None:
    times = np.arange(0.0, 20.0, 0.5)

    starts, stops = window_bounds(times, np.array([10.0, 12.25]), 5.0)

    assert times[starts[0]] == 5.0
    assert times[stops[0] - 1] == 9.5
    assert times[starts[1]] == 7.5
    assert times[stops[1] - 1] == 12.0


def test_label_margins_are_the_distance_to_the_nearest_marker() -> None:
    ends = np.array([25.5, 30.0, 39.0, 60.0, 4.0])

    margins = label_margins(MARKERS, ends, 5.0)

    np.testing.assert_allclose(margins, [0.5, 5.0, 4.0, 10.0, 1.0])
    assert np.all(np.isinf(label_margins((), ends, 5.0)))


def test_marker_in_force() -> None:
    assert marker_in_force(MARKERS, -1.0) is None
    assert marker_in_force(MARKERS, 20.0) == Marker(20.0, "task")
    assert marker_in_force(MARKERS, 44.9) == Marker(30.0, "rest")
    assert marker_in_force((), 10.0) is None


def test_expected_classes_use_the_label_at_end_minus_delay() -> None:
    ends = np.array([10.0, 24.9, 25.0, 34.0, 35.0, 49.0, 50.0])

    classes = expected_classes(helpers.REST_VS_TASK, MARKERS, ends, 5.0)

    # 10 → 5 s: baseline (no class); 25 → 20 s: the task marker exactly at e − D counts.
    np.testing.assert_array_equal(classes, [NO_CLASS, NO_CLASS, 1, 1, 0, 0, 1])


def test_expected_classes_before_the_first_marker_or_without_markers() -> None:
    classes = helpers.REST_VS_TASK
    markers = (Marker(20.0, "task"),)

    np.testing.assert_array_equal(
        expected_classes(classes, markers, np.array([24.0, 26.0]), 5.0), [NO_CLASS, 1]
    )
    np.testing.assert_array_equal(expected_classes(classes, (), np.array([24.0]), 5.0), [NO_CLASS])
