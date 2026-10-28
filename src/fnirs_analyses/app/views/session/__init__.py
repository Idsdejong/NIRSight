"""The Session tab's view: the source and what it provides, the protocol and its editor, the
montage, the baseline rule and recording. A module per card: ``protocol`` (with the draft in
``draft``) and ``baseline`` (montage and baseline); the sidebar is here.

A file source is built now; M8.2 adds LSL streams, with their own sidebar and a montage picker.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from fnirs_analyses.app.protocol_files import ProtocolFile
from fnirs_analyses.app.views.common import Definition
from fnirs_analyses.app.views.formatting import seconds, values_text
from fnirs_analyses.app.views.session.baseline import (
    BaselineView,
    MontageView,
    baseline_view,
    montage_view,
)
from fnirs_analyses.app.views.session.draft import ProtocolDraft
from fnirs_analyses.app.views.session.protocol import ProtocolView, protocol_view
from fnirs_analyses.core.channels import pairs, wavelengths
from fnirs_analyses.session.factory import SourceSpec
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


@dataclass(frozen=True, slots=True)
class SessionView:
    """The Session tab."""

    title: str
    context: str
    source: SourceView
    protocol: ProtocolView
    montage: MontageView
    baseline: BaselineView
    recording: str


def session_view(
    snapshot: Snapshot,
    source: SourceSpec,
    protocols: Sequence[ProtocolFile],
    draft: ProtocolDraft | None,
    protocol_error: tuple[str, str] | None,
) -> SessionView:
    """Return the Session tab for ``snapshot``.

    ``source`` is the session's source, ``protocols`` the files the combo lists, ``draft`` the
    protocol being edited (None: no protocol) and ``protocol_error`` the label and text of the
    last failed file action (None when there is none).
    """
    return SessionView(
        title=TITLE,
        context=CONTEXT,
        source=SourceView("File", str(source.path), FILE_NOTE, _provides(snapshot)),
        protocol=protocol_view(snapshot, protocols, draft, protocol_error),
        montage=montage_view(snapshot.source),
        baseline=baseline_view(snapshot),
        recording="Not needed when replaying a file.",
    )


def _provides(snapshot: Snapshot) -> tuple[Definition, ...]:
    info = snapshot.source
    positions = "yes" if info.montage is not None else "no: Hb needs a montage (M8.2)"
    length = "live stream" if info.length_seconds is None else seconds(info.length_seconds)
    return (
        Definition("Channels", _channels(info)),
        Definition("Rate", f"{info.sfreq:.2f} Hz"),
        Definition("Length", length),
        Definition("Positions", positions),
        Definition("Triggers", _triggers(snapshot)),
    )


def _channels(info: SourceInfo) -> str:
    text = f"{len(info.channels)} · {len(pairs(info.channels))} pairs"
    nm = [f"{value:g}" for value in wavelengths(info.channels)]
    if not nm:
        return text
    listed = nm[0] if len(nm) == 1 else f"{', '.join(nm[:-1])} and {nm[-1]}"
    return f"{text} at {listed} nm"


def _triggers(snapshot: Snapshot) -> str:
    if snapshot.source.marker_source is None:
        return "no marker stream"
    if not snapshot.triggers:
        return "none yet"
    values = sorted({trigger.value for trigger in snapshot.triggers})
    return f"{len(snapshot.triggers)} so far, values {values_text(values)}"
