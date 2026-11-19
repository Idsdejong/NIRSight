"""Building a session: a source spec in, a runner out, with the reader and the session wired.

``app/`` can't import formats or sources, so it describes a source as a spec and calls
``open_session``; the headless replay does the same. The runner comes back not started, so the
caller starts it (``with runner:`` or ``runner.start()``).

A live stream is always captured into a dataset (``LslSpec.recording``): the capture goes to
``sourcedata/nirsight/`` until Stop finalizes it (``session.dataset.finish_capture``).

To add a source kind: a frozen spec dataclass, a member of ``SourceSpec``, and a ``case`` in
``open_session``.
"""

from __future__ import annotations

import math
import os
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from fnirs_analyses.classify.model import RecordingRef
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.formats.bids.paths import capture_path, parse_name
from fnirs_analyses.formats.bids.read import (
    read_age,
    read_bids_recording,
    read_montage,
    read_participant,
)
from fnirs_analyses.session.capture import Capture
from fnirs_analyses.session.commands import LoadModel
from fnirs_analyses.session.dataset import dataset_of, recording_ref
from fnirs_analyses.session.runner import SessionRunner
from fnirs_analyses.session.session import Session
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.sources.file import FileSource
from fnirs_analyses.sources.lsl import LslSource, LslStream, same_host_markers
from fnirs_analyses.sources.lsl import discover as discover_streams
from fnirs_analyses.sources.reader import SourceReader

__all__ = [
    "FileSpec",
    "LslSpec",
    "SourceSpec",
    "LslStream",
    "discover_streams",
    "same_host_markers",
    "file_session",
    "lsl_session",
    "open_capture",
    "open_session",
    "source_dataset",
]


@dataclass(frozen=True, slots=True)
class FileSpec:
    """A recording in a BIDS dataset to replay at ``speed`` × real time: a factor > 0, or
    ``MAX_SPEED``.

    The replay processes every sample up to ``start_seconds`` (from the first sample) fast, then
    goes on at ``speed``, or stays there when ``paused``.
    """

    path: str
    speed: float = 1.0
    start_seconds: float = 0.0
    paused: bool = False

    @property
    def label(self) -> str:
        """Return the file path for an opening error."""
        return self.path

    def __post_init__(self) -> None:
        object.__setattr__(self, "path", os.fspath(self.path))
        if not self.speed > 0:
            raise ValueError(f"FileSpec: speed must be > 0 or MAX_SPEED; got {self.speed}")
        if not (math.isfinite(self.start_seconds) and self.start_seconds >= 0):
            raise ValueError(
                f"FileSpec: start_seconds must be finite and ≥ 0; got {self.start_seconds}"
            )


@dataclass(frozen=True, slots=True)
class LslSpec:
    """A live data stream and optional markers, captured as ``recording``: a new recording's path
    in a dataset (``sub-01_task-motor_run-03_nirs.snirf``).

    ``age`` is used when the subject has no ``participants.tsv`` row. Positions come from the
    subject's optode files; without them they are set in Session once open (``SetPositions``).
    """

    stream: LslStream
    markers: LslStream | None
    recording: str
    age: int | None = None

    @property
    def label(self) -> str:
        """Return the stream and host for an opening error."""
        return f"LSL stream {self.stream.name} on host {self.stream.hostname}"

    def __post_init__(self) -> None:
        object.__setattr__(self, "recording", os.fspath(self.recording))


SourceSpec = FileSpec | LslSpec


def source_dataset(source: SourceSpec | None) -> Path | None:
    """Return the dataset of a recording or a live stream's capture, or None (a file in no
    dataset, or no source)."""
    match source:
        case FileSpec(path=path):
            return dataset_of(path)
        case LslSpec(recording=recording):
            return dataset_of(recording)
        case _:
            return None


