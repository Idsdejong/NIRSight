"""Snapshots: what the engine publishes after each step, frozen, for the GUI and headless runs.

A snapshot holds read-only views of the histories and frozen objects, never engine objects, so the
GUI thread can read it while the session thread goes on. The histories are append-only and a
recompute makes new ones, so the views keep their values.

``app/`` may import only ``core`` and ``session``, so this module re-exports (``__all__``) every
other type the snapshot's fields use.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

import numpy as np

from fnirs_analyses.analysis.quality import Flag, QualityMetrics, QualityThresholds
from fnirs_analyses.analysis.quality_tracker import BaselineQuality
from fnirs_analyses.core.baseline import BaselineWindow
from fnirs_analyses.core.channels import ChannelInfo
from fnirs_analyses.core.triggers import Trigger
from fnirs_analyses.processing.pipeline import TAPS, Tap
from fnirs_analyses.processing.presets import Preset
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.sources.base import SourceInfo
from fnirs_analyses.sources.file import Progress

__all__ = [
    "TAPS",
    "BaselineQuality",
    "BaselineStatus",
    "Flag",
    "Level",
    "Message",
    "Preset",
    "Progress",
    "QualityMetrics",
    "QualityStatus",
    "QualityThresholds",
    "RunState",
    "SessionSettings",
    "Snapshot",
    "SourceInfo",
    "StreamStatus",
    "Tap",
    "TapView",
]


class RunState(StrEnum):
    """Where the session is: waiting for a first sample, running, paused, finished or failed."""

    WAITING = "waiting"  # no sample yet
    RUNNING = "running"
    PAUSED = "paused"  # a file replay, paused
    FINISHED = "finished"  # the source is exhausted and every chunk processed
    FAILED = "failed"  # the feed stopped with an error


class Level(StrEnum):
    """How much a message matters."""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class Message:
    """An event in the session's log.

    - ``number``: from 1, counting over the session.
    - ``time_seconds``: the newest sample's session time when it was posted; None before any.
    """

    number: int
    level: Level
    text: str
    time_seconds: float | None


@dataclass(frozen=True, slots=True)
class StreamStatus:
    """How the input is doing.

    - ``newest_time``: the newest processed sample, in session s.
    - ``received_rate_hz``: from the sample times of the newest 10 s.
    - ``gaps``: steps between samples longer than 1.5 sample periods.
    - ``backlog_seconds``: the newest received sample minus the newest processed one, ≥ 0.
    - ``queue_length``: chunks received but not processed yet.
    - ``error``: why the feed stopped, e.g. ``"RuntimeError: device lost"``.
    - ``progress``: the replay position, for file replays only.
    """

    state: RunState
    n_samples: int
    newest_time: float | None
    received_rate_hz: float | None
    gaps: int
    backlog_seconds: float | None
    queue_length: int
    error: str | None
    progress: Progress | None


@dataclass(frozen=True, slots=True)
class BaselineStatus:
    """The baseline window, None while its bounds are unknown, and whether a processed sample has
    reached its end (``t ≥ end``)."""

    window: BaselineWindow | None
    complete: bool


@dataclass(frozen=True, slots=True, eq=False)
class TapView:
    """One tap's history: read-only ``times (n,)`` in session s and ``values (n, n_channels)``."""

    tap: Tap
    channels: tuple[ChannelInfo, ...]
    unit: str
    times: np.ndarray
    values: np.ndarray


@dataclass(frozen=True, slots=True)
class QualityStatus:
    """Quality: the frozen baseline flags, the "now" metrics, and why quality is unavailable.

    ``baseline`` is None while flags are pending or quality is unavailable. ``now`` is refreshed
    at most once per second of data.
    """

    baseline: BaselineQuality | None
    now: QualityMetrics | None
    unavailable: str | None


@dataclass(frozen=True, slots=True, eq=False)
class Snapshot:
    """Everything the GUI shows, as of one step.

    - ``presets``: what ``SetViewPreset`` offers.
    - ``taps``: the available taps in ``TAPS`` order, ``"raw"`` first; a read-only mapping.
    - ``unavailable_taps``: why each missing tap is missing.
    - ``triggers``: in session s, in time order.
    - ``messages``: the newest messages, oldest first.
    """

    source: SourceInfo
    settings: SessionSettings
    presets: tuple[Preset, ...]
    stream: StreamStatus
    baseline: BaselineStatus
    taps: Mapping[Tap, TapView]
    unavailable_taps: Mapping[Tap, str]
    triggers: tuple[Trigger, ...]
    quality: QualityStatus
    messages: tuple[Message, ...]
