"""Tests for core/protocol.py: entries, groups, lookups and the JSON file."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from fnirs_analyses.core.json_files import read_json
from fnirs_analyses.core.protocol import (
    Group,
    Protocol,
    Role,
    TriggerEntry,
    load_protocol,
    save_protocol,
)
from tests.fnirs_analyses.helpers import REPO_ROOT

FINGER_TAPPING = REPO_ROOT / "protocols" / "finger_tapping_2025.json"


def small_protocol() -> Protocol:
    return Protocol(
        name="small",
        entries=(
            TriggerEntry(1, "start", Role.BASELINE, 20.0),
            TriggerEntry(2, "rest", Role.REST),
            TriggerEntry(3, "task A", Role.TASK, 10.0),
            TriggerEntry(4, "task B", Role.TASK, 10.0),
        ),
        groups=(Group("tasks", (3, 4)),),
    )


def test_the_dataset_protocol_round_trips() -> None:
    data = read_json(FINGER_TAPPING)

    assert Protocol.from_dict(data).to_dict() == data


def test_the_dataset_protocol_lookups() -> None:
    protocol = load_protocol(FINGER_TAPPING)

    assert protocol.display(3) == "3 · thumb"
    assert protocol.display(9) == "9"
    assert protocol.values_for("tapping") == (3, 4, 5, 6, 7)
    assert protocol.values_for("rest") == (2,)
    assert protocol.values_with_role(Role.BASELINE) == (1,)
    assert protocol.values_with_role(Role.TASK) == (3, 4, 5, 6, 7)
    assert protocol.entry(8) == TriggerEntry(8, "final rest", Role.IGNORE, 20.0)
    assert protocol.entry(9) is None


def test_save_then_load_gives_an_equal_protocol(tmp_path: Path) -> None:
    path = tmp_path / "small.json"

    save_protocol(small_protocol(), path)

    assert load_protocol(path) == small_protocol()


def test_a_missing_duration_is_left_out_of_the_dict() -> None:
    triggers = small_protocol().to_dict()["triggers"]

    assert triggers[1] == {"value": 2, "name": "rest", "role": "rest"}
    assert triggers[0]["duration_seconds"] == 20.0


def test_groups_accept_lists() -> None:
    assert Group("tasks", [3, 4]) == Group("tasks", (3, 4))


def test_values_for_an_unknown_name_lists_the_known_names() -> None:
    with pytest.raises(ValueError, match="known: start, rest, task A, task B, tasks"):
        small_protocol().values_for("task C")


@pytest.mark.parametrize(
    ("entries", "groups", "message"),
    [
        (
            [TriggerEntry(1, "a", Role.REST), TriggerEntry(1, "b", Role.TASK)],
            [],
            "value 1 has two entries",
        ),
        (
            [TriggerEntry(1, "a", Role.REST), TriggerEntry(2, "a", Role.TASK)],
            [],
            "name 'a' is used twice",
        ),
        ([TriggerEntry(1, "a", Role.REST)], [Group("a", (1,))], "name 'a' is used twice"),
        ([TriggerEntry(1, "a", Role.REST)], [Group("g", (1, 2))], "group 'g' has value 2"),
    ],
    ids=["duplicate value", "duplicate name", "group named like an entry", "group value"],
)
def test_an_invalid_protocol_raises(
    entries: list[TriggerEntry], groups: list[Group], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        Protocol("p", tuple(entries), tuple(groups))


@pytest.mark.parametrize(
    ("make", "message"),
    [
        (lambda: TriggerEntry(1, " ", Role.REST), "empty name"),
        (lambda: TriggerEntry(1, "a", Role.REST, 0.0), "duration 0.0 s"),
        (lambda: Group("", (1,)), "empty name"),
        (lambda: Protocol("", ()), "empty name"),
    ],
    ids=["entry name", "duration", "group name", "protocol name"],
)
def test_empty_names_and_bad_durations_raise(make: Callable[[], object], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        make()


def test_an_unknown_role_lists_the_valid_ones() -> None:
    data = small_protocol().to_dict()
    data["triggers"][0]["role"] = "warm-up"

    with pytest.raises(ValueError, match="role 'warm-up'; use one of baseline, rest, task, ignore"):
        Protocol.from_dict(data)


def test_unknown_entry_fields_are_rejected() -> None:
    data = small_protocol().to_dict()
    data["triggers"][0]["duration_s"] = 20

    with pytest.raises(ValueError, match=r"unknown fields \['duration_s'\]"):
        Protocol.from_dict(data)


def test_a_missing_entry_field_is_named() -> None:
    data = small_protocol().to_dict()
    del data["triggers"][0]["role"]

    with pytest.raises(ValueError, match="missing role"):
        Protocol.from_dict(data)


def test_version_2_is_rejected_and_the_path_is_named(tmp_path: Path) -> None:
    path = tmp_path / "future.json"
    path.write_text(
        '{"format": "fnirs-analyses/protocol", "version": 2, "name": "x", "triggers": []}',
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="future.json: .*version 2 is not supported"):
        load_protocol(path)
