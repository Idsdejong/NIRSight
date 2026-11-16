"""The Session tab's view: the dataset and its recordings, the source and what it provides, the
marker map and its editor, the baseline rule, the method settings and the positions. A module
per card: ``markers`` (with the draft in ``draft``), ``baseline``, ``method_settings`` and
``positions``; ``streams`` for discovery and ``import_form`` for a new recording's fields; the
sidebar is here.

File and LSL sources share the dataset, marker and baseline controls; streams add discovery
through a frozen SessionInputs. Before a source is opened there is no snapshot: the sidebar
shows only the datasets and the source choice, and the cards are hidden.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fnirs_analyses.app.views.common import Definition
from fnirs_analyses.app.views.formatting import seconds, values_text
from fnirs_analyses.app.views.session.baseline import (
    BaselineView,
    baseline_view,
)
from fnirs_analyses.app.views.session.draft import MarkersDraft
from fnirs_analyses.app.views.session.markers import MarkersView, markers_view
from fnirs_analyses.app.views.session.method_settings import (
    MethodSettingsView,
    method_settings_view,
)
from fnirs_analyses.app.views.session.positions import PositionsView, positions_view
from fnirs_analyses.app.views.session.streams import (
    Discovery,
    MarkerMode,
    StreamChoice,
    StreamsView,
    streams_view,
)
from fnirs_analyses.core.channels import pairs, wavelengths
from fnirs_analyses.session.dataset import PositionsFacts
from fnirs_analyses.session.factory import FileSpec, LslSpec, LslStream, SourceSpec
from fnirs_analyses.session.snapshot import Snapshot, SourceInfo

TITLE = "Session"
CONTEXT = "Where the data comes from, and what the app is told about it"
NO_DATASET = "No dataset under data/bids yet: New dataset… makes one."
NOTHING_OPEN = "Nothing is open: choose a dataset and a recording, then Open, or Open file…."


@dataclass(frozen=True, slots=True)
class SourceView:
    """The sidebar: the source kind, its path, a note and what the source provides; for files, the
    datasets and the chosen one's recordings (``-1``: none chosen)."""

    kind: str
    path: str
    note: str
    provides: tuple[Definition, ...]
    marker_mode: MarkerMode = MarkerMode.SAME_HOST
    datasets: tuple[str, ...] = ()
    dataset: int = -1
    recordings: tuple[str, ...] = ()
    recording: int = -1

    @property
    def can_open(self) -> bool:
        """Return whether a recording is chosen, so Open can open it."""
        return self.recording >= 0


@dataclass(frozen=True, slots=True)
class SessionInputs:
    """App inputs for Session, separate from the live engine snapshot."""

    source: SourceSpec | None
    draft: MarkersDraft = MarkersDraft()
    kind: str = "file"
    discovery: Discovery = Discovery()
    choice: StreamChoice = StreamChoice()
    datasets: tuple[Path, ...] = ()
    dataset: Path | None = None
    recordings: tuple[Path, ...] = ()
    chosen: Path | None = None
    positions: PositionsFacts | None = None
    own: LslStream | None = None  # the program's trigger stream, None when closed


@dataclass(frozen=True, slots=True)
class SessionView:
    """The Session tab; ``positions`` is None for a source of no dataset recording, and the
    cards are None before a source is opened."""

    title: str
    context: str
    source: SourceView
    markers: MarkersView | None
    baseline: BaselineView | None
    method_settings: MethodSettingsView | None
    streams: StreamsView | None
    positions: PositionsView | None = None


def session_view(
    snapshot: Snapshot | None,
    inputs: SessionInputs,
) -> SessionView:
    """Return the Session tab for ``snapshot`` (None: no source opened yet).

    ``inputs`` holds the source, the marker-map draft, the selected source kind,
    discovery results, stream choices, the datasets and recordings, and what the open
    recording's dataset holds for its positions.
    """
    source = inputs.source
    live = inputs.kind == "lsl"
    note = (
        "Choose a data stream and optional markers, and the dataset to capture into, then "
        "Connect. Freeze in the transport row holds the display while data keeps arriving."
        if live
        else NO_DATASET
        if not inputs.datasets
        else NOTHING_OPEN
        if snapshot is None
        else ""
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
            () if snapshot is None else _provides(snapshot),
            inputs.choice.marker_mode,
            tuple(dataset.name for dataset in inputs.datasets),
            _index(inputs.datasets, inputs.dataset),
            tuple(recording_label(recording) for recording in inputs.recordings),
            _index(inputs.recordings, inputs.chosen),
        ),
        markers=None if snapshot is None else markers_view(snapshot, inputs.draft),
        baseline=None if snapshot is None else baseline_view(snapshot),
        method_settings=None if snapshot is None else method_settings_view(snapshot),
        streams=streams_view(inputs.discovery, inputs.choice, inputs.own) if live else None,
        positions=(
            None
            if snapshot is None or inputs.positions is None
            else positions_view(snapshot.source, inputs.positions)
        ),
    )


def recording_label(path: Path) -> str:
    """Return a recording's name without its suffix: ``sub-01_task-motor_run-01``."""
    return path.name.removesuffix("_nirs.snirf")


def _index(items: tuple[Path, ...], item: Path | None) -> int:
    return items.index(item) if item in items else -1


def _provides(snapshot: Snapshot) -> tuple[Definition, ...]:
    info = snapshot.source
    positions = f"{len(info.montage.pairs)} pairs" if info.montage is not None else "none: no Hb"
    age = "unknown" if info.participant_age_years is None else f"{info.participant_age_years} years"
    length = "live stream" if info.length_seconds is None else seconds(info.length_seconds)
    ignored = (
        (
            Definition(
                "Ignored",
                f"{info.ignored_columns} stream columns that are not raw wavelengths",
            ),
        )
        if info.ignored_columns
        else ()
    )
    return (
        Definition("Channels", _channels(info)),
        *ignored,
        Definition("Rate", f"{info.sfreq:.2f} Hz"),
        Definition("Length", length),
        Definition("Positions", positions),
        Definition("Participant age", age),
        Definition("Markers", _markers(snapshot)),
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


def _markers(snapshot: Snapshot) -> str:
    if snapshot.source.marker_source is None:
        return "no marker stream"
    if snapshot.source.kind == "lsl":
        return f"from marker stream {snapshot.source.marker_source}"
    if not snapshot.markers:
        return "none yet"
    values = list(dict.fromkeys(marker.value for marker in snapshot.markers))
    return f"{len(snapshot.markers)} so far, values {values_text(values)}"
