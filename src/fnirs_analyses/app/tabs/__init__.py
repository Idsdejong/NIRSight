"""The tabs of the main window, in docs/program/ui.md's order, as a registry from title to factory.

To add a tab: a view-model function in ``app/views/``, a ``Tab`` subclass here built from a
``TabContext``, and an entry in ``TABS``. Only the visible tab gets snapshots.
"""

from __future__ import annotations

from collections.abc import Callable

from fnirs_analyses.app.tabs.base import Tab, TabContext
from fnirs_analyses.app.tabs.classify import ClassifyTab
from fnirs_analyses.app.tabs.experiment import ExperimentTab
from fnirs_analyses.app.tabs.pipeline import PipelineTab
from fnirs_analyses.app.tabs.quality import QualityTab
from fnirs_analyses.app.tabs.response import ResponseTab
from fnirs_analyses.app.tabs.session import SessionTab
from fnirs_analyses.app.tabs.signals import SignalsTab

TabFactory = Callable[[TabContext], Tab]


TABS: dict[str, TabFactory] = {
    "Session": SessionTab,
    "Signals": SignalsTab,
    "Pipeline": PipelineTab,
    "Quality": QualityTab,
    "Response": ResponseTab,
    "Classify": ClassifyTab,
    "Experiment": ExperimentTab,
}
