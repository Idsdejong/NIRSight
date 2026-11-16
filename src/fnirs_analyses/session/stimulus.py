"""The stimulus screen's files and outlet, for the app: a dataset's run designs
(``stimulus.json``), the log of a run, and the trigger outlet.

``app/`` imports only ``core`` and ``session``, so this is its door to the outlet in ``sources``,
as ``session/factory.py`` is to ``LslStream``. The app only reads ``stimulus.json``; the dataset
tool writes it and it is edited by hand.

A run's log goes to ``<dataset>/sourcedata/nirsight/`` beside the capture, as
``<recording>_stimulus_<UTC>.json`` (``stimulus_<UTC>.json`` without a capture); it is written at
Start and again when the run ends.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

from fnirs_analyses.core.json_files import header, read_json, write_json
from fnirs_analyses.core.stimulus import RunDesign, Step, StimulusConfig, onsets
from fnirs_analyses.sources.trigger_outlet import TriggerOutlet

__all__ = [
    "LOG_FORMAT",
    "STIMULUS_NAME",
    "LogState",
    "RunLog",
    "SentTrigger",
    "TriggerOutlet",
    "load_designs",
    "log_path",
    "save_designs",
    "write_log",
]

STIMULUS_NAME = "stimulus.json"
LOG_FORMAT, LOG_VERSION = "fnirs-analyses/stimulus-log", 1
LOG_FOLDER = Path("sourcedata") / "nirsight"
_RECORDING_SUFFIX = "_nirs"


def load_designs(dataset: str | os.PathLike[str]) -> StimulusConfig:
    """Return the dataset's ``stimulus.json``; an empty config when there is none. Raise
    ``ValueError`` naming the file when it isn't valid."""
    path = Path(dataset) / STIMULUS_NAME
    if not path.is_file():
        return StimulusConfig()
    try:
        return StimulusConfig.from_dict(read_json(path))
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error


def save_designs(dataset: str | os.PathLike[str], config: StimulusConfig) -> Path:
    """Write ``stimulus.json`` through a temporary file, so a failed write leaves the old one;
    return it."""
    path = Path(dataset) / STIMULUS_NAME
    _write_atomic(path, config.to_dict())
    return path


class LogState(StrEnum):
    """How far a run got: still running, completed, or aborted (Esc, Stop or the window closed)."""

    RUNNING = "running"
    COMPLETED = "completed"
    ABORTED = "aborted"


@dataclass(frozen=True, slots=True)
class SentTrigger:
    """A trigger sent: when, in s from the run's start on the monotonic clock, and its LSL time
    stamp in s."""

    offset_seconds: float
    lsl_time: float


@dataclass(frozen=True, slots=True)
class RunLog:
    """What a run showed and sent: the design, the draw (seed, run, runs in the session), the
    trigger stream, the UTC start, the capture's file name (None without one), the state, the
    steps drawn and the triggers sent so far, in step order."""

    design: RunDesign
    seed: int
    run: int
    runs_in_session: int
    trigger_stream: str
    started: datetime
    capture: str | None
    state: LogState
    steps: tuple[Step, ...]
    sent: tuple[SentTrigger, ...] = ()

    def to_dict(self) -> dict[str, object]:
        """Return the log's JSON content: per step its value, whether it is a cue, its planned
        onset and, once sent, the sent offset and LSL time (None before)."""
        planned = onsets(self.steps)
        rows = []
        for index, step in enumerate(self.steps):
            sent = self.sent[index] if index < len(self.sent) else None
            rows.append(
                {
                    "value": step.value,
                    "cue": step.cue,
                    "seconds": step.seconds,
                    "planned_onset_seconds": planned[index],
                    "sent_offset_seconds": None if sent is None else sent.offset_seconds,
                    "lsl_time": None if sent is None else sent.lsl_time,
                }
            )
        return {
            **header(LOG_FORMAT, LOG_VERSION),
            "design": self.design.to_dict(),
            "seed": self.seed,
            "run": self.run,
            "runs_in_session": self.runs_in_session,
            "trigger_stream": self.trigger_stream,
            "started_utc": self.started.astimezone(UTC).isoformat(),
            "capture": self.capture,
            "state": str(self.state),
            "steps": rows,
        }


def log_path(
    dataset: str | os.PathLike[str],
    capture: str | os.PathLike[str] | None,
    started: datetime,
) -> Path:
    """Return where a run's log goes: ``sourcedata/nirsight/<recording>_stimulus_<UTC>.json``
    for a capture, ``stimulus_<UTC>.json`` without one; ``<UTC>`` is ``started`` as
    ``20261116T101500Z``."""
    stamp = started.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    name = f"stimulus_{stamp}.json"
    if capture is not None:
        stem = Path(capture).stem.removesuffix(_RECORDING_SUFFIX)
        name = f"{stem}_{name}"
    return Path(dataset) / LOG_FOLDER / name


def write_log(path: str | os.PathLike[str], log: RunLog) -> None:
    """Write ``log`` to ``path`` (its folder is made) through a temporary file, so a failed write
    leaves the previous one."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    _write_atomic(path, log.to_dict())


def _write_atomic(path: Path, data: dict[str, object]) -> None:
    temporary = path.with_name(path.name + ".tmp")
    write_json(temporary, data)
    os.replace(temporary, path)
