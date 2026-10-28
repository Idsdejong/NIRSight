"""Session settings: what a session runs with. Commands replace them while it runs.

They have no file of their own yet; ``to_dict()`` comes when a recording's sidecar stores them.
"""

from __future__ import annotations

from dataclasses import dataclass

from fnirs_analyses.analysis.quality import DEFAULT_THRESHOLDS, QualityThresholds
from fnirs_analyses.core.baseline import BaselineRule, FirstSeconds
from fnirs_analyses.core.montage import Montage
from fnirs_analyses.core.protocol import Protocol
from fnirs_analyses.processing.presets import REFERENCE, Preset


@dataclass(frozen=True, slots=True)
class SessionSettings:
    """The settings a session runs with; commands replace them while it runs.

    - ``protocol``: names and roles of trigger values; None shows raw values.
    - ``baseline_rule``: the OD reference and the quality flags.
    - ``view_preset``: the processing behind the views.
    - ``thresholds``: when quality flags a pair.
    - ``montage``: positions for a source without them (a stream); a source's own positions win.
    """

    protocol: Protocol | None = None
    baseline_rule: BaselineRule = FirstSeconds()
    view_preset: Preset = REFERENCE
    thresholds: QualityThresholds = DEFAULT_THRESHOLDS
    montage: Montage | None = None


DEFAULT_SETTINGS = SessionSettings()
