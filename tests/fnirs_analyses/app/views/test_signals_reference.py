"""S01R1 signal hover and quality values, frozen independently of the design mockup."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from fnirs_analyses.app.views.pairs import PairSelection, select
from fnirs_analyses.app.views.quality import quality_view
from fnirs_analyses.app.views.signals.choice import SignalsChoice
from fnirs_analyses.app.views.signals.hover import hover_view
from fnirs_analyses.app.views.signals.plots import plots_view
from fnirs_analyses.app.views.signals.triggers import triggers_view
from fnirs_analyses.core.baseline import ProtocolBaseline
from fnirs_analyses.core.protocol import load_protocol
from fnirs_analyses.formats import read_recording
from fnirs_analyses.session.settings import SessionSettings
from tests.fnirs_analyses import helpers

pytestmark = pytest.mark.data

DESIGN_PAIRS = ("S2_D2", "S2_D4", "S1_D1", "S2_D1", "S13_D15", "S6_D4")


def test_reference_hover_and_trigger_card(s01_nirs: Callable[[int], Path]) -> None:
    recording = read_recording(s01_nirs(1))
    protocol = load_protocol(helpers.REPO_ROOT / "protocols/finger_tapping_2025.json")
    snapshot = helpers.session_at(recording, 141, SessionSettings(protocol, ProtocolBaseline()))
    selection = select(PairSelection(), DESIGN_PAIRS)
    plots = plots_view(snapshot, SignalsChoice(), selection)
    hover = hover_view(snapshot, plots, 118)
    assert hover.title == "118.0 s · 7 · little"
    assert hover.x == pytest.approx(118.016)
    assert [row.values for row in hover.rows] == [
        ("0.059", "-0.014"),
        ("0.059", "-0.019"),
        ("0.036", "-0.013"),
        ("0.070", "-0.046"),
        ("0.085", "-0.029"),
        ("0.022", "0.005"),
    ]
    triggers = triggers_view(snapshot).table
    assert triggers.footer == "4 earlier"
    assert [row.cells[0].text for row in triggers.rows] == [
        "140.0 s",
        "130.0 s",
        "120.1 s",
        "110.1 s",
        "100.1 s",
        "90.1 s",
        "79.9 s",
        "69.9 s",
        "59.9 s",
        "49.9 s",
    ]


def test_reference_quality(s01_nirs: Callable[[int], Path]) -> None:
    recording = read_recording(s01_nirs(1))
    protocol = load_protocol(helpers.REPO_ROOT / "protocols/finger_tapping_2025.json")
    snapshot = helpers.session_at(recording, 60, SessionSettings(protocol, ProtocolBaseline()))
    view = quality_view(snapshot, PairSelection())
    assert [tile.number for tile in view.counts] == ["47", "1", "0"]
    assert view.row_pairs[0] == "S3_D3"
    assert [cell.text for cell in view.table.rows[0].cells[:3]] == ["S3_D3", "check", "0.69"]
    assert (
        view.context == "48 channels · flags fixed at 20.0 s from the session baseline (78 samples)"
    )
