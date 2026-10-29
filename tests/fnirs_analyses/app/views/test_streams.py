"""Stream choices, marker modes, discovery context and montage matches."""

from __future__ import annotations

from dataclasses import replace

from fnirs_analyses.app.montage_files import find_montages
from fnirs_analyses.app.views.common import Status
from fnirs_analyses.app.views.session import SessionInputs, session_view
from fnirs_analyses.app.views.session.montage import montage_view
from fnirs_analyses.app.views.session.streams import (
    Discovery,
    MarkerMode,
    StreamChoice,
    choose_row,
    default_choice,
    lsl_spec,
    streams_view,
)
from fnirs_analyses.core.montage import save_montage
from fnirs_analyses.session.factory import FileSpec, LslSpec, LslStream
from tests.fnirs_analyses import helpers

DATA = LslStream("data", "NIRS", "data-id", "host", 8, 4.0)
MARKERS = LslStream("events", "Markers", "marker-id", "host", 1, 0.0)
REMOTE = LslStream("remote", "other", "remote-id", "elsewhere", 1, 0.0)
STREAMS = (DATA, MARKERS, REMOTE)


def test_default_choices_and_marker_modes() -> None:
    assert default_choice(STREAMS, FileSpec("run.nirs")).data == DATA
    assert default_choice((), FileSpec("run.nirs")).data is None
    connected = LslSpec(DATA, REMOTE)
    choice = default_choice(STREAMS, connected)
    assert choice.marker_mode is MarkerMode.PICK
    assert lsl_spec(choice, STREAMS) == connected
    automatic = StreamChoice(DATA)
    assert lsl_spec(automatic, STREAMS) == LslSpec(DATA, MARKERS)
    assert lsl_spec(replace(automatic, marker_mode=MarkerMode.NONE), STREAMS) == LslSpec(DATA)
    assert lsl_spec(replace(automatic, marker_mode=MarkerMode.PICK), STREAMS) is None
    assert choose_row(automatic, STREAMS, 2) == automatic
    picked = choose_row(replace(automatic, marker_mode=MarkerMode.PICK), STREAMS, 2)
    assert lsl_spec(picked, STREAMS) == LslSpec(DATA, REMOTE)
    assert lsl_spec(StreamChoice(), STREAMS) is None


def test_streams_view_connection_and_context() -> None:
    choice = StreamChoice(DATA)
    found = streams_view(Discovery(STREAMS), choice, FileSpec("run.nirs"))
    assert found.context == "3 found on the network"
    assert found.button == "Connect" and found.enabled
    assert found.table.rows[1].cells[0].text == "Marker stream · same host"
    assert streams_view(Discovery(STREAMS), choice, LslSpec(DATA, MARKERS)).button == "Reconnect"
    assert (
        streams_view(Discovery(searching=True), choice, FileSpec("run.nirs")).context
        == "Discovering…"
    )
    assert streams_view(Discovery(error="failed"), choice, FileSpec("run.nirs")).context == "failed"


def test_montage_files_and_match_counts(tmp_path) -> None:
    recording = helpers.as_recording(helpers.synthetic_recording())
    snapshot = helpers.session_at(recording, 25.0)
    partial = replace(recording.montage, name="partial", pairs=recording.montage.pairs[:2])
    save_montage(partial, tmp_path / "partial.json")
    (tmp_path / "broken.json").write_text("{}", encoding="utf-8")
    files = find_montages(tmp_path)
    assert files[0].error and files[0].montage is None
    assert find_montages(tmp_path / "missing") == ()
    stream = replace(
        snapshot,
        source=replace(snapshot.source, kind="lsl", montage=None),
        settings=replace(snapshot.settings, montage=partial),
    )
    view = montage_view(stream, files)
    assert view.match == "2 of 4 channel names match"
    assert view.status is Status.WARNING
    assert view.choices[view.selected].montage == partial
    assert montage_view(snapshot).from_source
    assert recording.montage.missing(["S1_D1", "missing", "S2_D2"]) == ("missing",)
    composed = session_view(
        stream, SessionInputs(LslSpec(DATA, MARKERS), kind="lsl", montages=files)
    )
    assert composed.source.kind == "LSL stream"
    assert composed.recording.offered
    assert "partial" in composed.source.provides[3].text
