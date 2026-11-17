"""Session: the engine. One synchronous ``step()`` applies commands, drains the feed, processes, and
``snapshot()`` publishes a frozen view of the result.

The invariant behind every step: each processed tap equals the view preset's pipeline, built with
the current baseline window, run over the whole raw history (causality rule 5). The window is
resolved again every step, so a late marker, a marker-map change under the marker rule, a rule
change and the first sample are one code path: a window change rebuilds the view pipeline and the
quality tracker from the raw history; otherwise only the step's new rows are pushed, which chunk
invariance makes equal. A view-preset or a positions change rebuilds the view pipeline only,
since quality uses the raw intensities. A marker-map change that keeps the window only relabels,
and rescores the model. The response tracker refits the GLM on the fitted Hb tap every few
seconds of data, on its own worker thread, and at once after a recompute or a marker change.
A live session's capture writes the step's new raw rows and markers before they are processed.
After processing, the model slot checks, builds or pushes the loaded model's LiveModel, which
classifies the view pipeline's tap: what is shown is what is classified. A step
receives at most ``MAX_STEP_SECONDS`` of data, so a large backlog (after a seek) is processed over
several short steps.

The session has no threads; ``SessionRunner`` runs it on one, and tests call ``step()`` directly.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import replace
from types import MappingProxyType

import numpy as np

from fnirs_analyses.analysis.quality import QualityMetrics
from fnirs_analyses.analysis.quality_tracker import QualityTracker
from fnirs_analyses.analysis.response.settings import ResponseSettings
from fnirs_analyses.analysis.response.tracker import ResponseTracker
from fnirs_analyses.classify.model import RecordingRef, load_model
from fnirs_analyses.core.baseline import BaselineWindow
from fnirs_analyses.core.channels import pairs
from fnirs_analyses.core.montage import Montage
from fnirs_analyses.processing.base import PipelineContext, StageUnavailable
from fnirs_analyses.processing.pipeline import Pipeline, Tap
from fnirs_analyses.processing.presets import Preset
from fnirs_analyses.session.capture import Capture
from fnirs_analyses.session.commands import (
    Command,
    LoadModel,
    Pause,
    Resume,
    Seek,
    SetBaselineRule,
    SetMarkers,
    SetPositions,
    SetPredictAlways,
    SetProcessingSampleRate,
    SetResponse,
    SetSpeed,
    SetViewPreset,
    StopModel,
)
from fnirs_analyses.session.intake import Intake
from fnirs_analyses.session.messages import MessageLog
from fnirs_analyses.session.model_slot import ModelSlot
from fnirs_analyses.session.notes import EventNotes
from fnirs_analyses.session.pending import PendingChunks
from fnirs_analyses.session.preparation import build_tracker, pipeline_context, resolve_window
from fnirs_analyses.session.settings import DEFAULT_SETTINGS, SessionSettings
from fnirs_analyses.session.snapshot import BaselineStatus, Level, QualityStatus, Snapshot, TapView
from fnirs_analyses.session.stream_status import stream_status
from fnirs_analyses.session.view_pipeline import ViewPipeline
from fnirs_analyses.sources.base import ChunkFeed, FeedStatus, SourceInfo
from fnirs_analyses.sources.file import FileSource, Progress
from fnirs_analyses.sources.lsl import LslSource

NOW_REFRESH_SECONDS = 1.0  # "now" quality is refreshed at most once per second of data
MAX_STEP_SECONDS = 30.0  # data received per step; keeps steps short while catching up


class Session:
    """The engine: one synchronous step applies commands, drains the feed and processes.

    Every processed tap always equals the view preset's pipeline, built with the current baseline
    window, run over the whole raw history. ``transport`` is the file source behind the feed, for
    pause, speed and seeking; without it those commands give a warning. ``capture`` writes the
    raw samples and markers of a live session as they arrive. ``recording_ref`` is the dataset
    recording a file replay plays, so a model never predicts over time it was trained on; None
    for a stream or a recording in no dataset. ``clock`` is the feed's clock, which stamps chunk
    arrivals; the model's lag is measured on it. ``background_fits`` fits the Response GLM on a
    worker thread; without it (tests) each fit runs inside ``step()``. Owns the feed, the capture
    and the GLM worker and closes them.

    A view preset with placeholder methods raises ``NotImplementedError`` here; later, through
    ``SetViewPreset``, it gives a warning instead.
    """

    def __init__(
        self,
        feed: ChunkFeed,
        settings: SessionSettings = DEFAULT_SETTINGS,
        *,
        transport: FileSource | None = None,
        link: LslSource | None = None,
        capture: Capture | None = None,
        recording_ref: RecordingRef | None = None,
        clock: Callable[[], float] = time.monotonic,
        background_fits: bool = True,
    ) -> None:
        self._feed = feed
        self._recording_ref = recording_ref
        self._capture = capture
        self._closed = False
        self._settings = settings
        self._transport = transport
        self._link = link
        self._clock = clock
        self._info = feed.info
        info = feed.info
        self._intake = Intake(len(info.channels), info.sfreq)
        self._pending = PendingChunks(max(1, round(MAX_STEP_SECONDS * info.sfreq)))
        self._window: BaselineWindow | None = None
        self._feed_status = FeedStatus()
        self._progress: Progress | None = None if transport is None else transport.progress
        self._messages = MessageLog()
        self._model: ModelSlot | None = None
        self._predict_always = False
        self._notes = EventNotes(self._post)
        self._quality_unavailable: str | None = None
        self._now: tuple[float, QualityMetrics | None] | None = None
        self._view = ViewPipeline(settings.view_preset, self._context(), self._intake.raw)
        self._notes.unavailable(self._view.pipeline.unavailable)
        self._tracker = self._build_tracker()
        self._response = ResponseTracker(settings.response, background=background_fits)

    @property
    def info(self) -> SourceInfo:
        """Return what the source provides, with the positions ``SetPositions`` set."""
        return self._info

    @property
    def settings(self) -> SessionSettings:
        """Return the settings as the commands so far have left them."""
        return self._settings

    @property
    def pipeline(self) -> Pipeline:
        """Return the current view pipeline; a window or view-preset change replaces it."""
        return self._view.pipeline

    @property
    def behind(self) -> bool:
        """Return whether drained chunks wait for a later step."""
        return len(self._pending) > 0

    def step(self, commands: Sequence[Command] = ()) -> None:
        """Apply ``commands``, drain the feed, then process the new samples, at most
        ``MAX_STEP_SECONDS`` of them; the rest waits for the next step.

        Raise ``ValueError`` when a source delivers times that don't increase, and pass on the
        capture's write errors.
        """
        for command in commands:
            self._apply(command)
        raw = self._intake.raw
        start = len(raw)
        self._pending.add(self._feed.drain())
        markers = [self._intake.receive(chunk) for chunk in self._pending.take()]
        if self._capture is not None and markers:
            self._capture.write(
                raw.times[start:],
                raw.values[start:],
                np.concatenate([times for times, _ in markers]),
                np.concatenate([values for _, values in markers]),
            )
        self._read_input_status()
        window = resolve_window(self._settings, self._intake)
        if window != self._window:
            self._change_window(window)
        else:
            self._process(start)
        self._update_model(start)
        self._update_response()
        self._notes.changes(
            None if self._tracker is None else self._tracker.baseline,
            self._feed_status,
            len(self._intake.raw),
        )

    def snapshot(self) -> Snapshot:
        """Return the state after the last step, as views and frozen objects."""
        pipeline = self._view.pipeline
        last_time = self._intake.raw.last_time
        window = self._window
        markers = self._intake.markers.markers
        model = self._model
        return Snapshot(
            source=self.info,
            settings=self._settings,
            stream=stream_status(
                self._intake,
                self._feed_status,
                self._progress,
                now=self._clock(),
                clock_offset_seconds=(
                    None if self._link is None else self._link.clock_offset_seconds
                ),
            ),
            baseline=BaselineStatus(
                window=window,
                complete=window is not None and last_time is not None and last_time >= window.end,
            ),
            taps=self._tap_views(),
            unavailable_taps=pipeline.unavailable,
            markers=markers,
            quality=QualityStatus(
                baseline=None if self._tracker is None else self._tracker.baseline,
                now=self._now_quality(),
                unavailable=self._quality_unavailable,
            ),
            response=self._response.status(),
            model=None if model is None else model.status(self._settings.markers, markers),
            messages=self._messages.messages,
            capture=None if self._capture is None else self._capture.status(),
        )

    def close(self) -> None:
        """Close the capture, the feed and with it the source, and the GLM worker; safe to call
        again."""
        if self._closed:
            return
        self._closed = True
        self._response.close()
        try:
            if self._capture is not None:
                self._capture.close()
        finally:
            self._feed.close()

    # commands

    def _apply(self, command: Command) -> None:
        match command:
            case SetMarkers(markers=markers):
                self._settings = replace(self._settings, markers=markers)
                self._post(Level.INFO, f"Marker map: {len(markers.entries)} value(s) mapped")
            case SetResponse(settings=response):
                self._settings = replace(self._settings, response=response)
                self._response.set_settings(response)
                self._post(Level.INFO, f"Response GLM: {_describe_response(response)}")
            case SetPositions(montage=montage):
                self._set_positions(montage)
            case SetBaselineRule(rule=rule):
                self._settings = replace(self._settings, baseline_rule=rule)
                self._post(Level.INFO, f"Baseline rule: {rule.describe()}")
            case SetViewPreset(preset=preset):
                self._set_view_preset(preset)
            case SetProcessingSampleRate(rate_hz=rate):
                described = f"the source's {self.info.sfreq:g}" if rate is None else f"{rate:g}"
                self._recompute(
                    f"Processing sample rate {described} Hz", processing_sample_rate_hz=rate
                )
            case Pause() | Resume() | SetSpeed() | Seek() if self._transport is None:
                self._post(Level.WARNING, "Only a file replay can pause, seek or change speed")
            case Pause():
                self._transport.pause()
            case Resume():
                self._transport.resume()
            case SetSpeed(speed=speed):
                self._transport.set_speed(speed)
            case Seek(position_seconds=position):
                self._seek(position)
            case LoadModel(path=path):
                self._load_model(path)
            case StopModel() if self._model is None:
                self._post(Level.WARNING, "No model to stop")
            case StopModel():
                self._model.stop()
                self._post(Level.INFO, "Model stopped")
            case SetPredictAlways(always=always):
                self._predict_always = always
                if self._model is not None:
                    self._model.set_predict_always(always)
                self._post(
                    Level.INFO,
                    "Model predicts every window"
                    if always
                    else "Model predicts during trials only (with markers)",
                )
            case _:
                raise ValueError(f"Unknown command {command!r}; add a case in Session._apply()")

    def _set_view_preset(self, preset: Preset) -> None:
        try:
            view = ViewPipeline(preset, self._context(), self._intake.raw)
        except NotImplementedError as error:
            self._post(Level.WARNING, str(error))
            return
        self._view = view
        self._response.refit()
        self._settings = replace(self._settings, view_preset=preset)
        n_samples = len(self._intake.raw)
        self._post(Level.INFO, f"View preset {preset.name}; recomputed {n_samples} samples")
        self._notes.unavailable(self._view.pipeline.unavailable)

    def _set_positions(self, montage: Montage) -> None:
        missing = montage.missing(pairs(self.info.channels))
        if missing:
            self._post(
                Level.WARNING,
                f"Positions miss {', '.join(missing)}; the positions in use stay",
            )
            return
        self._info = replace(self._info, montage=montage)
        if self._capture is not None:
            self._capture.set_montage(montage)
        self._view = ViewPipeline(self._settings.view_preset, self._context(), self._intake.raw)
        self._response.refit()
        n_pairs = len(montage.pairs)
        self._post(
            Level.INFO,
            f"Positions of {n_pairs} pairs; recomputed {len(self._intake.raw)} samples",
        )
        self._notes.unavailable(self._view.pipeline.unavailable)

    def _recompute(self, change: str, **settings: object) -> None:
        """Change settings the pipelines read and recompute the view; the model follows."""
        self._settings = replace(self._settings, **settings)
        self._view = ViewPipeline(self._settings.view_preset, self._context(), self._intake.raw)
        self._response.refit()
        self._post(Level.INFO, f"{change}; recomputed {len(self._intake.raw)} samples")
        self._notes.unavailable(self._view.pipeline.unavailable)

    def _seek(self, position: float) -> None:
        self._transport.seek(position)
        if self._transport.progress.seek_to_seconds is None:
            self._post(
                Level.WARNING,
                f"Seek to {position:.1f} s: the replay is past it; a new session replays up to an "
                "earlier time",
            )
        else:
            self._post(Level.INFO, f"Seek to {position:.1f} s: every sample up to it is processed")

    def _load_model(self, path: str) -> None:
        try:
            model = load_model(path)
        except (OSError, ValueError) as error:
            self._post(Level.ERROR, f"Could not load model {path}: {error}")
            return
        self._model = ModelSlot(
            model,
            path,
            self._post,
            recording=self._recording_ref,
            length_seconds=self.info.length_seconds,
            has_markers=self.info.marker_source is not None,
            predict_always=self._predict_always,
        )
        info = model.info
        names = " vs ".join(info.classes.names)
        self._post(Level.INFO, f"Model {info.name} loaded: {names}, {info.algorithm}")

    # processing

    def _read_input_status(self) -> None:
        """Read the replay's progress and then the feed status, for this step's snapshot.

        The reader keeps polling, so these two only agree when read together and in this order: a
        seek the progress calls over then has its last samples in the feed status, and with no
        backlog every sample up to the seek's position has been received.
        """
        if self._transport is not None:
            self._progress = self._transport.progress
        self._feed_status = self._pending.status(self._feed.status())

    def _context(self) -> PipelineContext:
        return pipeline_context(self.info, self._window, self._settings)

    def _change_window(self, window: BaselineWindow | None) -> None:
        """Rebuild the view pipeline and the quality tracker for ``window`` from the raw history."""
        previous, self._window = self._window, window
        self._view = ViewPipeline(self._settings.view_preset, self._context(), self._intake.raw)
        self._notes.unavailable(self._view.pipeline.unavailable)
        self._tracker = self._build_tracker()
        self._response.refit()
        self._now = None
        if window is None:
            self._post(
                Level.WARNING,
                "Baseline unknown again; OD and quality flags stay empty until it resolves",
            )
        elif previous is None:
            self._post(Level.INFO, f"Baseline {window.describe()}")
        else:
            n_samples = len(self._intake.raw)
            self._post(
                Level.INFO,
                f"Baseline changed to {window.describe()}; recomputed {n_samples} samples",
            )

    def _build_tracker(self) -> QualityTracker | None:
        """Return a tracker for the current window, pushed the raw history; None if unavailable."""
        if self._quality_unavailable is not None:
            return None
        try:
            return build_tracker(self.info, self._window, self._settings, self._intake.raw)
        except StageUnavailable as error:
            self._quality_unavailable = str(error)
            self._post(Level.WARNING, f"Quality unavailable: {error}")
            return None

    def _process(self, start: int) -> None:
        """Push the raw rows from index ``start`` on to the view pipeline and the tracker."""
        raw = self._intake.raw
        if len(raw) == start:
            return
        times, values = raw.times[start:], raw.values[start:]
        self._view.push(times, values)
        if self._tracker is not None:
            self._tracker.push(times, values)

    def _update_response(self) -> None:
        """Hand the fitted Hb tap (filtered, else Hb) to the response tracker."""
        histories = self._view.histories
        tap = next((tap for tap in ("filtered", "hb") if tap in histories), None)
        if tap is None:
            reason = self._view.pipeline.unavailable.get("hb", "No Hb")
            self._response.unavailable(f"Needs Hb: {reason}")
            return
        history = histories[tap]
        self._response.update(
            history.times,
            history.values,
            self._view.pipeline.tap(tap).channels,
            self.info.sfreq,
            self._intake.markers.markers,
            self._settings.markers,
        )

    def _update_model(self, start: int) -> None:
        if self._model is None:
            return
        flags = None if self._tracker is None else self._tracker.baseline
        rule = self._settings.baseline_rule
        self._model.update(
            self._view, rule, flags, self._intake, start, self._clock(), self._settings.markers
        )

    # messages

    def _post(self, level: Level, text: str) -> None:
        self._messages.post(level, text, self._intake.raw.last_time)

    # snapshot parts

    def _tap_views(self) -> MappingProxyType[Tap, TapView]:
        pipeline = self._view.pipeline
        views = {}
        for tap in pipeline.taps:
            info = pipeline.tap(tap)
            history = self._view.history(tap)
            views[tap] = TapView(tap, info.channels, info.unit, history.times, history.values)
        return MappingProxyType(views)

    def _now_quality(self) -> QualityMetrics | None:
        """Return the "now" metrics, refreshed once ``NOW_REFRESH_SECONDS`` of data have passed."""
        last_time = self._intake.raw.last_time
        if self._tracker is None or last_time is None:
            return None
        if self._now is None or last_time - self._now[0] >= NOW_REFRESH_SECONDS:
            self._now = (last_time, self._tracker.now())
        return self._now[1]


def _describe_response(settings: ResponseSettings) -> str:
    """Return the GLM settings in a message: confounds, serial correlation and pages."""
    confounds = ["constant"]
    if settings.linear:
        confounds.append("linear")
    if settings.high_pass:
        confounds.append(f"high-pass {settings.high_pass_cutoff_hz:g} Hz")
    serial = "AR" if settings.serial_correlation else "no AR"
    pages = len(settings.pages) or 1
    return f"{', '.join(confounds)}; {serial}; {pages} contrast page{'s' if pages > 1 else ''}"
