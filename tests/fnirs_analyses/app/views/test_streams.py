"""Stream choices, marker modes, discovery context and a stream session's view."""

from __future__ import annotations

from dataclasses import replace

from fnirs_analyses.app.views.session import SessionInputs, session_view
from fnirs_analyses.app.views.session.streams import (
    Discovery,
    MarkerMode,
    StreamChoice,
    choose_row,
    chosen_streams,
    default_choice,
    streams_view,
)
from fnirs_analyses.session.factory import FileSpec, LslSpec, LslStream
from tests.fnirs_analyses import helpers

DATA = LslStream("data", "NIRS", "data-id", "host", 8, 4.0)
MARKERS = LslStream("events", "Markers", "marker-id", "host", 1, 0.0)
REMOTE = LslStream("remote", "other", "remote-id", "elsewhere", 1, 0.0)
STREAMS = (DATA, MARKERS, REMOTE)
TARGET = "bids/study/sub-01/nirs/sub-01_task-motor_run-01_nirs.snirf"


def test_default_choices_and_marker_modes() -> None:
    assert default_choice(STREAMS, FileSpec("run.nirs")).data == DATA
    assert default_choice((), FileSpec("run.nirs")).data is None
    choice = default_choice(STREAMS, LslSpec(DATA, REMOTE, TARGET))
    assert choice.marker_mode is MarkerMode.PICK
    assert chosen_streams(choice, STREAMS) == (DATA, REMOTE)
    automatic = StreamChoice(DATA)
    assert chosen_streams(automatic, STREAMS) == (DATA, MARKERS)
    none = replace(automatic, marker_mode=MarkerMode.NONE)
    assert chosen_streams(none, STREAMS) == (DATA, None)
    assert chosen_streams(replace(automatic, marker_mode=MarkerMode.PICK), STREAMS) is None
    assert choose_row(automatic, STREAMS, 2) == automatic
    picked = choose_row(replace(automatic, marker_mode=MarkerMode.PICK), STREAMS, 2)
    assert chosen_streams(picked, STREAMS) == (DATA, REMOTE)
    assert chosen_streams(StreamChoice(), STREAMS) is None


def test_the_experiment_tabs_triggers_need_no_discovery() -> None:
    own = LslStream("Trigger", "Markers", "nirsight-Trigger", "host", 1, 0.0)
    choice = StreamChoice(DATA, MarkerMode.EXPERIMENT)

    assert chosen_streams(choice, STREAMS, own) == (DATA, own)
    assert chosen_streams(choice, STREAMS) is None  # the trigger stream is closed
    assert default_choice(STREAMS, None, own, MarkerMode.EXPERIMENT).marker_mode is (
        MarkerMode.EXPERIMENT
    )
    connected = default_choice(STREAMS, LslSpec(DATA, own, TARGET), own)
    assert connected.marker_mode is MarkerMode.EXPERIMENT
    view = streams_view(Discovery((*STREAMS, own)), choice, own)
    assert view.enabled
    assert view.table.rows[-1].cells[0].text == "Marker stream · this program"
    assert not streams_view(Discovery(STREAMS), choice).enabled


def test_streams_view_connection_and_context() -> None:
    choice = StreamChoice(DATA)
    found = streams_view(Discovery(STREAMS), choice)
    assert found.context == "3 found on the network"
    assert found.enabled
    assert found.table.rows[1].cells[0].text == "Marker stream · same host"
    assert not streams_view(Discovery(STREAMS), StreamChoice()).enabled
    assert streams_view(Discovery(searching=True), choice).context == "Discovering…"
    assert streams_view(Discovery(error="failed"), choice).context == "failed"


def test_a_stream_session_shows_its_streams_and_has_no_positions() -> None:
    recording = helpers.as_recording(helpers.synthetic_recording())
    snapshot = helpers.session_at(recording, 25.0)
    stream = replace(snapshot, source=replace(snapshot.source, kind="lsl", montage=None))

    composed = session_view(stream, SessionInputs(LslSpec(DATA, MARKERS, TARGET), kind="lsl"))

    assert composed.source.kind == "LSL stream"
    assert composed.streams is not None
    assert composed.source.provides[3].text == "none: no Hb"
    assert "Ignored" not in [line.term for line in composed.source.provides]
    aurora = replace(stream, source=replace(stream.source, ignored_columns=97))
    provides = session_view(aurora, SessionInputs(LslSpec(DATA, MARKERS, TARGET), kind="lsl"))
    assert provides.source.provides[1].text == "97 stream columns that are not raw wavelengths"
