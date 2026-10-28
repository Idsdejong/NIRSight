"""The Session tab's view: the source and what it provides, the protocol, the montage, the
baseline rule, recording, and restarting.

A file source is built now; M8.2 adds LSL streams, with their own sidebar and a montage picker.
The protocol choices are the files of the protocols folder, matched to the session's protocol by
value, so a file whose protocol the session already uses shows as selected.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from fnirs_analyses.app.protocol_files import ProtocolFile
from fnirs_analyses.app.views.common import (
    Align,
    Definition,
    Status,
    StatusLineView,
    TableCell,
    TableRow,
    TableView,
)
from fnirs_analyses.app.views.formatting import number, seconds
from fnirs_analyses.core.baseline import FirstSeconds, ProtocolBaseline, resolve
from fnirs_analyses.core.channels import pairs, wavelengths
from fnirs_analyses.core.protocol import Protocol, Role
from fnirs_analyses.session.factory import SourceSpec
from fnirs_analyses.session.snapshot import Snapshot, SourceInfo

TITLE = "Session"
CONTEXT = "Where the data comes from, and what the app is told about it"
DEFAULT_FIRST_SECONDS = 20.0
FILE_NOTE = (
    "A .nirs or .snirf file, replayed at the speed set in the transport row. Opening a file starts "
    "a new session; the protocol, baseline rule, view preset and bundle carry over."
)
PROTOCOL_NOTE = (
    "A group gives several task values one name, for contrasts and model classes. A protocol "
    "change relabels and rescores at once; under the protocol baseline rule it can also move the "
    "baseline."
)
NO_PROTOCOL_NOTE = (
    "Without a protocol, triggers show as raw values, the baseline can only be the first N s, and "
    "scoring is off."
)
BASELINE_NOTE = (
    "Sets the optical-density reference and the quality flags. A change recomputes the history "
    "now; a model trained with another rule is blocked."
)


class ChoiceKind(StrEnum):
    """What choosing an entry of the protocol combo does."""

    FILE = "file"  # read the file and use its protocol
    IN_USE = "in use"  # the session's protocol, found in no listed file: nothing
    NONE = "none"  # use no protocol
    OTHER = "other"  # pick another file


@dataclass(frozen=True, slots=True)
class ProtocolChoice:
    """An entry of the protocol combo; ``path`` is set for ``FILE``."""

    label: str
    kind: ChoiceKind
    path: str = ""


@dataclass(frozen=True, slots=True)
class SourceView:
    """The sidebar: the source kind, its path, a note and what the source provides."""

    kind: str
    path: str
    note: str
    provides: tuple[Definition, ...]


@dataclass(frozen=True, slots=True)
class ProtocolView:
    """The protocol card.

    - ``selected``: index into ``choices`` of the session's protocol.
    - ``error``: why the file chosen last can't be used; None when it could.
    - ``table``: the protocol's entries; None without a protocol.
    - ``unlabelled``: ``"Unlabelled values: none"``; ``""`` without a protocol.
    """

    choices: tuple[ProtocolChoice, ...]
    selected: int
    error: StatusLineView | None
    table: TableView | None
    unlabelled: str
    note: str


@dataclass(frozen=True, slots=True)
class MontageView:
    """The montage card: where the positions come from, and a note."""

    text: str
    note: str


class BaselineChoice(StrEnum):
    """Which baseline rule is in use."""

    PROTOCOL = "protocol"
    FIRST = "first"


@dataclass(frozen=True, slots=True)
class BaselineView:
    """The baseline card.

    - ``protocol_option``: ``"Protocol baseline trigger (1 · name): 0.0–20.0 s"``, or why it can't
      be used (then ``protocol_enabled`` is False).
    - ``first_seconds``: N of the first-N-s rule: the current one, or the default.
    """

    protocol_option: str
    protocol_enabled: bool
    first_seconds: float
    selected: BaselineChoice
    note: str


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
    restart_note: str


def session_view(
    snapshot: Snapshot,
    source: SourceSpec,
    protocols: Sequence[ProtocolFile],
    protocol_error: str | None,
) -> SessionView:
    """Return the Session tab for ``snapshot``.

    ``source`` is the session's source, ``protocols`` the files the combo lists, and
    ``protocol_error`` why the file chosen last can't be used (None when it could).
    """
    return SessionView(
        title=TITLE,
        context=CONTEXT,
        source=SourceView("File", str(source.path), FILE_NOTE, _provides(snapshot)),
        protocol=_protocol(snapshot, protocols, protocol_error),
        montage=_montage(snapshot.source),
        baseline=_baseline(snapshot),
        recording="Not needed when replaying a file.",
        restart_note="Replays this file from the start with the current settings.",
    )


# source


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
    return f"{len(snapshot.triggers)} so far, values {_values_text(values)}"


def _values_text(values: Sequence[int]) -> str:
    """Return sorted values as ``"1–8"`` when they run without a gap (three or more), else
    ``"1, 3, 9"``."""
    if len(values) >= 3 and values[-1] - values[0] == len(values) - 1:
        return f"{values[0]}–{values[-1]}"
    return ", ".join(str(value) for value in values)


# protocol


def _protocol(
    snapshot: Snapshot, protocols: Sequence[ProtocolFile], error: str | None
) -> ProtocolView:
    protocol = snapshot.settings.protocol
    error_line = None if error is None else StatusLineView(Status.BAD, "Not used", error)
    choices = [_file_choice(file) for file in protocols]
    selected = next(
        (
            index
            for index, file in enumerate(protocols)
            if protocol is not None and file.protocol == protocol
        ),
        None,
    )
    if protocol is not None and selected is None:
        selected = len(choices)
        choices.append(ProtocolChoice(f"{protocol.name} · in use", ChoiceKind.IN_USE))
    choices.append(ProtocolChoice("None", ChoiceKind.NONE))
    if protocol is None:
        selected = len(choices) - 1
    choices.append(ProtocolChoice("Other file…", ChoiceKind.OTHER))
    if protocol is None:
        return ProtocolView(tuple(choices), selected, error_line, None, "", NO_PROTOCOL_NOTE)
    return ProtocolView(
        choices=tuple(choices),
        selected=selected,
        error=error_line,
        table=_table(protocol),
        unlabelled=_unlabelled(snapshot, protocol),
        note=PROTOCOL_NOTE,
    )


def _file_choice(file: ProtocolFile) -> ProtocolChoice:
    where = f"{file.path.parent.name}/{file.path.name}"
    label = (
        f"{where} · can't be read" if file.protocol is None else f"{file.protocol.name} · {where}"
    )
    return ProtocolChoice(label, ChoiceKind.FILE, str(file.path))


_PROTOCOL_COLUMNS = (
    TableCell("Value"),
    TableCell("Name"),
    TableCell("Role"),
    TableCell("Duration (s)", Align.RIGHT),
    TableCell("Group"),
)


def _table(protocol: Protocol) -> TableView:
    rows = tuple(
        TableRow(
            (
                TableCell(str(entry.value), mono=True),
                TableCell(entry.name),
                TableCell(str(entry.role)),
                TableCell(number(entry.duration_seconds, "g"), Align.RIGHT),
                TableCell(
                    ", ".join(
                        group.name for group in protocol.groups if entry.value in group.values
                    )
                ),
            )
        )
        for entry in protocol.entries
    )
    return TableView(_PROTOCOL_COLUMNS, rows)


def _unlabelled(snapshot: Snapshot, protocol: Protocol) -> str:
    values = sorted(
        {trigger.value for trigger in snapshot.triggers if protocol.entry(trigger.value) is None}
    )
    listed = ", ".join(str(value) for value in values) if values else "none"
    return f"Unlabelled values: {listed}"


# montage and baseline


def _montage(info: SourceInfo) -> MontageView:
    if info.montage is not None:
        return MontageView(
            "From the file", "A montage file is only needed when the source has no positions."
        )
    return MontageView(
        "None: this source has no optode positions",
        "Hb and everything computed from it need positions. Montage files come in M8.2.",
    )


def _baseline(snapshot: Snapshot) -> BaselineView:
    rule = snapshot.settings.baseline_rule
    option, enabled = _protocol_option(snapshot)
    first = rule.seconds if isinstance(rule, FirstSeconds) else DEFAULT_FIRST_SECONDS
    selected = BaselineChoice.FIRST if isinstance(rule, FirstSeconds) else BaselineChoice.PROTOCOL
    return BaselineView(option, enabled, first, selected, BASELINE_NOTE)


def _protocol_option(snapshot: Snapshot) -> tuple[str, bool]:
    """Return the protocol rule's option text and whether it can be chosen."""
    option = "Protocol baseline trigger"
    protocol = snapshot.settings.protocol
    if protocol is None:
        return f"{option}: needs a protocol", False
    values = protocol.values_with_role(Role.BASELINE)
    if not values:
        return f"{option}: protocol {protocol.name} has no baseline trigger", False
    if snapshot.source.marker_source is None:
        return f"{option}: needs triggers, and this source has no marker stream", False
    start = next((trigger for trigger in snapshot.triggers if trigger.value in values), None)
    option += f" ({protocol.display(values[0] if start is None else start.value)})"
    window = resolve(ProtocolBaseline(), None, snapshot.triggers, protocol)
    if window is not None:
        return f"{option}: {window.describe()}", True
    if start is not None:
        return f"{option}: from {start.time:.1f} s to the next trigger", True
    return f"{option}: not found yet", True
