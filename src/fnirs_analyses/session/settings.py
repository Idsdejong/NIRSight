"""Session settings: what a session runs with. Commands replace them while it runs.

The recorder stores their components in session.json and the protocol/preset/montage sidecars.
"""

from __future__ import annotations

from dataclasses import dataclass

from fnirs_analyses.analysis.quality import DEFAULT_THRESHOLDS, QualityThresholds
from fnirs_analyses.core.baseline import BaselineRule, FirstSeconds
from fnirs_analyses.core.montage import Montage
from fnirs_analyses.core.protocol import Protocol
from fnirs_analyses.processing.base import check_participant_age, check_ts_sample_rate
from fnirs_analyses.processing.presets import REFERENCE, Preset


@dataclass(frozen=True, slots=True)
class SessionSettings:
    """The settings a session runs with; commands replace them while it runs.

    - ``protocol``: names and roles of trigger values; None shows raw values.
    - ``baseline_rule``: the OD reference and the quality flags.
    - ``view_preset``: the processing behind the views.
    - ``thresholds``: when quality flags a pair.
    - ``montage``: positions for a source without them (a stream); a source's own positions win.
    - ``participant_age_years``: for TS's DPF; None when unknown, which TS takes as 0.
    - ``ts_sample_rate_hz``: TS's saved "SamplingRate" setting, which ``ts`` methods use; None
      means the source's rate.
    """

    protocol: Protocol | None = None
    baseline_rule: BaselineRule = FirstSeconds()
    view_preset: Preset = REFERENCE
    thresholds: QualityThresholds = DEFAULT_THRESHOLDS
    montage: Montage | None = None
    participant_age_years: int | None = None
    ts_sample_rate_hz: float | None = None

    def __post_init__(self) -> None:
        check_participant_age(self.participant_age_years)
        check_ts_sample_rate(self.ts_sample_rate_hz)


DEFAULT_SETTINGS = SessionSettings()
