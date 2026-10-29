"""Protocol blocks shared by signal shading and response design matrices."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from fnirs_analyses.core.protocol import Protocol, Role
from fnirs_analyses.core.triggers import Trigger


@dataclass(frozen=True, slots=True)
class Block:
    """A block in trigger-clock seconds; None ends a block still running."""

    start: float
    end: float | None
    value: int


def protocol_blocks(
    triggers: Sequence[Trigger], protocol: Protocol, role: Role | None = None
) -> tuple[Block, ...]:
    """Return known triggers' blocks: duration wins, else the next strictly later trigger.

    Equal-time triggers share the same later boundary. Unknown values still end earlier blocks.
    Input triggers must be in time order, as supplied by the snapshot.
    """
    ends: dict[float, float | None] = {}
    later = None
    for trigger in reversed(triggers):
        if trigger.time not in ends:
            ends[trigger.time] = later
            later = trigger.time
    result = []
    for trigger in triggers:
        entry = protocol.entry(trigger.value)
        if entry is None or (role is not None and entry.role != role):
            continue
        end = (
            trigger.time + entry.duration_seconds
            if entry.duration_seconds is not None
            else ends[trigger.time]
        )
        result.append(Block(trigger.time, end, trigger.value))
    return tuple(result)
