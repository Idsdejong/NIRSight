"""Tests for core/baseline.py: the rules and when they resolve."""

from __future__ import annotations

import pytest

from fnirs_analyses.core.baseline import (
    BaselineWindow,
    FirstSeconds,
    ProtocolBaseline,
    baseline_rule_from_dict,
    resolve,
)
from fnirs_analyses.core.protocol import Protocol, Role, TriggerEntry
from fnirs_analyses.core.triggers import Trigger

PROTOCOL = Protocol(
    name="p",
    entries=(
        TriggerEntry(1, "start", Role.BASELINE),
        TriggerEntry(2, "rest", Role.REST),
        TriggerEntry(3, "task A", Role.TASK),
    ),
)


@pytest.mark.parametrize(
    ("first_time", "window"),
    [(None, None), (0.0, BaselineWindow(0.0, 20.0)), (5.0, BaselineWindow(5.0, 25.0))],
)
def test_first_seconds(first_time: float | None, window: BaselineWindow | None) -> None:
    assert resolve(FirstSeconds(20.0), first_time, (), None) == window


def test_first_seconds_needs_a_positive_length() -> None:
    with pytest.raises(ValueError, match="length > 0 s"):
        FirstSeconds(0.0)


def test_protocol_baseline_without_a_protocol_never_resolves() -> None:
    triggers = (Trigger(0.0, 1), Trigger(20.0, 2))

    assert resolve(ProtocolBaseline(), 0.0, triggers, None) is None


def test_protocol_baseline_resolves_once_the_next_trigger_exists() -> None:
    assert resolve(ProtocolBaseline(), 0.0, (), PROTOCOL) is None
    assert resolve(ProtocolBaseline(), 0.0, (Trigger(2.0, 1),), PROTOCOL) is None

    window = resolve(ProtocolBaseline(), 0.0, (Trigger(2.0, 1), Trigger(22.0, 3)), PROTOCOL)

    assert window == BaselineWindow(2.0, 22.0)


def test_triggers_before_the_baseline_trigger_are_skipped() -> None:
    triggers = (Trigger(0.0, 2), Trigger(5.0, 1), Trigger(25.0, 2))

    assert resolve(ProtocolBaseline(), 0.0, triggers, PROTOCOL) == BaselineWindow(5.0, 25.0)


def test_a_trigger_at_the_same_time_is_not_the_next_one() -> None:
    triggers = (Trigger(2.0, 1), Trigger(2.0, 3))

    assert resolve(ProtocolBaseline(), 0.0, triggers, PROTOCOL) is None


def test_a_repeated_baseline_value_uses_the_first() -> None:
    triggers = (Trigger(0.0, 1), Trigger(20.0, 3), Trigger(300.0, 1), Trigger(330.0, 2))

    assert resolve(ProtocolBaseline(), 0.0, triggers, PROTOCOL) == BaselineWindow(0.0, 20.0)


def test_a_protocol_without_a_baseline_role_never_resolves() -> None:
    protocol = Protocol("p", (TriggerEntry(2, "rest", Role.REST),))

    assert resolve(ProtocolBaseline(), 0.0, (Trigger(0.0, 2), Trigger(9.0, 2)), protocol) is None


@pytest.mark.parametrize("rule", [FirstSeconds(12.5), ProtocolBaseline()])
def test_rules_round_trip(rule: FirstSeconds | ProtocolBaseline) -> None:
    assert baseline_rule_from_dict(rule.to_dict()) == rule


def test_an_unknown_kind_raises() -> None:
    with pytest.raises(ValueError, match="Unknown baseline rule kind 'last_seconds'"):
        baseline_rule_from_dict({"kind": "last_seconds"})


def test_describe() -> None:
    assert FirstSeconds(20.0).describe() == "first 20 s"
    assert FirstSeconds(12.5).describe() == "first 12.5 s"
    assert ProtocolBaseline().describe() == "protocol baseline"
    assert BaselineWindow(0.0, 20.0).describe() == "0.0–20.0 s"
