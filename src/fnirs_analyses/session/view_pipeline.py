"""The view pipeline: the pipeline behind the views, with the history of each processed tap.

Building one replays the raw history in one push (causality rule 5), so it equals a live run with
its preset and baseline window from the start; after that the session pushes each step's new rows.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

import numpy as np

from fnirs_analyses.core.history import History
from fnirs_analyses.processing.base import PipelineContext
from fnirs_analyses.processing.pipeline import Pipeline, Tap
from fnirs_analyses.processing.presets import Preset


class ViewPipeline:
    """The view pipeline and the history of each processed tap.

    ``histories`` holds the available taps after ``"raw"``: the raw tap is the session's raw
    history, so it isn't stored twice. Building it raises ``NotImplementedError`` for a preset with
    placeholder methods.
    """

    def __init__(self, preset: Preset, context: PipelineContext, raw: History) -> None:
        self.pipeline = Pipeline.build(preset, context)
        self.histories: Mapping[Tap, History] = MappingProxyType(
            {tap: History(len(self.pipeline.tap(tap).channels)) for tap in self.pipeline.taps[1:]}
        )
        self.push(raw.times, raw.values)

    def push(self, times: np.ndarray, values: np.ndarray) -> None:
        """Run raw ``times (k,)`` and ``values (k, n_channels)`` through; append each tap's rows."""
        rows = self.pipeline.push(times, values)
        for tap, history in self.histories.items():
            history.append(times, rows[tap])
