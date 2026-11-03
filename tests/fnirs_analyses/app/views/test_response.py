"""Response views: the event averages over the ROI, the Channels table and the empty states."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from fnirs_analyses.analysis.response.settings import ResponseSettings
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.pairs import PairSelection, select
from fnirs_analyses.app.views.response import SESSION_ACTION, response_view
from fnirs_analyses.app.views.response.choice import ResponseChoice
from fnirs_analyses.app.views.response.statistics import Statistic
from fnirs_analyses.core.epochs import EpochWindow, Spread
from fnirs_analyses.session.session import Session
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import Snapshot
from tests.fnirs_analyses import helpers

SETTINGS = SessionSettings(markers=helpers.SYNTHETIC_MARKERS)
CHOICE = ResponseChoice(window=EpochWindow(5.0, 20.0))
ROI = select(PairSelection(), ("S1_D1", "S2_D2"))


@pytest.fixture(scope="module")
def finished() -> Snapshot:
    """Return the synthetic recording's snapshot after all of its 120 s."""
    recording = helpers.as_recording(helpers.synthetic_recording())
    return helpers.session_at(recording, 200, SETTINGS)


def test_one_panel_per_task_condition_with_the_roi_mean_and_band(finished: Snapshot) -> None:
    view = response_view(finished, CHOICE, ROI)

    assert view.empty == ""
    (panel,) = view.averages.panels
    # The first trial starts in the baseline, where Hb has no value yet.
    assert panel.title == "3 · task · 3 trials"
    assert view.averages.note == "Not counted: 1 with missing values"
    assert panel.x_range == (-5.0, 15.0)
    labels = [curve.label for curve in panel.curves]
    assert labels == ["HbO mean", "HbO live", "HbR mean", "HbR live"]
    hbo = panel.curves[0].y
    # The ROI pools pair 1 (gain 1) and pair 2 (gain 0.75): HbO rises during the 10 s task.
    assert np.nanmax(hbo) > 0.5
    assert len(panel.fills) == 2
    assert panel.y_range[0] < np.nanmin(hbo) and panel.y_range[1] > np.nanmax(hbo)
    assert view.averages.legend[0].text == "HbO mean ± SD"


def test_hbt_earlier_trials_and_no_band(finished: Snapshot) -> None:
    choice = replace(CHOICE, show_hbt=True, earlier_trials=True, spread=Spread.NONE)

    (panel,) = response_view(finished, choice, ROI).averages.panels

    assert sum(curve.label == "HbO trial" for curve in panel.curves) == 3
    assert sum(curve.label.startswith("HbT") for curve in panel.curves) == 5
    assert panel.fills == ()


def test_the_band_waits_for_three_trials() -> None:
    recording = helpers.as_recording(helpers.synthetic_recording())
    snapshot = helpers.session_at(recording, 100, SETTINGS)

    (panel,) = response_view(snapshot, CHOICE, ROI).averages.panels

    assert panel.title == "3 · task · 2 trials · live"
    assert panel.fills == ()


def test_the_live_trial_runs_until_the_newest_sample() -> None:
    recording = helpers.as_recording(helpers.synthetic_recording())
    snapshot = helpers.session_at(recording, 50, SETTINGS)

    (panel,) = response_view(snapshot, CHOICE, ROI).averages.panels

    assert panel.title == "3 · task · 0 trials · live"
    live = next(curve for curve in panel.curves if curve.label == "HbO live").y
    assert np.isfinite(live).any() and np.isnan(live[-1])


