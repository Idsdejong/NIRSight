"""The header and the transport row: the source and markers chips, and the replay's pause,
speed, seek bar, position and state.

The seek bar's positions come from ``seek_seconds`` (a fraction of the bar), ``step_seconds`` (the
arrow keys) and ``seek_text`` (the preview while dragging).

A stream has the stream transport: freeze, Stop and Discard of its capture, and the capture's
progress.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePath

from fnirs_analyses.app.views.common import Status
from fnirs_analyses.app.views.formatting import seconds
from fnirs_analyses.session.commands import MAX_SPEED
from fnirs_analyses.session.snapshot import Progress, RunState, Snapshot, SourceInfo

SPEEDS: tuple[tuple[float, str], ...] = (
    (1.0, "1×"),
    (2.0, "2×"),
    (10.0, "10×"),
    (MAX_SPEED, "Max"),
)
SEEK_STEP_SECONDS = 10.0  # an arrow key on the seek bar


@dataclass(frozen=True, slots=True)
class FileTransportView:
    """A file replay's controls.

    - ``can_pause``: False once the replay has finished or failed.
    - ``speed_index``: into ``SPEEDS``; None for a speed not offered there.
    - ``fraction``: the position, 0–1; ``position``: ``"215.0 / 349.7 s"``.
    - ``seek_to``: the target of a running seek, as a fraction 0–1; None otherwise.
    """

    paused: bool
    can_pause: bool
    speed_index: int | None
    fraction: float
    position: str
    length_seconds: float
    seek_to: float | None = None


@dataclass(frozen=True, slots=True)
class HeaderView:
    """The header and transport row.

    - ``source_name``: the dataset and the recording (``"sport2 · sub-Sub1_task-Motor_run-01"``),
      or the stream's name.
    - ``source_details``: ``"96 channels · 3.91 Hz · markers from file"``.
    - ``markers``: how many values the marker map names (``"8 mapped"``), or ``"none"``.
    - ``state``: ``"Playing · backlog 0.0 s"``, ``"Finished"``, ``"Failed: …"``, …; with
      ``state_status`` BAD when failed.
    """

    source_kind: str
    source_name: str
    source_details: str
    markers: str
    transport: FileTransportView | StreamTransportView | None
    state: str
    state_status: Status | None


@dataclass(frozen=True, slots=True)
class StreamTransportView:
    """Live display controls, the acquisition state and the capture: ``details`` is its progress,
    and ``capturing`` whether Stop and Discard can still end it."""

    frozen: bool
    state: str
    state_status: Status | None
    details: str
    capturing: bool = True


def capture_text(snapshot: Snapshot, capturing: bool) -> str:
    """Return the capture's progress for the transport row: ``"Capturing 05:12 · 1 220 samples ·
    10 markers · sub-01_task-motor_run-03"``."""
    capture = snapshot.capture
    if not capturing or capture is None:
        return "Capture ended"
    duration = int(capture.seconds)
    samples = f"{capture.samples:,}".replace(",", " ")
    name = PurePath(capture.path).name.removesuffix("_nirs.snirf")
    return (
        f"Capturing {duration // 60:02d}:{duration % 60:02d} · {samples} samples · "
        f"{capture.markers} markers · {name}"
    )


def header_view(
    snapshot: Snapshot,
    runner_error: str | None,
    frozen_at: float | None = None,
    dataset: str | None = None,
    *,
    capturing: bool = True,
) -> HeaderView:
    """Return the header for ``snapshot``; ``runner_error`` (the session thread died) wins over
    the stream's state. ``dataset`` names the dataset a file recording is in; ``capturing`` says
    whether a stream's capture can still be stopped or discarded."""
    state, status = _state(snapshot, runner_error)
    mapped = len(snapshot.settings.markers.entries)
    name = snapshot.source.name
    if dataset is not None and snapshot.source.kind == "file":
        name = f"{dataset} · {name.removesuffix('_nirs.snirf')}"
    return HeaderView(
        source_kind=_KINDS.get(snapshot.source.kind, snapshot.source.kind),
        source_name=name,
        source_details=_details(snapshot.source),
        markers=f"{mapped} mapped" if mapped else "none",
        transport=(
            _transport(snapshot)
            if snapshot.stream.progress is not None
            else _stream_transport(snapshot, state, status, frozen_at, capturing)
        ),
        state=state,
        state_status=status,
    )


