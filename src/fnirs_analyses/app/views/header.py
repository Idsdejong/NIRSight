"""The header and the transport row: the source and protocol chips, the view preset, and the
replay's pause, speed, seek bar, position and state.

The seek bar's positions come from ``seek_seconds`` (a fraction of the bar), ``step_seconds`` (the
arrow keys) and ``seek_text`` (the preview while dragging).

A stream source has no transport yet (``transport`` None); M8 adds a stream transport view.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from fnirs_analyses.app.views.common import Status
from fnirs_analyses.app.views.formatting import seconds
from fnirs_analyses.session.commands import MAX_SPEED
from fnirs_analyses.session.snapshot import Preset, Progress, RunState, Snapshot, SourceInfo

SPEEDS: tuple[tuple[float, str], ...] = (
    (1.0, "1×"),
    (2.0, "2×"),
    (10.0, "10×"),
    (MAX_SPEED, "Max"),
)
BUILT_IN = "Built in"
SAVED = "Saved"
IN_USE = "In use"  # a view preset the session runs that the combo doesn't offer
SEEK_STEP_SECONDS = 10.0  # an arrow key on the seek bar


@dataclass(frozen=True, slots=True)
class PresetChoice:
    """An entry of the view preset combo, under a group heading (``"Built in"``, ``"Saved"``)."""

    group: str
    name: str
    preset: Preset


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

    - ``source_details``: ``"96 channels · 3.91 Hz · triggers from file"``.
    - ``protocol``: its name, or ``"none"``.
    - ``selected_preset``: index into ``presets`` of the view preset in use.
    - ``state``: ``"Playing · backlog 0.0 s"``, ``"Finished"``, ``"Failed: …"``, …; with
      ``state_status`` BAD when failed.
    """

    source_kind: str
    source_name: str
    source_details: str
    protocol: str
    presets: tuple[PresetChoice, ...]
    selected_preset: int
    transport: FileTransportView | StreamTransportView | None
    state: str
    state_status: Status | None


@dataclass(frozen=True, slots=True)
class StreamTransportView:
    """Live display controls and the latest acquisition and recording status."""

    frozen: bool
    state: str
    state_status: Status | None
    details: str
    details_status: Status | None = None


def recording_text(snapshot: Snapshot) -> str:
    """Return the live recording status for the transport row."""
    recording = snapshot.recording
    if recording is None:
        return "Not recording"
    if recording.error is not None:
        return f"Recording stopped: {recording.error}"
    duration = int(recording.seconds)
    return f"Recording {duration // 60:02d}:{duration % 60:02d}"


def header_view(
    snapshot: Snapshot,
    runner_error: str | None,
    frozen_at: float | None = None,
    saved: Sequence[Preset] = (),
) -> HeaderView:
    """Return the header for ``snapshot``; ``runner_error`` (the session thread died) wins over
    the stream's state. ``saved`` are the presets of the preset files, listed under "Saved"."""
    presets, selected = _presets(snapshot, saved)
    state, status = _state(snapshot, runner_error)
    protocol = snapshot.settings.protocol
    return HeaderView(
        source_kind=_KINDS.get(snapshot.source.kind, snapshot.source.kind),
        source_name=snapshot.source.name,
        source_details=_details(snapshot.source),
        protocol="none" if protocol is None else protocol.name,
        presets=presets,
        selected_preset=selected,
        transport=(
            _transport(snapshot)
            if snapshot.stream.progress is not None
            else _stream_transport(snapshot, state, status, frozen_at)
        ),
        state=state,
        state_status=status,
    )


_KINDS = {"file": "File", "lsl": "LSL"}


def _stream_transport(
    snapshot: Snapshot, state: str, status: Status | None, frozen_at: float | None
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
    recording = snapshot.recording
    recording_status = Status.BAD if recording is not None and recording.error is not None else None
    return StreamTransportView(
        frozen_at is not None, state, status, recording_text(snapshot), recording_status
    )


def _details(source: SourceInfo) -> str:
    if source.marker_source is None:
        triggers = "no marker stream"
    elif source.marker_source == "file":
        triggers = "triggers from file"
    else:
        triggers = f"triggers from marker stream {source.marker_source}"
    return f"{len(source.channels)} channels · {source.sfreq:.2f} Hz · {triggers}"


def _presets(snapshot: Snapshot, saved: Sequence[Preset]) -> tuple[tuple[PresetChoice, ...], int]:
    choices = [PresetChoice(BUILT_IN, preset.name, preset) for preset in snapshot.presets]
    choices += [PresetChoice(SAVED, preset.name, preset) for preset in saved]
    current = snapshot.settings.view_preset
    for index, choice in enumerate(choices):
        if choice.preset == current:
            return tuple(choices), index
    choices.append(PresetChoice(IN_USE, current.name, current))
    return tuple(choices), len(choices) - 1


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
