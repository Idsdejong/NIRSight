"""Pure stream choices and the discovery table. Selecting a row never connects; Connect starts
a session that captures the stream into the new recording set below the table."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import StrEnum

from fnirs_analyses.app.views.common import Align, TableCell, TableRow, TableView
from fnirs_analyses.session.factory import LslSpec, LslStream, SourceSpec, same_host_markers

MARKER_NOTE = (
    "The Experiment tab's triggers are the stream this program sends, named in the dataset's "
    "stimulus.json; the default for a dataset with run designs. The same-host option picks an "
    "irregular stream on the data stream's host, preferring type Markers. Without markers, "
    "signals and predictions still run; the baseline-markers rule and scoring need markers."
)


class MarkerMode(StrEnum):
    """How a marker stream is chosen."""

    EXPERIMENT = "experiment"
    SAME_HOST = "same_host"
    PICK = "pick"
    NONE = "none"


@dataclass(frozen=True, slots=True)
class Discovery:
    """Discovery results and the state shown while the next search runs."""

    streams: tuple[LslStream, ...] = ()
    error: str | None = None
    searching: bool = False


@dataclass(frozen=True, slots=True)
class StreamChoice:
    """App-only choices: a data stream and a marker selection policy."""

    data: LslStream | None = None
    marker_mode: MarkerMode = MarkerMode.SAME_HOST
    marker: LslStream | None = None


CAPTURE_NOTE = (
    "Connect starts a new session and captures the stream into the recording below. Stop in the "
    "transport row finalizes it and opens it; Discard deletes it and keeps the run free."
)


@dataclass(frozen=True, slots=True)
class StreamsView:
    """The discovery context, stream table, and the deliberate Connect action: ``enabled`` once a
    data stream (and, in Pick mode, a marker stream) is chosen; the new recording's fields decide
    the rest."""

    context: str
    table: TableView
    enabled: bool
    discovering: bool


def default_choice(
    streams: Sequence[LslStream],
    source: SourceSpec | None,
    own: LslStream | None = None,
    mode: MarkerMode = MarkerMode.SAME_HOST,
) -> StreamChoice:
    """Choose the connected stream and its markers (``own``: the program's trigger stream, None
    when closed), else the first regular result with marker mode ``mode``."""
    if isinstance(source, LslSpec):
        automatic = same_host_markers(source.stream, streams)
        connected = (
            MarkerMode.NONE
            if source.markers is None
            else MarkerMode.EXPERIMENT
            if source.markers == own
            else MarkerMode.SAME_HOST
            if source.markers == automatic
            else MarkerMode.PICK
        )
        return StreamChoice(source.stream, connected, source.markers)
    return StreamChoice(next((s for s in streams if not s.irregular), None), mode)


def choose_row(choice: StreamChoice, streams: Sequence[LslStream], row: int) -> StreamChoice:
    """Choose regular data, or an irregular marker when Pick mode is active."""
    if not 0 <= row < len(streams):
        return choice
    stream = streams[row]
    if not stream.irregular:
        return replace(choice, data=stream)
    return replace(choice, marker=stream) if choice.marker_mode is MarkerMode.PICK else choice


def chosen_streams(
    choice: StreamChoice, streams: Sequence[LslStream], own: LslStream | None = None
) -> tuple[LslStream, LslStream | None] | None:
    """Return the data and marker streams to connect, or None; Pick mode requires an irregular
    marker selection, the Experiment tab's triggers an open trigger stream (``own``)."""
    if choice.data is None or choice.data.irregular:
        return None
    marker = None
    if choice.marker_mode is MarkerMode.EXPERIMENT:
        if own is None:
            return None
        marker = own
    elif choice.marker_mode is MarkerMode.SAME_HOST:
        marker = same_host_markers(choice.data, streams)
    elif choice.marker_mode is MarkerMode.PICK:
        marker = choice.marker
        if marker is None or not marker.irregular:
            return None
    return choice.data, marker


def streams_view(
    discovery: Discovery, choice: StreamChoice, own: LslStream | None = None
) -> StreamsView:
    """Format discovery and selections without opening a stream; ``own`` is the program's
    trigger stream, None when closed."""
    chosen = chosen_streams(choice, discovery.streams, own)
    context = (
        "Discovering…"
        if discovery.searching
        else discovery.error or f"{len(discovery.streams)} found on the network"
    )
    rows = []
    for stream in discovery.streams:
        used = "–"
        if stream == choice.data:
            used = "Data stream"
        elif chosen is not None and stream == chosen[1]:
            used = {
                MarkerMode.EXPERIMENT: "Marker stream · this program",
                MarkerMode.SAME_HOST: "Marker stream · same host",
            }.get(choice.marker_mode, "Marker stream")
        cells = (
            TableCell(used),
            TableCell(stream.name, mono=True),
            TableCell(stream.stype),
            TableCell(stream.hostname),
            TableCell(str(stream.n_channels), Align.RIGHT, mono=True),
            TableCell(
                "irregular" if stream.irregular else f"{stream.sfreq:.2f} Hz",
                Align.RIGHT,
                mono=True,
            ),
        )
        rows.append(TableRow(cells, used != "–"))
    return StreamsView(
        context,
        TableView(
            tuple(TableCell(c) for c in ("Used as", "Name", "Type", "Host", "Channels", "Rate")),
            tuple(rows),
        ),
        chosen is not None,
        discovery.searching,
    )
