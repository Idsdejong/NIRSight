"""Tests for core/triggers.py: the time-ordered trigger log."""

from __future__ import annotations

import numpy as np
import pytest

from fnirs_analyses.core.triggers import Trigger, TriggerLog


def test_a_late_trigger_lands_in_time_order() -> None:
    log = TriggerLog()
    log.add([0.0, 30.0], [1, 3])

    log.add([20.0], [2])

    assert log.triggers == (Trigger(0.0, 1), Trigger(20.0, 2), Trigger(30.0, 3))
    assert log.last == Trigger(30.0, 3)
    assert len(log) == 3


def test_equal_times_keep_their_arrival_order() -> None:
    log = TriggerLog([Trigger(5.0, 4)])

    log.add([5.0, 5.0], [2, 3])

    assert [trigger.value for trigger in log.triggers] == [4, 2, 3]
    assert log.label_at(5.0) == 3


def test_add_takes_numpy_arrays_and_casts() -> None:
    log = TriggerLog()

    log.add(np.array([1.5]), np.array([3.0]))

    (trigger,) = log.triggers
    assert trigger == Trigger(1.5, 3)
    assert type(trigger.time) is float
    assert type(trigger.value) is int


def test_label_at() -> None:
    log = TriggerLog([Trigger(10.0, 1), Trigger(20.0, 2)])

    assert log.label_at(9.99) is None
    assert log.label_at(10.0) == 1
    assert log.label_at(19.99) == 1
    assert log.label_at(20.0) == 2
    assert log.label_at(1e9) == 2


def test_between_is_half_open() -> None:
    log = TriggerLog([Trigger(float(time), time) for time in range(5)])

    assert [trigger.value for trigger in log.between(1.0, 3.0)] == [1, 2]
    assert log.between(1.5, 1.7) == ()
    assert log.between(3.0, 1.0) == ()


def test_a_triggers_tuple_taken_earlier_is_unchanged_by_add() -> None:
    log = TriggerLog([Trigger(0.0, 1)])
    before = log.triggers

    log.add([-1.0], [9])

    assert before == (Trigger(0.0, 1),)
    assert log.triggers == (Trigger(-1.0, 9), Trigger(0.0, 1))
    assert log.triggers is log.triggers


def test_an_empty_log() -> None:
    log = TriggerLog()

    assert log.triggers == ()
    assert log.last is None
    assert log.label_at(0.0) is None


def test_inputs_of_different_lengths_raise() -> None:
    log = TriggerLog()

    with pytest.raises(ValueError, match="2 times and 1 values"):
        log.add([0.0, 1.0], [1])
    assert len(log) == 0
