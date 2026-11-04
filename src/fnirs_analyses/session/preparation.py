"""What a session prepares from a recording's raw data, for the session and for offline tools.

A session puts its chunks on the session axis (``Intake``), resolves the baseline window from the
rule and the markers (``resolve_window``), freezes the quality flags at the baseline's end
(``build_tracker``) and runs its preset over the raw history (``ViewPipeline`` in the context of
``pipeline_context``). It does so step by step as data arrive.

``prepare_run`` does the same in one go for a whole recording, and ``process_run`` runs a preset
over the result. They call the functions the session calls, so what they return equals a session
that has received every sample, and there is no second copy of what a session does that could
drift from it.

Processing is the expensive step and depends only on the prepared run, the preset and the
processing rate, so a caller may keep ``process_run``'s result and cut many feature sets from it.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property

import numpy as np

from fnirs_analyses.analysis.quality_tracker import BaselineQuality, QualityTracker
from fnirs_analyses.classify.model import RecordingRef
from fnirs_analyses.core.baseline import BaselineWindow, resolve
from fnirs_analyses.core.events import Marker
from fnirs_analyses.core.history import History
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.processing.base import Described, PipelineContext, StageUnavailable
from fnirs_analyses.processing.presets import Preset
from fnirs_analyses.session.intake import Intake
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.view_pipeline import ViewPipeline
from fnirs_analyses.sources.base import Chunk


def resolve_window(settings: SessionSettings, intake: Intake) -> BaselineWindow | None:
    """Return the baseline window of what ``intake`` holds; None while its bounds are unknown."""
    raw = intake.raw
    first_time = float(raw.times[0]) if len(raw) else None
    return resolve(settings.baseline_rule, first_time, intake.markers.markers, settings.markers)


def pipeline_context(
    source: Described, window: BaselineWindow | None, settings: SessionSettings
) -> PipelineContext:
    """Return the context a session builds its pipelines in, for a source or a recording."""
    return PipelineContext.of(source, window, settings.processing_sample_rate_hz)


def build_tracker(
    source: Described,
    window: BaselineWindow | None,
    settings: SessionSettings,
    raw: History,
) -> QualityTracker:
    """Return a quality tracker for ``window``, pushed the raw history.

    Raise ``StageUnavailable`` for data quality can't score.
    """
    tracker = QualityTracker(source.channels, source.sfreq, window, settings.thresholds)
    tracker.push(raw.times, raw.values)
    return tracker


# slots stay off for the cached property.
@dataclass(frozen=True, eq=False)
class PreparedRun:
    """A recording as a session holds it once every sample has arrived.

    - ``recording``: as it was read, on its own clock; its channels, rate, positions and age.
    - ``settings``: what it was prepared with; the marker map, baseline rule and thresholds.
    - ``raw``: the session axis (s since the first sample) and the raw values.
    - ``markers``: raw values on the session axis, in time order.
    - ``baseline``: the baseline window on the session axis.
    - ``flags``: the frozen flags; None when quality is unavailable for this data, or the run
      ends before the baseline does.
    - ``ref``: the recording in its dataset; None for one in no dataset.
    """

    recording: Recording
    settings: SessionSettings
    raw: History
    markers: tuple[Marker, ...]
    baseline: BaselineWindow
    flags: BaselineQuality | None
    ref: RecordingRef | None = None

    @cached_property
    def translated_markers(self) -> tuple[Marker, ...]:
        """Return the markers with their values replaced by their names in the marker map."""
        return self.settings.markers.translate(self.markers)


def prepare_run(
    recording: Recording, settings: SessionSettings, ref: RecordingRef | None = None
) -> PreparedRun:
    """Return ``recording`` as a session holds it once every sample has arrived.

    The preset and the processing rate in ``settings`` aren't read: ``process_run`` takes them.
    Raise ``ValueError`` when the baseline can't be resolved.
    """
    intake = Intake(len(recording.channels), recording.sfreq)
    intake.receive(
        Chunk(
            recording.times,
            recording.intensities,
            np.array([marker.time for marker in recording.markers], dtype=np.float64),
            np.array([marker.value for marker in recording.markers], dtype=np.str_),
        )
    )
    window = resolve_window(settings, intake)
    if window is None:
        name = recording.name if ref is None else ref.describe()
        raise ValueError(
            f"{name}: the baseline ({settings.baseline_rule.describe()}) can't be resolved from "
            "its markers; check them or use another rule"
        )
    return PreparedRun(
        recording,
        settings,
        intake.raw,
        intake.markers.markers,
        window,
        _flags(recording, window, settings, intake.raw),
        ref,
    )


def process_run(
    prepared: PreparedRun, preset: Preset, processing_sample_rate_hz: float | None = None
) -> ViewPipeline:
    """Return the run through ``preset``, each tap's history as a session's view holds it.

    ``processing_sample_rate_hz`` is the rate the per-sample methods count with (None: the
    source's). Raise ``NotImplementedError`` for a preset with placeholder methods.
    """
    context = PipelineContext.of(prepared.recording, prepared.baseline, processing_sample_rate_hz)
    return ViewPipeline(preset, context, prepared.raw)


def _flags(
    recording: Recording, window: BaselineWindow, settings: SessionSettings, raw: History
) -> BaselineQuality | None:
    try:
        return build_tracker(recording, window, settings, raw).baseline
    except StageUnavailable:
        return None
