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
from fnirs_analyses.classify.bundle import BundleInfo
from fnirs_analyses.classify.checks import ChannelUse, Check
from fnirs_analyses.classify.features import FeatureInput
from fnirs_analyses.classify.predictions import Predictions
from fnirs_analyses.classify.scoring import (
    UNCERTAIN_PROBABILITY,
    Behaviour,
    BlockScore,
    BlockScores,
    Scores,
    SecondScores,
    Switch,
    SwitchKind,
)
from fnirs_analyses.classify.tasks import NO_CLASS, Classes, Task, TaskClass
from fnirs_analyses.classify.windows import WindowSpec
from fnirs_analyses.core.baseline import BaselineWindow
from fnirs_analyses.core.channels import ChannelInfo
from fnirs_analyses.core.triggers import Trigger
from fnirs_analyses.processing.pipeline import TAPS, Tap
from fnirs_analyses.processing.presets import Preset
from fnirs_analyses.recorder import RecordingStatus
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.sources.base import SourceInfo
from fnirs_analyses.sources.file import Progress

__all__ = [
    "NO_CLASS",
    "TAPS",
    "UNCERTAIN_PROBABILITY",
    "BaselineQuality",
    "BaselineStatus",
    "Behaviour",
    "BlockScore",
    "BlockScores",
    "BundleInfo",
    "ChannelUse",
    "Check",
    "Classes",
    "ExpectedNow",
    "FeatureInput",
    "Flag",
    "Level",
    "Message",
    "ModelNow",
    "ModelState",
    "ModelStatus",
    "Predictions",
    "Preset",
    "Progress",
    "QualityMetrics",
    "QualityStatus",
    "QualityThresholds",
    "RecordingStatus",
    "RunState",
    "Scores",
    "SecondScores",
    "SessionSettings",
    "Snapshot",
    "SourceInfo",
    "StreamStatus",
    "Switch",
    "SwitchKind",
    "Tap",
    "TapView",
    "Task",
    "TaskClass",
    "WindowSpec",
]


class RunState(StrEnum):
    """Where the session is: waiting, running, stalled, seeking, paused, finished or failed."""

    WAITING = "waiting"  # no sample yet
    RUNNING = "running"
    STALLED = "stalled"  # live input idle after its first sample
    SEEKING = "seeking"  # a file replay catching up to a later position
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
    - ``idle_seconds``: time since the newest chunk arrived; None before the first sample.
    - ``clock_offset_seconds``: the data inlet's latest clock correction, or None.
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
    idle_seconds: float | None = None
    clock_offset_seconds: float | None = None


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


class ModelState(StrEnum):
    """Where the loaded model is: blocked, warming up, running, waiting or stopped."""

    BLOCKED = "blocked"  # a bundle check failed, or the model could not be built
    WARMING_UP = "warming up"  # no prediction yet
    # predictions began, then the baseline window became unknown: nothing is predicted until it
    # resolves; earlier predictions and scores stay
    WAITING = "waiting for the baseline"
    RUNNING = "running"
    STOPPED = "stopped"  # by StopModel; its predictions stay


@dataclass(frozen=True, slots=True)
class ModelNow:
    """The newest prediction.

    - ``predicted``: the class index; ``probability`` its probability.
    - ``since_seconds``: the end of the first prediction in the newest run of this class.
    - ``lag_seconds``: from the arrival of the sample that completed the window to the prediction;
      NaN when unknown.
    """

    end_seconds: float
    predicted: int
    probability: float
    since_seconds: float
    lag_seconds: float


@dataclass(frozen=True, slots=True)
class ExpectedNow:
    """The class the protocol expects at the newest end: the label at ``end − D``.

    ``expected`` is ``NO_CLASS`` when that label is in no class or there is none; ``trigger`` is
    the trigger in force at ``end − D``.
    """

    end_seconds: float
    expected: int
    trigger: Trigger | None


@dataclass(frozen=True, slots=True, eq=False)
class ModelStatus:
    """The loaded model, its checks and everything it predicted.

    - ``blocked_reason``: the first failed check (``"Baseline rule: …"``) or the build error.
    - ``channels``: the pairs the model reads, and those it fills in or keeps.
    - ``first_end_seconds``: the first window end (``WindowSpec.first_end``); None until the
      baseline window is known.
    - ``predictions``: read-only views of every prediction issued, also by earlier builds.
    - ``expected``: None while scoring is off or before any prediction.
    - ``scoring_off``: why there are no scores (no marker stream, no protocol, a protocol that
      can't score the task).
    - ``behaviour``: the share per class and the switches; None without predictions.
    """

    bundle: BundleInfo
    path: str
    state: ModelState
    blocked_reason: str | None
    checks: tuple[Check, ...]
    channels: ChannelUse
    first_end_seconds: float | None
    predictions: Predictions
    now: ModelNow | None
    expected: ExpectedNow | None
    scoring_off: str | None
    scores: Scores | None
    behaviour: Behaviour | None


@dataclass(frozen=True, slots=True, eq=False)
class Snapshot:
    """Everything the GUI shows, as of one step.

    - ``presets``: what ``SetViewPreset`` offers.
    - ``taps``: the available taps in ``TAPS`` order, ``"raw"`` first; a read-only mapping.
    - ``unavailable_taps``: why each missing tap is missing.
    - ``triggers``: in session s, in time order.
    - ``model``: the loaded model; None without a bundle.
    - ``messages``: the newest messages, oldest first.
    - ``recording``: active progress or the last recording error; None while off.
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
    model: ModelStatus | None
    messages: tuple[Message, ...]
    recording: RecordingStatus | None = None
