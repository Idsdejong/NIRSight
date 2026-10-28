"""Commands: what the GUI asks the engine to do. ``Session.step()`` applies them on its thread.

A command a session can't carry out (a placeholder preset, a pause on a stream) never raises: it
becomes a warning message in the snapshot.

To add a command: a frozen dataclass here, a member of ``Command``, and a ``case`` in
``Session._apply()``.
"""

from __future__ import annotations

from dataclasses import dataclass

from fnirs_analyses.core.baseline import BaselineRule
from fnirs_analyses.core.protocol import Protocol
from fnirs_analyses.processing.presets import Preset
from fnirs_analyses.sources.file import MAX_SPEED

__all__ = [
    "MAX_SPEED",
    "Command",
    "Pause",
    "Resume",
    "SetBaselineRule",
    "SetProtocol",
    "SetSpeed",
    "SetViewPreset",
]


@dataclass(frozen=True, slots=True)
class SetProtocol:
    """Use ``protocol`` for trigger names and roles; None shows raw values."""

    protocol: Protocol | None


@dataclass(frozen=True, slots=True)
class SetBaselineRule:
    """Use ``rule`` for the baseline; a different window recomputes the history."""

    rule: BaselineRule


@dataclass(frozen=True, slots=True)
class SetViewPreset:
    """Process the views with ``preset``; recomputes the history."""

    preset: Preset


@dataclass(frozen=True, slots=True)
class Pause:
    """Pause a file replay."""


@dataclass(frozen=True, slots=True)
class Resume:
    """Resume a paused file replay."""


@dataclass(frozen=True, slots=True)
class SetSpeed:
    """Replay a file at ``speed`` × real time: a factor > 0, or ``MAX_SPEED``."""

    speed: float

    def __post_init__(self) -> None:
        if not self.speed > 0:
            raise ValueError(f"SetSpeed: speed must be > 0 or MAX_SPEED; got {self.speed}")


Command = SetProtocol | SetBaselineRule | SetViewPreset | Pause | Resume | SetSpeed
