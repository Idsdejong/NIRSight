"""The tabs of the main window, in ui.md's order, as a registry from title to factory.

To add a tab: a view-model function in ``app/views/``, a ``Tab`` subclass here built from a
``TabContext``, and an entry in ``TABS`` (replacing its placeholder). Only the visible tab gets
snapshots.
"""

from __future__ import annotations

from collections.abc import Callable

from fnirs_analyses.app.tabs.base import PlaceholderTab, Tab, TabContext
from fnirs_analyses.app.tabs.classify import ClassifyTab
from fnirs_analyses.app.tabs.quality import QualityTab
from fnirs_analyses.app.tabs.session import SessionTab
from fnirs_analyses.app.tabs.signals import SignalsTab

TabFactory = Callable[[TabContext], Tab]


def _placeholder(title: str, text: str, milestone: str) -> TabFactory:
    return lambda context: PlaceholderTab(title, text, milestone)


TABS: dict[str, TabFactory] = {
    "Session": SessionTab,
    "Signals": SignalsTab,
    "Pipeline": _placeholder(
        "Pipeline",
        "The processing presets: stages, methods and parameters, and saving your own.",
        "M10.3",
    ),
    "Quality": QualityTab,
    "Response": _placeholder(
        "Response",
        "The GLM response map with the top channels, the model fit and the event average.",
        "M12",
    ),
    "Classify": ClassifyTab,
}
