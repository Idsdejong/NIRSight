"""Protocol durations and later triggers define reusable blocks."""

from __future__ import annotations

from fnirs_analyses.core.blocks import Block, protocol_blocks
from fnirs_analyses.core.protocol import Protocol, Role, TriggerEntry
from fnirs_analyses.core.triggers import Trigger


def test_durations_roles_unknown_values_and_equal_times() -> None:
    protocol = Protocol(
        "blocks", (TriggerEntry(1, "A", Role.TASK, 8), TriggerEntry(2, "B", Role.REST))
    )
    triggers = (Trigger(0, 1), Trigger(2, 2), Trigger(2, 2), Trigger(5, 99), Trigger(9, 2))
    assert protocol_blocks(triggers, protocol) == (
        Block(0, 8, 1),
        Block(2, 5, 2),
        Block(2, 5, 2),
        Block(9, None, 2),
    )
    assert protocol_blocks(triggers, protocol, Role.TASK) == (Block(0, 8, 1),)
    assert protocol_blocks((), protocol) == ()