_KINDS = {"file": "File", "lsl": "LSL"}


def _stream_transport(
    snapshot: Snapshot,
    state: str,
    status: Status | None,
    frozen_at: float | None,
    capturing: bool,
) -> StreamTransportView:
    stream = snapshot.stream
    if stream.state is RunState.RUNNING and status is not Status.BAD:
        rate = "–" if stream.received_rate_hz is None else f"{stream.received_rate_hz:.2f}"
        offset = (
            "–"
            if stream.clock_offset_seconds is None
            else f"{stream.clock_offset_seconds * 1000:.1f} ms"
        )
        state = (
            f"Receiving · {rate} Hz · clock offset {offset} · "
            f"backlog {seconds(stream.backlog_seconds)}"
        )
    if frozen_at is not None:
        state = f"Frozen at {frozen_at:.1f} s · {state[0].lower()}{state[1:]}"
    return StreamTransportView(
        frozen_at is not None, state, status, capture_text(snapshot, capturing), capturing
    )


def _details(source: SourceInfo) -> str:
    if source.marker_source is None:
        markers = "no marker stream"
    elif source.marker_source == "file":
        markers = "markers from file"
    else:
        markers = f"markers from marker stream {source.marker_source}"
    return f"{len(source.channels)} channels · {source.sfreq:.2f} Hz · {markers}"


def _transport(snapshot: Snapshot) -> FileTransportView:
    progress: Progress = snapshot.stream.progress
    length = progress.length_seconds
    position = progress.position_seconds
    speeds = [speed for speed, _ in SPEEDS]
    seek_to = progress.seek_to_seconds
    return FileTransportView(
        paused=progress.paused,
        can_pause=snapshot.stream.state not in (RunState.FINISHED, RunState.FAILED),
        speed_index=speeds.index(progress.speed) if progress.speed in speeds else None,
        fraction=_fraction(position, length),
        position=f"{position:.1f} / {length:.1f} s",
        length_seconds=length,
        seek_to=None if seek_to is None else _fraction(seek_to, length),
    )


def _fraction(seconds: float, length: float) -> float:
    return min(max(seconds / length, 0.0), 1.0) if length > 0 else 0.0


def seek_seconds(transport: FileTransportView, fraction: float) -> float:
    """Return the position at ``fraction`` of the bar, clipped to the replay and rounded to
    0.1 s."""
    return round(min(max(fraction, 0.0), 1.0) * transport.length_seconds, 1)


def step_seconds(transport: FileTransportView, direction: int) -> float:
    """Return the position ``SEEK_STEP_SECONDS`` later (``direction`` 1) or earlier (−1),
    clipped to the replay."""
    position = transport.fraction * transport.length_seconds + direction * SEEK_STEP_SECONDS
    return round(min(max(position, 0.0), transport.length_seconds), 1)


def seek_text(transport: FileTransportView, fraction: float) -> str:
    """Return the preview of a seek to ``fraction``: ``"→ 120.0 / 349.7 s"``."""
    return f"→ {seek_seconds(transport, fraction):.1f} / {transport.length_seconds:.1f} s"


def _state(snapshot: Snapshot, runner_error: str | None) -> tuple[str, Status | None]:
    stream = snapshot.stream
    if runner_error is not None:
        return f"Failed: {runner_error}", Status.BAD
    backlog = f"backlog {seconds(stream.backlog_seconds)}"
    match stream.state:
        case RunState.FAILED:
            return f"Failed: {stream.error}", Status.BAD
        case RunState.WAITING:
            return "Waiting for data", None
        case RunState.STALLED:
            return f"No data for {seconds(stream.idle_seconds)}", Status.WARNING
        case RunState.FINISHED:
            return "Finished", None
        case RunState.SEEKING:
            target = seconds(stream.progress.seek_to_seconds)
            return f"Seeking to {target} · {backlog}", None
        case RunState.PAUSED:
            return f"Paused · {backlog}", None
        case _:
            running = "Playing" if stream.progress is not None else "Receiving"
            return f"{running} · {backlog}", None