def lsl_session(
    source: LslSource,
    settings: SessionSettings,
    *,
    model: str | os.PathLike[str] | None = None,
    capture: Capture | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> SessionRunner:
    """Return a runner (not started) for live input, with its reader started; ``capture``
    writes what arrives."""
    reader = SourceReader(source, clock=clock)
    session = Session(reader, settings, link=source, capture=capture, clock=clock)
    reader.start()
    runner = SessionRunner(session)
    if model is not None:
        runner.submit(LoadModel(model))
    return runner


def file_session(
    recording: Recording,
    settings: SessionSettings,
    *,
    speed: float = 1.0,
    model: str | os.PathLike[str] | None = None,
    start_seconds: float = 0.0,
    paused: bool = False,
    ref: RecordingRef | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> SessionRunner:
    """Return a runner (not started) replaying ``recording`` at ``speed``, its reader started.

    ``ref`` names the recording in its dataset, so a model never predicts over time it was
    trained on (``Session``); None for a recording in no dataset.

    ``model`` is loaded before the first step, so even a max-speed replay runs the model from
    the first sample. The replay first catches up to ``start_seconds`` (``FileSource.seek``),
    then plays on, or stays paused when ``paused``; both are set before the reader starts, so
    even at max speed nothing past the start comes out early. ``clock`` paces the replay, stamps
    arrivals and measures the model's lag.
    """
    source = FileSource(recording, speed=speed, clock=clock)
    if paused:
        source.pause()
    if start_seconds > 0:
        source.seek(start_seconds)
    reader = SourceReader(source, clock=clock)
    session = Session(reader, settings, transport=source, recording_ref=ref, clock=clock)
    reader.start()
    runner = SessionRunner(session)
    if model is not None:
        runner.submit(LoadModel(model))
    return runner


def open_session(
    source: SourceSpec,
    settings: SessionSettings,
    *,
    model: str | os.PathLike[str] | None = None,
) -> SessionRunner:
    """Return a runner (not started) for ``source``; see ``file_session``.

    A file is read with its BIDS files (``read_bids_recording``), which writes the ones it lacks
    first, and named by its dataset and BIDS entities (``recording_ref``). Raise
    ``FileNotFoundError`` for a missing file, and pass on the reader's ``OSError`` or
    ``ValueError`` for a file it can't read or one outside a dataset.

    A stream is captured (``open_capture``); raise ``FileExistsError`` when its recording or
    capture exists, and pass on the stream's and the capture writer's errors.
    """
    match source:
        case FileSpec(path=path, speed=speed, start_seconds=start, paused=paused):
            if not os.path.isfile(path):
                raise FileNotFoundError(f"No file at {path}")
            return file_session(
                read_bids_recording(path),
                settings,
                speed=speed,
                model=model,
                start_seconds=start,
                paused=paused,
                ref=recording_ref(path),
            )
        case LslSpec():
            source, capture = open_capture(source)
            return lsl_session(source, settings, model=model, capture=capture)
        case _:
            raise ValueError(f"Unknown source {source!r}; add a case in open_session()")


def open_capture(spec: LslSpec) -> tuple[LslSource, Capture]:
    """Open the stream of ``spec`` and its capture at ``capture_path(spec.recording)``.

    Positions come from the subject's optode files, else none; the age from the subject's
    ``participants.tsv`` row, else ``spec.age``. Raise ``FileExistsError`` when the
    recording or its capture exists; the capture writer refuses channels not named ``S#_D# nm``.
    """
    recording = Path(spec.recording).absolute()
    capture = capture_path(recording)
    for path in (recording, capture):
        if path.exists():
            raise FileExistsError(f"{path} exists; choose another run")
    source = LslSource.open(spec.stream, spec.markers)
    try:
        known = read_participant(recording) is not None
        source.info = replace(
            source.info,
            montage=read_montage(recording, source.info.channels),
            participant_age_years=read_age(recording) if known else spec.age,
        )
        return source, Capture(capture, source.info, parse_name(recording.name)[0]["sub"])
    except Exception:
        source.close()
        raise
