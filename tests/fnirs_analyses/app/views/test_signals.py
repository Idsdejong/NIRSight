"""Signal choice, zero-copy windows, overlays, hover and stream cards."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from fnirs_analyses.app.views.pairs import PairSelection, select
from fnirs_analyses.app.views.signals import signals_view
from fnirs_analyses.app.views.signals.choice import (
    SignalKind,
    SignalsChoice,
    chosen_tap,
    shown_tap,
)
from fnirs_analyses.app.views.signals.hover import hover_view
from fnirs_analyses.app.views.signals.plots import plots_view
from fnirs_analyses.app.views.signals.stream import stream_definitions
from fnirs_analyses.app.views.signals.triggers import triggers_view
from fnirs_analyses.core.baseline import ProtocolBaseline
from fnirs_analyses.core.protocol import Protocol, Role, TriggerEntry
from fnirs_analyses.core.triggers import Trigger
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import Snapshot
from tests.fnirs_analyses import helpers


@pytest.fixture
def snapshot() -> Snapshot:
    recording = helpers.as_recording(helpers.synthetic_recording(n_pairs=10))
    return helpers.session_at(recording, 100, SessionSettings(helpers.SYNTHETIC_PROTOCOL))


def test_choices_panels_and_fallback(snapshot: Snapshot) -> None:
    selection = select(PairSelection(), ("S1_D1",))
    choice = SignalsChoice()
    assert chosen_tap(choice) == "filtered"
    view = signals_view(snapshot, choice, selection)
    assert [panel.title for panel in view.plots.panels] == ["HbO", "HbR"]
    assert [m.shown for m in view.sidebar.measures] == [True, True, False]
    assert chosen_tap(replace(choice, filtered=False)) == "hb"
    raw = signals_view(snapshot, replace(choice, kind=SignalKind.RAW), selection)
    assert [m.label for m in raw.sidebar.measures] == ["760 nm", "850 nm"]
    missing = replace(
        snapshot,
        taps={k: v for k, v in snapshot.taps.items() if k in ("raw", "od")},
        unavailable_taps={"hb": "No positions", "filtered": "No positions"},
    )
    assert shown_tap(choice, missing) == "od"
    fallback = signals_view(missing, choice, selection)
    assert not fallback.sidebar.kinds[-1].enabled
    assert "Hemoglobin unavailable: No positions" in fallback.plots.context


def test_windows_curves_legend_and_key(snapshot: Snapshot) -> None:
    selection = select(PairSelection(), (f"S{i}_D{i}" for i in range(1, 11)))
    choice = SignalsChoice()
    view = plots_view(snapshot, choice, selection)
    panel = view.panels[0]
    assert panel.x_range == (40, 100)
    assert panel.curves[0].label == "S9_D9"
    assert [c.width_px for c in panel.curves] == [1.25, 1.25, *([2.5] * 8)]
    assert panel.curves[0].x[0] == 39.75
    assert np.shares_memory(panel.curves[0].y, snapshot.taps["filtered"].values)
    assert np.shares_memory(panel.curves[0].x, snapshot.taps["filtered"].times)
    assert "context" in [item.text for item in view.legend]
    assert "task block" in [item.text for item in view.legend]
    assert view == plots_view(snapshot, choice, selection)
    assert view != plots_view(snapshot, replace(choice, window_seconds=None), selection)
    assert plots_view(snapshot, replace(choice, window_seconds=None), selection).panels[
        0
    ].x_range == (0, 100)
    early = replace(snapshot, stream=replace(snapshot.stream, newest_time=10))
    assert plots_view(early, choice, selection).panels[0].x_range == (0, 60)


def test_marks_bands_and_empty_text(snapshot: Snapshot) -> None:
    selection = select(PairSelection(), ("S1_D1",))
    protocol = Protocol("short", (TriggerEntry(3, "A", Role.TASK, 4),))
    changed = replace(snapshot, settings=replace(snapshot.settings, protocol=protocol))
    view = plots_view(changed, SignalsChoice(), selection)
    assert [(b.start, b.end) for b in view.panels[0].bands] == [(45, 49), (70, 74), (95, 99)]
    assert "3 · A" in [m.label for m in view.panels[0].marks]
    plain = replace(snapshot, settings=replace(snapshot.settings, protocol=None))
    assert all(
        m.label in ("2", "3") for m in plots_view(plain, SignalsChoice(), selection).panels[0].marks
    )
    assert not plots_view(plain, SignalsChoice(), selection).panels[0].bands
    assert (
        plots_view(snapshot, SignalsChoice(), PairSelection()).panels[0].empty
        == "Select pairs in the sidebar"
    )
    recording = helpers.as_recording(helpers.synthetic_recording())
    pending = helpers.session_at(
        recording, 5, SessionSettings(helpers.SYNTHETIC_PROTOCOL, ProtocolBaseline())
    )
    assert (
        "waiting for its trigger" in plots_view(pending, SignalsChoice(), selection).panels[0].empty
    )
    known = helpers.session_at(recording, 5)
    assert "0.0–20.0 s" in plots_view(known, SignalsChoice(), selection).panels[0].empty
    waiting = helpers.session_at(recording, -1)
    assert plots_view(waiting, SignalsChoice(), selection).panels[0].empty == "Waiting for data"
    assert stream_definitions(waiting)[-1].text == "first 20 s, waiting for its first sample"


def test_hover_values_nan_trigger_and_bounds(snapshot: Snapshot) -> None:
    selection = select(PairSelection(), (f"S{i}_D{i}" for i in range(1, 11)))
    plots = plots_view(snapshot, SignalsChoice(), selection)
    hover = hover_view(snapshot, plots, 89.9)
    assert hover is not None and hover.title == "90.0 s · 2 · rest"
    assert hover.columns == ("HbO", "HbR")
    assert len(hover.rows) == 8 and len(hover.points) == 2
    assert hover.rows[0].values[0] == f"{snapshot.taps['filtered'].values[360, 0]:.3f}"
    assert hover_view(snapshot, plots, -1) is None
    assert hover_view(snapshot, plots, 101) is None
    pending = replace(
        snapshot.taps["filtered"], values=np.full_like(snapshot.taps["filtered"].values, np.nan)
    )
    missing = replace(snapshot, taps={**snapshot.taps, "filtered": pending})
    assert hover_view(missing, plots_view(missing, SignalsChoice(), selection), 90).rows[
        0
    ].values == ("–", "–")


def test_triggers_and_stream(snapshot: Snapshot) -> None:
    triggers = tuple(Trigger(i, 3) for i in range(14))
    view = triggers_view(replace(snapshot, triggers=triggers))
    assert len(view.table.rows) == 10 and view.table.footer == "4 earlier"
    assert view.table.rows[0].cells[0].text == "13.0 s"
    assert "names from protocol synthetic" in view.context
    no_protocol = replace(snapshot, settings=replace(snapshot.settings, protocol=None))
    assert "no protocol" in triggers_view(no_protocol).context
    marker = replace(snapshot, source=replace(snapshot.source, marker_source="markers", kind="lsl"))
    assert "Values from marker stream markers" in triggers_view(marker).context
    assert triggers_view(replace(snapshot, triggers=())).empty == "None yet"
    assert (
        triggers_view(
            replace(marker, source=replace(marker.source, marker_source=None), triggers=())
        ).empty
        == "No marker stream: no triggers"
    )
    definitions = {item.term: item.text for item in stream_definitions(snapshot)}
    assert definitions["Samples"] == "401"
    assert definitions["Rate"] == "4.00 Hz nominal · 4.00 received"
    assert definitions["Queue"] == "1 chunks"


def test_running_band_duration_and_hover_unit_formats(snapshot: Snapshot) -> None:
    selection = select(PairSelection(), ("S1_D1",))
    protocol = Protocol("long", (TriggerEntry(3, "A", Role.TASK, 20),))
    early = replace(
        snapshot,
        stream=replace(snapshot.stream, newest_time=25),
        triggers=(Trigger(20, 3),),
        settings=replace(snapshot.settings, protocol=protocol),
    )
    plots = plots_view(early, SignalsChoice(), selection)
    assert [(band.start, band.end) for band in plots.panels[0].bands] == [(20, 40)]
    running = replace(
        early,
        settings=replace(
            early.settings, protocol=Protocol("running", (TriggerEntry(3, "A", Role.TASK),))
        ),
    )
    assert plots_view(running, SignalsChoice(), selection).panels[0].bands[0].end == 25
    for kind, tap, spec in ((SignalKind.RAW, "raw", ".4g"), (SignalKind.OD, "od", ".4f")):
        view = plots_view(snapshot, SignalsChoice(kind=kind), selection)
        hover = hover_view(snapshot, view, 90)
        assert hover.rows[0].values[0] == format(snapshot.taps[tap].values[360, 0], spec)


def test_fallback_choice_recovers_and_key_tracks_relabeling(snapshot: Snapshot) -> None:
    selection = select(PairSelection(), ("S1_D1",))
    choice = SignalsChoice()
    missing = replace(
        snapshot,
        taps={"raw": snapshot.taps["raw"]},
        unavailable_taps={"od": "No reference", "hb": "No reference", "filtered": "No reference"},
    )
    assert shown_tap(choice, missing) == "raw"
    assert shown_tap(choice, snapshot) == "filtered"
    view = plots_view(snapshot, choice, selection)
    assert view.title == "Hemoglobin, filtered"
    assert (
        view.context == "µM vs first 20 s 0.0–20.0 s · preset Reference · last 60 s (40.0–100.0 s)"
    )
    renamed = replace(
        snapshot,
        settings=replace(
            snapshot.settings, protocol=replace(snapshot.settings.protocol, name="renamed")
        ),
    )
    assert plots_view(renamed, choice, selection) != view


def test_missing_filter_and_marker_context_explain_the_actual_state(snapshot: Snapshot) -> None:
    selection = select(PairSelection(), ("S1_D1",))
    missing_filter = replace(
        snapshot,
        taps={k: v for k, v in snapshot.taps.items() if k != "filtered"},
        unavailable_taps={"filtered": "Band exceeds Nyquist"},
    )
    view = plots_view(missing_filter, SignalsChoice(), selection)
    assert view.title == "Hemoglobin"
    assert "Filtered hemoglobin unavailable: Band exceeds Nyquist" in view.context
    markers = triggers_view(
        replace(snapshot, source=replace(snapshot.source, marker_source=None), triggers=())
    )
    assert markers.context.startswith("No marker stream ·")
