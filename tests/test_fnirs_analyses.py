from __future__ import annotations

import numpy as np
import pytest

from fnirs_analyses.realtime.channels import resolve_channel
from fnirs_analyses.realtime.window import push_samples

CHANNEL_NAMES = ["S1_D1 760", "S1_D1 850", "S2_D1 760"]

# ---------------------------------------------------------------------------
# realtime.channels — resolve_channel
# ---------------------------------------------------------------------------


def test_resolve_channel_by_index() -> None:
    assert resolve_channel(2, CHANNEL_NAMES) == 2


def test_resolve_channel_by_name() -> None:
    assert resolve_channel("S1_D1 850", CHANNEL_NAMES) == 1


@pytest.mark.parametrize("channel", [3, -1, "S9_D9 760", "s1_d1 760"])
def test_resolve_channel_not_found_lists_available_names(channel: int | str) -> None:
    with pytest.raises(ValueError, match="Available channels") as excinfo:
        resolve_channel(channel, CHANNEL_NAMES)

    for name in CHANNEL_NAMES:
        assert name in str(excinfo.value)


# ---------------------------------------------------------------------------
# realtime.window — push_samples
# ---------------------------------------------------------------------------


def _empty_buffer(capacity: int) -> np.ndarray:
    return np.full((capacity, 2), np.nan)


def test_push_samples_appends_in_order_until_full() -> None:
    buffer, count = push_samples(_empty_buffer(5), 0, np.array([0.0, 0.1]), np.array([1.0, 2.0]))
    buffer, count = push_samples(buffer, count, np.array([0.2]), np.array([3.0]))

    assert count == 3
    np.testing.assert_array_equal(buffer[:count], [[0.0, 1.0], [0.1, 2.0], [0.2, 3.0]])


def test_push_samples_drops_oldest_when_full() -> None:
    buffer, count = push_samples(_empty_buffer(3), 0, np.arange(3.0), np.arange(3.0) * 10)
    buffer, count = push_samples(buffer, count, np.array([3.0, 4.0]), np.array([30.0, 40.0]))

    assert count == 3
    np.testing.assert_array_equal(buffer[:count, 0], [2.0, 3.0, 4.0])
    np.testing.assert_array_equal(buffer[:count, 1], [20.0, 30.0, 40.0])


def test_push_samples_chunk_larger_than_capacity_keeps_newest() -> None:
    buffer, count = push_samples(_empty_buffer(3), 0, np.arange(10.0), np.arange(10.0))

    assert count == 3
    np.testing.assert_array_equal(buffer[:count, 0], [7.0, 8.0, 9.0])


def test_push_samples_empty_chunk_keeps_contents() -> None:
    buffer, count = push_samples(_empty_buffer(3), 0, np.array([0.0]), np.array([1.0]))
    buffer, count = push_samples(buffer, count, np.empty(0), np.empty(0, dtype=np.float32))

    assert count == 1
    np.testing.assert_array_equal(buffer[:count], [[0.0, 1.0]])


def test_push_samples_does_not_modify_input() -> None:
    original, count = push_samples(_empty_buffer(3), 0, np.array([0.0]), np.array([1.0]))
    snapshot = original.copy()

    push_samples(original, count, np.arange(3.0), np.arange(3.0))

    np.testing.assert_array_equal(original, snapshot)
