"""The Edit on map dialog's view: choosing a channel, the preview of a typed distance on the
moved optode's other channels, applying it, Scale all, Reset and the warnings."""

from __future__ import annotations

from dataclasses import replace

import pytest

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.session.positions_editor import (
    applied,
    chosen,
    editor_view,
    reset,
    scaled_to,
    start,
)
from fnirs_analyses.core.montage import End, Montage

MONTAGE = Montage(
    sources=((0.0, 0.0, 0.0), (60.0, 0.0, 0.0)),
    detectors=((30.0, 0.0, 0.0), (90.0, 0.0, 0.0)),
    pairs=("S1_D1", "S2_D1", "S2_D2"),
)
PAIRS = ("S1_D1", "S2_D1", "S2_D2", "S9_D9")


def test_the_editor_starts_on_the_covered_pairs_with_their_distances() -> None:
    view = editor_view(start(MONTAGE, PAIRS), "01")

    assert view.title == "Positions of sub-01"
    assert [mark.label for mark in view.map.marks] == ["30.0", "30.0", "30.0"]
    assert [row.cells[2].text for row in view.table.rows] == ["–", "–", "–"]
    assert view.table.footer == "0 of 3 changed · median 30.0 mm"
    assert (view.pair, view.preview, view.changed) == ("", "", False)


def test_a_typed_distance_is_previewed_on_the_optodes_other_channels() -> None:
    state = chosen(start(MONTAGE, PAIRS), "S2_D1")
    assert state.end is End.DETECTOR  # S2 and D1 have one other channel each: a tie

    view = editor_view(replace(state, typed=40.0), "01")

    assert view.preview == "Moves D1: S2_D1 30.0 → 40.0 mm; S1_D1 30.0 → 20.0 mm"
    marks = {mark.pair: mark for mark in view.map.marks}
    assert marks["S2_D1"].outlined and marks["S2_D1"].color == TOKENS.focus
    assert marks["S1_D1"].highlighted and marks["S1_D1"].label == "30.0 → 20.0"
    assert not view.changed  # only previewed


def test_applying_changes_the_draft_and_the_table_says_from_what() -> None:
    state = applied(replace(chosen(start(MONTAGE, PAIRS), "S2_D1"), typed=40.0))

    view = editor_view(state, "01")

    assert view.changed and view.preview == ""
    assert [row.cells[1].text for row in view.table.rows] == ["20.0", "40.0", "30.0"]
    assert [row.cells[2].text for row in view.table.rows] == ["30.0", "30.0", "–"]
    assert editor_view(reset(state), "01").changed is False


def test_scale_all_sets_the_median_and_distances_outside_10_to_50_warn() -> None:
    view = editor_view(scaled_to(start(MONTAGE, PAIRS), 55.0), "01")

    assert view.table.footer == "3 of 3 changed · median 55.0 mm"
    assert view.warnings.startswith("Outside 10–50 mm: S1_D1 55.0")


def test_choosing_a_pair_without_positions_does_nothing() -> None:
    state = start(MONTAGE, PAIRS)

    assert chosen(state, "S9_D9") == state
    assert state.pairs == ("S1_D1", "S2_D1", "S2_D2")
    assert pytest.approx(editor_view(state, "01").map.layout.bounds[2]) == 90.0
