"""The Session Positions card's view: where positions come from, the pairs they miss, the
distance map and what saving replaces."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from fnirs_analyses.app.views.session.positions import EDIT_NOTE, NONE, positions_view
from fnirs_analyses.core.montage import Montage
from fnirs_analyses.session.dataset import PositionsFacts
from fnirs_analyses.sources.file import FileSource
from tests.fnirs_analyses import helpers

INFO = FileSource(helpers.as_recording(helpers.synthetic_recording())).info
FILE = Path("bids/study/sub-01/nirs/sub-01_optodes.tsv")


def test_positions_from_the_subjects_file_with_distances() -> None:
    view = positions_view(INFO, PositionsFacts("01", FILE, 3))

    assert view.origin == "From sub-01's optodes.tsv · 3D, in mm"
    assert (view.missing, view.can_edit, view.edit_note) == ("", True, "")
    assert view.replaces == "Replaces sub-01's positions, used by its 3 runs."
    assert [(mark.pair, mark.label) for mark in view.map.marks][0] == ("S1_D1", "30.0")
    assert view.map.marks[0].tooltip == "S1_D1 · 30.0 mm"


def test_without_positions_the_card_says_how_to_set_them() -> None:
    view = positions_view(replace(INFO, montage=None), PositionsFacts("01", None, 0))

    assert (view.origin, view.can_edit, view.edit_note, view.replaces) == (
        NONE,
        False,
        EDIT_NOTE,
        "",
    )
    assert view.map.layout is None


def test_pairs_without_positions_are_named() -> None:
    partial = Montage(
        ((0.0, 0.0, 0.0), (100.0, 0.0, 0.0)), ((30.0, 0.0, 0.0), (130.0, 0, 0)), ("S1_D1", "S2_D2")
    )

    view = positions_view(replace(INFO, montage=partial), PositionsFacts("01", FILE, 1))

    assert view.missing == "No positions for S3_D3, S4_D4"
    assert [mark.pair for mark in view.map.marks] == ["S1_D1", "S2_D2"]
    assert view.replaces == "Replaces sub-01's positions, used by its 1 run."
