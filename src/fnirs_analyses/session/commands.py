"""Commands: what the GUI asks the engine to do. ``Session.step()`` applies them on its thread.

A command a session can't carry out (a placeholder preset, a pause on a stream) never raises: it
becomes a warning message in the snapshot.

To add a command: a frozen dataclass here, a member of ``Command``, and a ``case`` in
``Session._apply()``.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass

from fnirs_analyses.core.baseline import BaselineRule
from fnirs_analyses.core.montage import Montage
from fnirs_analyses.core.protocol import Protocol
from fnirs_analyses.processing.base import check_participant_age, check_processing_sample_rate
from fnirs_analyses.processing.presets import Preset
from fnirs_analyses.sources.file import MAX_SPEED

__all__ = [
    "MAX_SPEED",
    "Command",
    "LoadBundle",
    "Pause",
    "Resume",
    "Seek",
    "SetBaselineRule",
    "SetProtocol",
    "SetSpeed",
    "SetViewPreset",
    "SetMontage",
    "SetParticipantAge",
    "SetProcessingSampleRate",
    "StartRecording",
    "StopRecording",
    "StopModel",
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
class SetMontage:
    """Use positions for a source without its own; recompute the view and model pipelines."""

    montage: Montage | None


@dataclass(frozen=True, slots=True)
class SetParticipantAge:
    """Use ``age_years`` for the DPF (None: unknown, as 0); recompute the view and model."""

    age_years: int | None

    def __post_init__(self) -> None:
        check_participant_age(self.age_years)


@dataclass(frozen=True, slots=True)
class SetProcessingSampleRate:
    """Count samples at ``rate_hz`` in the per-sample methods (None: the source's rate); recompute
    the view and model."""

    rate_hz: float | None

    def __post_init__(self) -> None:
        check_processing_sample_rate(self.rate_hz)


@dataclass(frozen=True, slots=True)
class StartRecording:
    """Record the whole history and future input in a new folder under root."""

    root: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "root", os.fspath(self.root))


@dataclass(frozen=True, slots=True)
class StopRecording:
    """Finish and close the current recording."""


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


@dataclass(frozen=True, slots=True)
class Seek:
    """Move a file replay forward to ``position_seconds`` (from its first sample), processing every
    sample up to it as fast as the bounded steps allow. A replay never goes back; a new session
    replays up to an earlier time."""

    position_seconds: float

    def __post_init__(self) -> None:
        if not (math.isfinite(self.position_seconds) and self.position_seconds >= 0):
            raise ValueError(
                f"Seek: position must be finite and ≥ 0 s; got {self.position_seconds}"
            )


@dataclass(frozen=True, slots=True)
class LoadBundle:
    """Load the bundle folder at ``path`` on the session thread and run it; replaces any model."""

    path: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "path", os.fspath(self.path))


@dataclass(frozen=True, slots=True)
class StopModel:
    """Stop predicting; the model's predictions and scores stay visible."""


Command = (
    SetProtocol
    | SetBaselineRule
    | SetViewPreset
    | SetMontage
    | SetParticipantAge
    | SetProcessingSampleRate
    | StartRecording
    | StopRecording
    | Pause
    | Resume
    | SetSpeed
    | Seek
    | LoadBundle
    | StopModel
)
