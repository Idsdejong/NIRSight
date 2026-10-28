"""Tests for core/history.py: the append-only sample store."""

from __future__ import annotations

import numpy as np
import pytest

from fnirs_analyses.core.history import History, as_chunk


def rows(start: int, stop: int, n_channels: int = 2) -> tuple[np.ndarray, np.ndarray]:
    """Return times ``start..stop-1`` (s) and values equal to the row number in every column."""
    times = np.arange(start, stop, dtype=float)
    return times, np.repeat(times[:, None], n_channels, axis=1)


def test_appended_chunks_equal_the_concatenated_input(rng: np.random.Generator) -> None:
    history = History(3, capacity=4)
    times = np.cumsum(rng.uniform(0.1, 1.0, size=50))
    values = rng.standard_normal((50, 3))

    for start, stop in [(0, 1), (1, 7), (7, 7), (7, 50)]:
        history.append(times[start:stop], values[start:stop])

    assert len(history) == 50
    np.testing.assert_array_equal(history.times, times)
    np.testing.assert_array_equal(history.values, values)
    assert history.last_time == times[-1]


def test_a_view_taken_before_growth_is_unchanged_after_it() -> None:
    history = History(2, capacity=4)
    history.append(*rows(0, 3))
    times_before, values_before = history.times, history.values

    history.append(*rows(3, 100))

    np.testing.assert_array_equal(times_before, [0.0, 1.0, 2.0])
    np.testing.assert_array_equal(values_before, [[0.0, 0.0], [1.0, 1.0], [2.0, 2.0]])
    np.testing.assert_array_equal(history.times[:3], times_before)
    assert len(history.times) == 100


def test_views_are_read_only() -> None:
    history = History(2)
    history.append(*rows(0, 5))
    times, values = history.slice(0.0, 3.0)

    for view in [history.times, history.values, times, values]:
        with pytest.raises(ValueError, match="read-only"):
            view[0] = 99.0


def test_slice_is_half_open() -> None:
    history = History(2)
    history.append(*rows(0, 10))

    times, values = history.slice(2.0, 5.0)

    np.testing.assert_array_equal(times, [2.0, 3.0, 4.0])
    np.testing.assert_array_equal(values[:, 0], [2.0, 3.0, 4.0])
    assert len(history.slice(2.5, 2.7)[0]) == 0
    assert len(history.slice(5.0, 2.0)[0]) == 0


@pytest.mark.parametrize(
    ("time", "index"), [(-1.0, 0), (0.0, 0), (2.0, 2), (2.5, 3), (9.0, 9), (9.5, 10)]
)
def test_index_at_counts_the_samples_before_a_time(time: float, index: int) -> None:
    history = History(2)
    history.append(*rows(0, 10))

    assert history.index_at(time) == index


def test_an_empty_history() -> None:
    history = History(2)

    history.append(np.empty(0), np.empty((0, 2)))

    assert len(history) == 0
    assert history.last_time is None
    assert history.times.shape == (0,)
    assert history.values.shape == (0, 2)
    assert history.index_at(1.0) == 0


@pytest.mark.parametrize(
    ("times", "values"),
    [
        (np.arange(3.0), np.zeros((3, 3))),
        (np.arange(3.0), np.zeros((2, 2))),
        (np.arange(3.0), np.zeros(3)),
        (np.zeros((3, 1)), np.zeros((3, 2))),
    ],
    ids=["channels", "rows", "1-D values", "2-D times"],
)
def test_a_wrong_shape_raises(times: np.ndarray, values: np.ndarray) -> None:
    history = History(2)

    with pytest.raises(ValueError, match="expected times"):
        history.append(times, values)


def test_times_that_do_not_increase_raise() -> None:
    history = History(2)
    history.append(*rows(10, 13))

    with pytest.raises(ValueError, match=r"got 12\.0 after 12\.0"):
        history.append(*rows(12, 14))
    with pytest.raises(ValueError, match=r"got 21\.0 after 21\.0"):
        history.append(np.array([20.0, 21.0, 21.0]), np.zeros((3, 2)))
    with pytest.raises(ValueError, match="finite"):
        history.append(np.array([20.0, np.nan]), np.zeros((2, 2)))
    assert len(history) == 3


def test_a_rejected_chunk_after_valid_ones_leaves_the_history_unchanged() -> None:
    history = History(2)
    history.append(*rows(0, 3))

    with pytest.raises(ValueError, match="increase"):
        history.append(np.array([3.0, 2.5]), np.zeros((2, 2)))

    np.testing.assert_array_equal(history.times, [0.0, 1.0, 2.0])


def test_the_input_arrays_are_unchanged_and_not_kept() -> None:
    history = History(2)
    times, values = rows(0, 5)
    times_before, values_before = times.copy(), values.copy()

    history.append(times, values)
    times[0] = 99.0
    values[0] = 99.0

    np.testing.assert_array_equal(history.times, times_before)
    np.testing.assert_array_equal(history.values, values_before)


# ---------------------------------------------------------------------------
# as_chunk
# ---------------------------------------------------------------------------


def test_as_chunk_returns_float64_arrays() -> None:
    times, values = as_chunk([0, 1], [[1, 2], [3, 4]], 2, None, "Test.push")

    assert times.dtype == np.float64
    assert values.dtype == np.float64
    np.testing.assert_array_equal(values, [[1.0, 2.0], [3.0, 4.0]])


def test_as_chunk_accepts_any_first_time_and_an_empty_chunk() -> None:
    as_chunk(np.array([-5.0]), np.zeros((1, 2)), 2, None, "Test.push")
    times, values = as_chunk(np.empty(0), np.empty((0, 2)), 2, 3.0, "Test.push")

    assert times.shape == (0,)
    assert values.shape == (0, 2)


@pytest.mark.parametrize(
    ("times", "values", "last_time", "hint", "message"),
    [
        (
            [0.0, 1.0],
            np.zeros((2, 3)),
            None,
            "",
            r"^Test.push: expected times \(k,\) and values \(k, 2\); got \(2,\) and \(2, 3\)$",
        ),
        (
            [0.0, np.nan],
            np.zeros((2, 2)),
            None,
            "",
            "^Test.push: times must be finite; the chunk holds NaN or inf$",
        ),
        (
            [1.0, 1.0],
            np.zeros((2, 2)),
            None,
            "",
            "^Test.push: times must increase; got 1.0 after 1.0$",
        ),
        (
            [2.0],
            np.zeros((1, 2)),
            2.0,
            "Build a new one",
            "^Test.push: times must increase; got 2.0 after 2.0. Build a new one$",
        ),
    ],
    ids=["shape", "not finite", "within the chunk", "after the last time, with a hint"],
)
def test_as_chunk_messages(
    times: list[float], values: np.ndarray, last_time: float | None, hint: str, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        as_chunk(np.array(times), values, 2, last_time, "Test.push", hint)
