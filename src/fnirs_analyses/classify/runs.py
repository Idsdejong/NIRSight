"""Prepared runs: a recording on the session axis with its baseline window and quality flags.

Training and evaluation both start here, so a run is prepared the same way for fitting and for
replay. The flags come from a ``QualityTracker`` fed the whole run, which freezes them as a
session does.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from fnirs_analyses.analysis.quality import DEFAULT_THRESHOLDS, QualityThresholds
from fnirs_analyses.analysis.quality_tracker import BaselineQuality, QualityTracker
from fnirs_analyses.core.baseline import BaselineRule, BaselineWindow, resolve
from fnirs_analyses.core.protocol import Protocol
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.core.triggers import Trigger
from fnirs_analyses.processing.base import PipelineContext, StageUnavailable


@dataclass(frozen=True, slots=True, eq=False)
class PreparedRun:
    """A run ready for training or replay.

    - ``recording``: on the session axis (s since its first sample), triggers moved with it.
    - ``rule``: the baseline rule; ``window`` the baseline it resolved to from the run's triggers.
    - ``flags``: the baseline quality flags as a session freezes them; None when quality is
      unavailable for this data.
    - ``participant_age_years`` and ``processing_sample_rate_hz``: as the session settings; a
      bundle stores neither.
    """

    recording: Recording
    rule: BaselineRule
    window: BaselineWindow
    flags: BaselineQuality | None
    participant_age_years: int | None = None
    processing_sample_rate_hz: float | None = None

    @property
    def name(self) -> str:
        """Return the recording's name."""
        return self.recording.name

    def context(self) -> PipelineContext:
        """Return the pipeline context of the run with its baseline window."""
        recording = self.recording
        return PipelineContext(
            recording.channels,
            recording.sfreq,
            recording.montage,
            self.window,
            self.participant_age_years,
            self.processing_sample_rate_hz,
        )


def on_session_axis(recording: Recording) -> Recording:
    """Return the recording with its times and triggers in s since its first sample."""
    origin = float(recording.times[0])
    return replace(
        recording,
        times=recording.times - origin,
        triggers=tuple(Trigger(t.time - origin, t.value) for t in recording.triggers),
    )


def prepare_run(
    recording: Recording,
    protocol: Protocol | None,
    rule: BaselineRule,
    thresholds: QualityThresholds = DEFAULT_THRESHOLDS,
    *,
    participant_age_years: int | None = None,
    processing_sample_rate_hz: float | None = None,
) -> PreparedRun:
    """Return the run on the session axis with its baseline window and flags.

    The age and the processing sample rate go to the pipeline, as the session settings do. Raise
    ``ValueError`` naming the run when its baseline can't be resolved.
    """
    shifted = on_session_axis(recording)
    window = resolve(rule, 0.0, shifted.triggers, protocol)
    if window is None:
        against = "" if protocol is None else f" against protocol {protocol.name}"
        raise ValueError(
            f"{recording.name}: the baseline ({rule.describe()}) can't be resolved; check the "
            f"run's triggers{against} or use another rule"
        )
    return PreparedRun(
        shifted,
        rule,
        window,
        _baseline_flags(shifted, window, thresholds),
        participant_age_years,
        processing_sample_rate_hz,
    )


def _baseline_flags(
    recording: Recording, window: BaselineWindow, thresholds: QualityThresholds
) -> BaselineQuality | None:
    """Return the run's frozen baseline flags; None when quality is unavailable for this data."""
    try:
        tracker = QualityTracker(recording.channels, recording.sfreq, window, thresholds)
    except StageUnavailable:
        return None
    tracker.push(recording.times, recording.intensities)
    return tracker.baseline
