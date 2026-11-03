"""Tests for core/events.py: the marker log, the one block rule and the marker map."""

from __future__ import annotations

import numpy as np
import pytest

from fnirs_analyses.core.events import (
    Block,
    Marker,
    MarkerEntry,
    MarkerLog,
    MarkerMap,
    Role,
    blocks,
    conditions,
    onsets,
)

MARKERS = MarkerMap(
    (
        MarkerEntry("1", "start", Role.BASELINE),
        MarkerEntry("2", "rest", Role.REST),
        MarkerEntry("3", "thumb", Role.TASK),
    )
)


def test_the_log_keeps_time_order_and_arrival_order_for_equal_times() -> None:
    log = MarkerLog()
    log.add([5.0, 1.0], ["b", "a"])
    log.add(np.array([1.0, 3.0]), np.array(["c", "d"]))

    assert log.markers == (
        Marker(1.0, "a"),
        Marker(1.0, "c"),
        Marker(3.0, "d"),
        Marker(5.0, "b"),
    )
    assert len(log) == 4


def test_the_log_returns_the_same_tuple_until_a_change() -> None:
    log = MarkerLog([Marker(1.0, "1")])
    first = log.markers

    assert log.markers is first
    log.add([2.0], ["2"])
    assert log.markers is not first


def test_the_log_refuses_mismatched_lengths() -> None:
    with pytest.raises(ValueError, match="2 times and 1 values"):
        MarkerLog().add([1.0, 2.0], ["1"])


def test_a_block_lasts_until_the_next_strictly_later_marker() -> None:
    markers = (Marker(0.0, "1"), Marker(20.0, "3"), Marker(20.0, "99"), Marker(30.0, "2"))

    assert blocks(markers, 45.0) == (
        Block(0.0, 20.0, "1"),
        Block(20.0, 30.0, "3"),
        Block(20.0, 30.0, "99"),
        Block(30.0, 45.0, "2"),
    )


def test_the_last_block_stays_open_without_an_end() -> None:
    assert blocks((Marker(0.0, "1"), Marker(2.0, "2")), None) == (
        Block(0.0, 2.0, "1"),
        Block(2.0, None, "2"),
    )
    assert blocks((), None) == ()


def test_unmapped_values_still_end_blocks() -> None:
    markers = (Marker(0.0, "3"), Marker(4.0, "unknown"), Marker(10.0, "2"))
    task = [b for b in blocks(markers, 12.0) if MARKERS.role(b.value) is Role.TASK]

    assert task == [Block(0.0, 4.0, "3")]


def test_the_map_names_values_and_shows_raw_values_when_unmapped() -> None:
    assert MARKERS.name("3") == "thumb"
    assert MARKERS.name("rest") == "rest"
    assert MARKERS.role("2") is Role.REST
    assert MARKERS.role("9") is None
    assert MARKERS.display("3") == "3 · thumb"
    assert MARKERS.display("9") == "9"
    assert MARKERS.values_with_role(Role.TASK) == ("3",)


def test_translate_keeps_times_and_replaces_values_by_names() -> None:
    markers = (Marker(0.0, "1"), Marker(5.0, "3"), Marker(5.0, "x"))

    assert MARKERS.translate(markers) == (
        Marker(0.0, "start"),
        Marker(5.0, "thumb"),
        Marker(5.0, "x"),
    )
    assert MARKERS.names() == {"1": "start", "2": "rest", "3": "thumb"}


def test_the_dict_round_trips() -> None:
    data = MARKERS.to_dict()

    assert data == {
        "1": {"name": "start", "role": "baseline"},
        "2": {"name": "rest", "role": "rest"},
        "3": {"name": "thumb", "role": "task"},
    }
    assert MarkerMap.from_dict(data) == MARKERS
    assert MarkerMap.from_dict({}) == MarkerMap()


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"1": {"name": "a"}}, "missing role"),
        ({"1": {"name": "a", "role": "task", "duration": 3}}, "unknown keys"),
        ({"1": {"name": "a", "role": "group"}}, "role 'group'"),
        ({"1": {"name": " ", "role": "task"}}, "empty name"),
        ([], "must be an object"),
    ],
)
def test_invalid_dicts_are_refused(data: object, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        MarkerMap.from_dict(data)


def test_a_value_has_one_entry() -> None:
    with pytest.raises(ValueError, match="Marker 1 has two entries"):
        MarkerMap((MarkerEntry("1", "a", Role.TASK), MarkerEntry("1", "b", Role.REST)))


def test_conditions_are_task_values_in_map_order_then_unmapped_values_seen() -> None:
    markers = (Marker(0.0, "1"), Marker(5.0, "x"), Marker(9.0, "12"), Marker(12.0, "4"))

    assert conditions(MARKERS, markers) == ("3", "4", "12", "x")
    assert conditions(MARKERS, (), (Role.TASK, Role.REST)) == ("2", "3")


def test_onsets_are_the_times_of_one_value() -> None:
    markers = (Marker(1.0, "3"), Marker(2.0, "2"), Marker(4.0, "3"))

    assert onsets(markers, "3") == (1.0, 4.0)
