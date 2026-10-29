"""Tests for session/settings.py: the defaults."""

from __future__ import annotations

from fnirs_analyses.analysis.quality import DEFAULT_THRESHOLDS
from fnirs_analyses.core.baseline import FirstSeconds
from fnirs_analyses.processing.presets import REFERENCE
from fnirs_analyses.session.settings import DEFAULT_SETTINGS


def test_the_defaults() -> None:
    assert DEFAULT_SETTINGS.protocol is None
    assert DEFAULT_SETTINGS.baseline_rule == FirstSeconds(20.0)
    assert DEFAULT_SETTINGS.view_preset is REFERENCE
    assert DEFAULT_SETTINGS.thresholds is DEFAULT_THRESHOLDS
    assert DEFAULT_SETTINGS.montage is None
    assert DEFAULT_SETTINGS.participant_age_years is None
    assert DEFAULT_SETTINGS.processing_sample_rate_hz is None
