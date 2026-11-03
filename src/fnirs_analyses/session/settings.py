"""Session settings: what a session runs with. Commands replace them while it runs.

Facts about the recording (positions, the participant's age) aren't settings: they come with the
source (``SourceInfo``).
"""

from __future__ import annotations

from dataclasses import dataclass

from fnirs_analyses.analysis.quality import DEFAULT_THRESHOLDS, QualityThresholds
from fnirs_analyses.analysis.response.settings import DEFAULT_RESPONSE, ResponseSettings
from fnirs_analyses.core.baseline import BaselineRule, FirstSeconds
from fnirs_analyses.core.events import MarkerMap
from fnirs_analyses.processing.base import check_processing_sample_rate
from fnirs_analyses.processing.presets import REFERENCE, Preset


@dataclass(frozen=True, slots=True)
class SessionSettings:
    """The settings a session runs with; commands replace them while it runs.

    - ``markers``: the marker map, names and roles of marker values; unmapped values show raw.
    - ``baseline_rule``: the OD reference and the quality flags.
    - ``view_preset``: the processing behind the views.
    - ``thresholds``: when quality flags a pair.
    - ``processing_sample_rate_hz``: the rate the per-sample methods count samples with; None
      means the source's rate.
    - ``response``: the Response GLM's confounds, serial correlation, refit interval and contrast
      pages.
    """

    markers: MarkerMap = MarkerMap()
    baseline_rule: BaselineRule = FirstSeconds()
    view_preset: Preset = REFERENCE
    thresholds: QualityThresholds = DEFAULT_THRESHOLDS
    processing_sample_rate_hz: float | None = None
    response: ResponseSettings = DEFAULT_RESPONSE

    def __post_init__(self) -> None:
        check_processing_sample_rate(self.processing_sample_rate_hz)


DEFAULT_SETTINGS = SessionSettings()
