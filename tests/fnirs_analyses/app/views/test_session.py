"""Tests for app/views/session: the datasets and recordings, what the source provides, the Markers
card (editor, state and unmapped values) and the baseline options, from synthetic sessions.

The synthetic recording has 8 channels (4 pairs at 760 and 850 nm) at 4 Hz with a montage, and
markers 1 (baseline) at 0 s, 3 (task) at 20 s, 2 (rest) at 30 s, 3 at 45 s, …
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.app.views.common import Definition, Status, StatusLineView
from fnirs_analyses.app.views.session import SessionInputs, SessionView, session_view
from fnirs_analyses.app.views.session.baseline import BaselineChoice
from fnirs_analyses.app.views.session.draft import (
    Column,
    EditCell,
    MarkersDraft,
    apply_edit,
    draft_of,
)
from fnirs_analyses.app.views.session.markers import EditorRow
from fnirs_analyses.core.baseline import BaselineMarkers, FirstSeconds
from fnirs_analyses.core.events import MarkerMap
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.session.factory import FileSpec
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import Snapshot
from tests.fnirs_analyses import helpers

MARKERS = helpers.SYNTHETIC_MARKERS
SOURCE = FileSpec(Path("data") / "run.nirs")


@pytest.fixture(scope="module")
def recording() -> Recording:
    return helpers.classify_recording(np.random.default_rng(0))


def at(
    recording: Recording,
    seconds: float,
    markers: MarkerMap = MARKERS,
    rule: FirstSeconds | BaselineMarkers | None = None,
) -> Snapshot:
    settings = SessionSettings(markers, rule or FirstSeconds(20.0))
    return helpers.session_at(recording, seconds, settings)


def view_of(snapshot: Snapshot, draft: MarkersDraft | None = None) -> SessionView:
    """Return the tab's view; by default the draft mirrors the session's marker map."""
    if draft is None:
        draft = draft_of(snapshot.settings.markers)
    return session_view(snapshot, SessionInputs(SOURCE, draft))


# source


def test_the_sidebar_lists_what_the_source_provides(recording: Recording) -> None:
    snapshot = at(recording, 50.0)

    source = view_of(snapshot).source

    assert (source.kind, source.path) == ("File", str(SOURCE.path))
    assert source.provides == (
        Definition("Channels", "8 · 4 pairs at 760 and 850 nm"),
        Definition("Rate", "4.00 Hz"),
        Definition("Length", f"{snapshot.source.length_seconds:.1f} s"),
        Definition("Positions", "4 pairs"),
        Definition("Participant age", "unknown"),
        Definition("Markers", "4 so far, values 1, 3, 2"),
    )


def test_the_sidebar_lists_the_datasets_and_the_chosen_ones_recordings(
    recording: Recording,
) -> None:
    datasets = (Path("bids") / "a", Path("bids") / "b")
    runs = tuple(
        datasets[1] / "sub-01" / "nirs" / f"sub-01_task-x_run-0{n}_nirs.snirf" for n in (1, 2)
    )
    snapshot = at(recording, 50.0)

    chosen = session_view(
        snapshot,
        SessionInputs(
            SOURCE, datasets=datasets, dataset=datasets[1], recordings=runs, chosen=runs[1]
        ),
    ).source
    unchosen = session_view(snapshot, SessionInputs(SOURCE, datasets=datasets)).source

    assert (chosen.datasets, chosen.dataset) == (("a", "b"), 1)
    assert chosen.recordings == ("sub-01_task-x_run-01", "sub-01_task-x_run-02")
    assert (chosen.recording, chosen.can_open) == (1, True)
    assert (unchosen.dataset, unchosen.recording, unchosen.can_open) == (-1, -1, False)
    assert view_of(snapshot).source.note.startswith("No dataset under data/bids yet")


def test_before_a_source_only_the_datasets_are_shown() -> None:
    datasets = (Path("bids") / "a",)

    view = session_view(None, SessionInputs(None, datasets=datasets))

    assert (view.source.path, view.source.provides, view.source.datasets) == ("", (), ("a",))
    assert view.source.note.startswith("Nothing is open")
    assert (view.markers, view.baseline, view.method_settings, view.positions) == (None,) * 4
    assert session_view(None, SessionInputs(None)).source.note.startswith("No dataset")


def test_markers_before_any_and_without_a_marker_stream(recording: Recording) -> None:
    snapshot = at(recording, 50.0)
    silent = at(dataclasses.replace(recording, markers=()), 50.0)

    none_yet = view_of(dataclasses.replace(snapshot, markers=())).source.provides[-1]
    no_stream = view_of(silent).source.provides[-1]

    assert none_yet == Definition("Markers", "none yet")
    assert no_stream == Definition("Markers", "no marker stream")


def test_positions_and_age_come_from_the_source(recording: Recording) -> None:
    snapshot = at(recording, 50.0)
    source = dataclasses.replace(snapshot.source, montage=None, participant_age_years=30)

    provides = view_of(dataclasses.replace(snapshot, source=source)).source.provides

    assert provides[3:5] == (
        Definition("Positions", "none: no Hb"),
        Definition("Participant age", "30 years"),
    )


# markers


def test_the_editor_shows_the_draft(recording: Recording) -> None:
    markers = view_of(at(recording, 50.0)).markers
    editor = markers.editor

    assert editor.rows == (
        EditorRow(("1", "baseline", "baseline"), ("",) * 3),
        EditorRow(("2", "rest", "rest"), ("",) * 3),
        EditorRow(("3", "task", "task"), ("",) * 3),
    )
    assert editor.roles == ("baseline", "rest", "task", "ignore")
    assert (editor.problems, editor.add_values) == ((), ())
    assert markers.state is None
    assert markers.unmapped == "Unmapped values: none"
    assert markers.note.startswith("Names and roles for the marker values")


def test_an_invalid_draft_marks_its_cells_and_is_not_applied(recording: Recording) -> None:
    draft = apply_edit(draft_of(MARKERS), EditCell(1, Column.VALUE, "3"))

    markers = view_of(at(recording, 50.0), draft).markers
    editor = markers.editor

    assert markers.state == StatusLineView(
        Status.BAD, "Not applied", "2 problems · the session keeps the last valid map"
    )
    assert editor.rows[1].problems == ("Value 3 is used twice", "", "")
    assert editor.problems == (
        StatusLineView(Status.BAD, "Row 2", "Value 3 is used twice"),
        StatusLineView(Status.BAD, "Row 3", "Value 3 is used twice"),
    )


def test_unmapped_values_seen_in_the_recording(recording: Recording) -> None:
    partial = MarkerMap(MARKERS.entries[:2])

    markers = view_of(at(recording, 50.0, partial)).markers

    assert markers.unmapped == "Unmapped values: 3"
    assert markers.editor.add_values == ("3",)
    empty = view_of(at(recording, 50.0, MarkerMap())).markers
    assert empty.unmapped == "Unmapped values: 1, 3, 2"
    assert empty.editor.rows == ()


# baseline


def test_the_baseline_markers_option_shows_its_window(recording: Recording) -> None:
    baseline = view_of(at(recording, 50.0)).baseline

    assert baseline.markers_option == "Baseline markers (1 · baseline): 0.0–20.0 s"
    assert baseline.markers_enabled
    assert (baseline.selected, baseline.first_seconds) == (BaselineChoice.FIRST, 20.0)


def test_the_baseline_markers_before_their_end_and_before_their_marker(
    recording: Recording,
) -> None:
    running = view_of(at(recording, 10.0, rule=BaselineMarkers())).baseline
    late = dataclasses.replace(recording, markers=recording.markers[1:])
    waiting = view_of(at(late, 10.0, rule=BaselineMarkers())).baseline

    assert running.markers_option == (
        "Baseline markers (1 · baseline): from 0.0 s to the next other marker"
    )
    assert running.selected is BaselineChoice.MARKERS
    assert running.first_seconds == 20.0
    assert waiting.markers_option == "Baseline markers (1 · baseline): not found yet"


@pytest.mark.parametrize(
    ("markers", "silent", "option"),
    [
        (MarkerMap(), False, "Baseline markers: no marker has the baseline role"),
        (
            MarkerMap(MARKERS.entries[1:]),
            False,
            "Baseline markers: no marker has the baseline role",
        ),
        (
            MARKERS,
            True,
            "Baseline markers: needs markers, and this source has no marker stream",
        ),
    ],
)
def test_the_baseline_markers_option_says_why_it_is_off(
    recording: Recording, markers: MarkerMap, silent: bool, option: str
) -> None:
    source = dataclasses.replace(recording, markers=()) if silent else recording

    baseline = view_of(at(source, 50.0, markers)).baseline

    assert (baseline.markers_option, baseline.markers_enabled) == (option, False)


def test_the_first_seconds_option_shows_the_current_n(recording: Recording) -> None:
    baseline = view_of(at(recording, 50.0, rule=FirstSeconds(12.5))).baseline

    assert (baseline.selected, baseline.first_seconds) == (BaselineChoice.FIRST, 12.5)


# Method settings


def test_the_method_settings_card_shows_the_source_rate_while_unset(recording: Recording) -> None:
    card = view_of(at(recording, 50.0)).method_settings

    assert card.rate_hz is None
    assert card.unset_rate == "source's 4 Hz"
    assert not card.can_reset_rate
    assert card.reset_rate_tip == "Reset to the source's rate (4 Hz)"
    assert card.note.startswith("The per-sample methods")


def test_the_method_settings_card_shows_the_session_rate(recording: Recording) -> None:
    settings = SessionSettings(MARKERS, FirstSeconds(20.0), processing_sample_rate_hz=10.172772)

    card = view_of(helpers.session_at(recording, 50.0, settings)).method_settings

    assert card.rate_hz == 10.172772
    assert card.can_reset_rate
