"""Signals view: compose the pure sidebar, panels and diagnostic cards."""

from __future__ import annotations

from dataclasses import dataclass

from fnirs_analyses.app.views.common import Definition
from fnirs_analyses.app.views.pairs import PairSelection
from fnirs_analyses.app.views.signals.choice import SignalsChoice
from fnirs_analyses.app.views.signals.plots import PlotsView, plots_view
from fnirs_analyses.app.views.signals.sidebar import SignalsSidebarView, sidebar_view
from fnirs_analyses.app.views.signals.stream import stream_definitions
from fnirs_analyses.app.views.signals.triggers import TriggersView, triggers_view
from fnirs_analyses.session.snapshot import Snapshot


@dataclass(frozen=True, slots=True)
class SignalsView:
    """All parts of the Signals tab."""

    sidebar: SignalsSidebarView
    plots: PlotsView
    triggers: TriggersView
    stream: tuple[Definition, ...]


def signals_view(
    snapshot: Snapshot, choice: SignalsChoice, selection: PairSelection
) -> SignalsView:
    """Return the entire Signals view from a snapshot and app-only choices."""
    return SignalsView(
        sidebar_view(snapshot, choice, selection),
        plots_view(snapshot, choice, selection),
        triggers_view(snapshot),
        stream_definitions(snapshot),
    )
