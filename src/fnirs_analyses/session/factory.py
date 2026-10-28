"""Building a session: a source spec in, a runner out, with the reader and the session wired.

``app/`` can't import formats or sources, so it describes a source as a spec and calls
``open_session``; the headless replay does the same. The runner comes back not started, so the
caller starts it (``with runner:`` or ``runner.start()``).

To add a source kind: a frozen spec dataclass, a member of ``SourceSpec``, and a ``case`` in
``open_session``.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from dataclasses import dataclass

from fnirs_analyses.core.recording import Recording
from fnirs_analyses.formats import read_recording
from fnirs_analyses.session.commands import LoadBundle
from fnirs_analyses.session.runner import SessionRunner
from fnirs_analyses.session.session import Session
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.sources.file import FileSource
from fnirs_analyses.sources.reader import SourceReader


@dataclass(frozen=True, slots=True)
class FileSpec:
    """A recording file to replay at ``speed`` × real time: a factor > 0, or ``MAX_SPEED``."""

    path: str
    speed: float = 1.0

    def __post_init__(self) -> None:
        object.__setattr__(self, "path", os.fspath(self.path))
        if not self.speed > 0:
            raise ValueError(f"FileSpec: speed must be > 0 or MAX_SPEED; got {self.speed}")


SourceSpec = FileSpec


def file_session(
    recording: Recording,
    settings: SessionSettings,
    *,
    speed: float = 1.0,
    bundle: str | os.PathLike[str] | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> SessionRunner:
    """Return a runner (not started) replaying ``recording`` at ``speed``, its reader started.

    ``bundle`` is loaded before the first step, so even a max-speed replay runs the model from
    the first sample. ``clock`` paces the replay, stamps arrivals and measures the model's lag.
    """
    source = FileSource(recording, speed=speed, clock=clock)
    reader = SourceReader(source, clock=clock)
    session = Session(reader, settings, transport=source, clock=clock)
    reader.start()
    runner = SessionRunner(session)
    if bundle is not None:
        runner.submit(LoadBundle(bundle))
    return runner


def open_session(
    source: SourceSpec,
    settings: SessionSettings,
    *,
    bundle: str | os.PathLike[str] | None = None,
) -> SessionRunner:
    """Return a runner (not started) for ``source``; see ``file_session``.

    Raise ``FileNotFoundError`` for a missing file, and pass on the reader's ``OSError`` or
    ``ValueError`` for a file it can't read.
    """
    match source:
        case FileSpec(path=path, speed=speed):
            if not os.path.isfile(path):
                raise FileNotFoundError(f"No file at {path}")
            return file_session(read_recording(path), settings, speed=speed, bundle=bundle)
        case _:
            raise ValueError(f"Unknown source {source!r}; add a case in open_session()")
