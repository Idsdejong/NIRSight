"""The Session tab's view: the source and what it provides, the protocol and its editor, the
montage, the baseline rule, the method settings and recording. A module per card:
``protocol`` (with the draft in ``draft``), ``montage``, ``baseline``, ``method_settings`` and
``recording``; the sidebar is here.

File and LSL sources share protocol and baseline controls; streams add discovery, montage files
and recording preferences through a frozen SessionInputs bundle.
"""

from __future__ import annotations

from dataclasses import dataclass

from fnirs_analyses.app.montage_files import MontageFile
from fnirs_analyses.app.protocol_files import ProtocolFile
from fnirs_analyses.app.views.common import Definition
from fnirs_analyses.app.views.formatting import seconds, values_text
from fnirs_analyses.app.views.session.baseline import (
    BaselineView,
    baseline_view,
)
from fnirs_analyses.app.views.session.draft import ProtocolDraft
from fnirs_analyses.app.views.session.method_settings import (
    MethodSettingsView,
    method_settings_view,
)
from fnirs_analyses.app.views.session.montage import MontageView, montage_view
from fnirs_analyses.app.views.session.protocol import ProtocolView, protocol_view
from fnirs_analyses.app.views.session.recording import RecordingView, recording_view
from fnirs_analyses.app.views.session.streams import (
    Discovery,
    MarkerMode,
    StreamChoice,
    StreamsView,
    streams_view,
)
from fnirs_analyses.core.channels import pairs, wavelengths
from fnirs_analyses.session.factory import FileSpec, LslSpec, SourceSpec
from fnirs_analyses.session.snapshot import Snapshot, SourceInfo

TITLE = "Session"
CONTEXT = "Where the data comes from, and what the app is told about it"
FILE_NOTE = (
    "A .nirs or .snirf file, replayed at the speed set in the transport row. Opening a file starts "
    "a new session; the protocol, baseline rule, view preset and bundle carry over."
)


@dataclass(frozen=True, slots=True)
class SourceView:
    """The sidebar: the source kind, its path, a note and what the source provides."""

    kind: str
    path: str
    note: str
    provides: tuple[Definition, ...]
    marker_mode: MarkerMode = MarkerMode.SAME_HOST


@dataclass(frozen=True, slots=True)
class SessionInputs:
    """App inputs for Session, separate from the live engine snapshot."""

    source: SourceSpec
    protocols: tuple[ProtocolFile, ...] = ()
    draft: ProtocolDraft | None = None
    error: tuple[str, str] | None = None
    kind: str = "file"
    discovery: Discovery = Discovery()
    choice: StreamChoice = StreamChoice()
    montages: tuple[MontageFile, ...] = ()
    montage_error: str | None = None
    recording_root: str = "recordings"
    record_to: str | None = None


@dataclass(frozen=True, slots=True)
class SessionView:
    """The Session tab."""

    title: str
    context: str
    source: SourceView
    protocol: ProtocolView
    montage: MontageView
    baseline: BaselineView
    method_settings: MethodSettingsView
    recording: RecordingView
    streams: StreamsView | None


def session_view(
    snapshot: Snapshot,
    inputs: SessionInputs,
) -> SessionView:
    """Return the Session tab for ``snapshot``.

    ``inputs`` holds the source, file lists, protocol draft/errors, selected source kind,
    discovery results, stream choices, montage files and recording preferences.
    """
    source = inputs.source
    live = inputs.kind == "lsl"
    note = (
        "Choose a data stream and optional markers, then Connect. Connecting starts a new "
        "session. Freeze in the transport row holds the display while data keeps arriving."
        if live
        else FILE_NOTE
    )
    path = (
        source.label
        if live and isinstance(source, LslSpec)
        else source.path
        if not live and isinstance(source, FileSpec)
        else ""
    )
    return SessionView(
        title=TITLE,
        context=CONTEXT,
        source=SourceView(
            "LSL stream" if live else "File",
            path,
            note,
            _provides(snapshot),
            inputs.choice.marker_mode,
        ),
        protocol=protocol_view(snapshot, inputs.protocols, inputs.draft, inputs.error),
        montage=montage_view(snapshot, inputs.montages, inputs.montage_error),
        baseline=baseline_view(snapshot),
        method_settings=method_settings_view(snapshot),
        recording=recording_view(snapshot, inputs.kind, inputs.recording_root, inputs.record_to),
        streams=streams_view(inputs.discovery, inputs.choice, source) if live else None,
    )


def _provides(snapshot: Snapshot) -> tuple[Definition, ...]:
    info = snapshot.source
    positions = (
        "yes"
        if info.montage is not None
        else "none"
        if snapshot.settings.montage is None
        else f"none · montage {snapshot.settings.montage.name}"
    )
    length = "live stream" if info.length_seconds is None else seconds(info.length_seconds)
    return (
        Definition("Channels", _channels(info)),
        Definition("Rate", f"{info.sfreq:.2f} Hz"),
        Definition("Length", length),
        Definition("Positions", positions),
        Definition("Triggers", _triggers(snapshot)),
    )


def _channels(info: SourceInfo) -> str:
    if info.kind == "lsl":
        return f"{len(info.channels)} · names and wavelengths from the stream"
    text = f"{len(info.channels)} · {len(pairs(info.channels))} pairs"
    nm = [f"{value:g}" for value in wavelengths(info.channels)]
    if not nm:
        return text
    listed = nm[0] if len(nm) == 1 else f"{', '.join(nm[:-1])} and {nm[-1]}"
    return f"{text} at {listed} nm"


def _triggers(snapshot: Snapshot) -> str:
    if snapshot.source.marker_source is None:
        return "no marker stream"
    if snapshot.source.kind == "lsl":
        return f"from marker stream {snapshot.source.marker_source}"
    if not snapshot.triggers:
        return "none yet"
    values = sorted({trigger.value for trigger in snapshot.triggers})
    return f"{len(snapshot.triggers)} so far, values {values_text(values)}"