def test_a_panel_is_redrawn_only_while_its_trial_is_live() -> None:
    recording = helpers.as_recording(helpers.synthetic_recording())
    second = round(recording.sfreq)
    sizes = [second] * (len(recording.times) // second)
    session = Session(helpers.recording_feed(recording, sizes), SETTINGS, background_fits=False)
    reused = redrawn = 0
    previous = None
    for _ in sizes:
        session.step()
        snapshot = session.snapshot()
        if snapshot.taps.get("filtered") is None or not snapshot.baseline.complete:
            continue
        (panel,) = response_view(snapshot, CHOICE, ROI).averages.panels
        if previous is not None and previous.title.endswith("live"):
            assert panel is not previous  # the live trial grew
            redrawn += 1
        elif previous is not None:
            reused += panel is previous
        previous = panel

    assert reused and redrawn


def test_without_roi_pairs_each_panel_asks_for_channels(finished: Snapshot) -> None:
    (panel,) = response_view(finished, CHOICE, PairSelection()).averages.panels

    assert panel.empty == "Select channels in the Channels table"
    assert panel.y_range is None


def test_the_channels_table_marks_the_roi(finished: Snapshot) -> None:
    view = response_view(finished, CHOICE, ROI)

    assert view.row_pairs == ("S1_D1", "S2_D2", "S3_D3", "S4_D4")
    assert view.channels.rows[0].highlighted and view.channels.rows[0].cells[0].swatch
    assert view.channels.rows[2].cells[1].text == "–"
    assert view.channels.footer == "2 of 4 in the ROI"
    assert "ROI 2 pairs" in view.context and "filtered Hb (preset Reference)" in view.context


def test_the_view_compares_by_its_inputs(finished: Snapshot) -> None:
    assert response_view(finished, CHOICE, ROI) == response_view(finished, CHOICE, ROI)
    assert response_view(finished, CHOICE, ROI) != response_view(finished, CHOICE, PairSelection())


def test_without_positions_hb_is_unavailable_and_session_helps() -> None:
    recording = replace(helpers.as_recording(helpers.synthetic_recording()), montage=None)
    snapshot = helpers.session_at(recording, 60, SETTINGS)

    view = response_view(snapshot, CHOICE, ROI)

    assert view.empty.startswith("Needs optode positions for Hb")
    assert view.action == SESSION_ACTION
    assert view.averages is None


def test_without_task_markers_the_role_is_asked_for() -> None:
    recording = helpers.as_recording(helpers.synthetic_recording(task_values=()))
    markers = replace(
        helpers.SYNTHETIC_MARKERS,
        entries=tuple(
            replace(entry, role=helpers.SYNTHETIC_MARKERS.role("2"))
            if entry.value == "3"
            else entry
            for entry in helpers.SYNTHETIC_MARKERS.entries
        ),
    )
    snapshot = helpers.session_at(recording, 60, SessionSettings(markers=markers))

    view = response_view(snapshot, CHOICE, ROI)

    assert view.empty.startswith("No task markers")
    assert view.action == SESSION_ACTION


def test_before_the_baseline_ends_the_view_waits() -> None:
    recording = helpers.as_recording(helpers.synthetic_recording())
    snapshot = helpers.session_at(recording, 10, SETTINGS)

    assert response_view(snapshot, CHOICE, ROI).empty.startswith("Waiting for the baseline")


def test_without_markers_the_view_says_so(finished: Snapshot) -> None:
    snapshot = replace(finished, markers=())

    assert response_view(snapshot, CHOICE, ROI).empty.startswith("Needs markers")


@pytest.fixture(scope="module")
def ols() -> Snapshot:
    """Return the finished synthetic snapshot fitted without serial correlation: noise-free data
    leave AR models nothing to whiten but the model's misfit."""
    settings = replace(SETTINGS, response=ResponseSettings(serial_correlation=False))
    recording = helpers.as_recording(helpers.synthetic_recording())
    return helpers.session_at(recording, 200, settings)


def test_the_channels_table_and_map_show_the_t_of_each_measure(ols: Snapshot) -> None:
    view = response_view(ols, CHOICE, ROI)

    assert [cell.text for cell in view.channels.columns] == ["Channel", "ROI", "HbO", "HbR", "HbT"]
    hbo = float(view.channels.rows[0].cells[2].text)
    hbr = float(view.channels.rows[0].cells[3].text)
    assert hbo > 8 and hbr < -8  # past the maximum: saturated
    assert view.channels.rows[0].cells[2].swatch == TOKENS.map_positive_high
    assert view.channels.rows[0].cells[3].swatch == TOKENS.map_negative_high
    assert view.map_note == "t-Test · page 1"
    assert [mark.pair for mark in view.map.marks] == ["S1_D1", "S2_D2", "S3_D3", "S4_D4"]
    assert [mark.outlined for mark in view.map.marks] == [True, True, False, False]
    assert view.map.marks[0].color == TOKENS.map_positive_high
    assert view.map.marks[0].tooltip.startswith("S1_D1 · HbO t-Test ")


def test_the_measure_and_statistic_recolour_the_map(ols: Snapshot) -> None:
    hbr = response_view(ols, replace(CHOICE, measure="hbr"), ROI)
    corr = response_view(ols, replace(CHOICE, statistic=Statistic.CORRELATION), ROI)

    assert hbr.map.marks[0].color == TOKENS.map_negative_high
    assert corr.map_note == "Ch.-Corr."
    # Every pair follows the same time course, so each correlates with the ROI's mean.
    assert float(corr.channels.rows[3].cells[2].text) > 0.99


def test_without_a_fit_the_map_says_why() -> None:
    recording = helpers.as_recording(helpers.synthetic_recording())
    snapshot = helpers.session_at(recording, 10, SETTINGS)

    view = response_view(snapshot, CHOICE, ROI)

    assert view.map_note == "No condition has a marker yet"
    assert all(mark.color == TOKENS.map_neutral for mark in view.map.marks)
    assert view.channels.rows[0].cells[2].text == "–"


def test_without_positions_there_is_no_map() -> None:
    recording = replace(helpers.as_recording(helpers.synthetic_recording()), montage=None)

    view = response_view(helpers.session_at(recording, 60, SETTINGS), CHOICE, ROI)

    assert view.map.layout is None and view.map.empty.startswith("Needs optode positions")
