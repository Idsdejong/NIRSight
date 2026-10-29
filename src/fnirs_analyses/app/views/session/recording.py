"""Recording preferences and progress for the Session card."""

from __future__ import annotations

from dataclasses import dataclass

from fnirs_analyses.app.views.common import Status
from fnirs_analyses.session.snapshot import Snapshot

RECORDING_NOTE = (
    "Saves raw data and markers as SNIRF, plus the protocol, presets, bundles used "
    "and every prediction. Starting mid-session includes the whole session so far."
)


@dataclass(frozen=True, slots=True)
class RecordingView:
    """A recording checkbox, chosen root, current status and explanatory note."""

    offered: bool
    checked: bool
    folder: str
    text: str
    status: Status | None
    note: str
    can_choose: bool = True


def recording_view(
    snapshot: Snapshot, kind: str, root: str, record_to: str | None
) -> RecordingView:
    """Return live recording progress, or the choices used on the next connection."""
    if kind != "lsl":
        return RecordingView(False, False, root, "Not needed when replaying a file.", None, "")
    recording = snapshot.recording if snapshot.source.kind == "lsl" else None
    checked = record_to is not None if snapshot.source.kind != "lsl" else recording is not None
    text, status = "Not recording", None
    if recording is not None:
        checked = recording.error is None
        if recording.error:
            text, status = f"Recording stopped: {recording.error}", Status.BAD
        else:
            seconds = int(recording.seconds)
            samples = f"{recording.samples:,}".replace(",", " ")
            text = (
                f"{recording.folder} · {seconds // 60:02d}:{seconds % 60:02d} · {samples} samples"
            )
    return RecordingView(
        True,
        checked,
        root,
        text,
        status,
        RECORDING_NOTE,
        recording is None or recording.error is not None,
    )
