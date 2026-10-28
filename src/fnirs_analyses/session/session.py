"""Session: the engine. One synchronous ``step()`` applies commands, drains the feed, processes, and
``snapshot()`` publishes a frozen view of the result.

The invariant behind every step: each processed tap equals the view preset's pipeline, built with
the current baseline window, run over the whole raw history (causality rule 5). The window is
resolved again every step, so a late marker, a protocol change under the protocol rule, a rule
change and the first sample are one code path: a window change rebuilds the view pipeline and the
quality tracker from the raw history; otherwise only the step's new rows are pushed, which chunk
invariance makes equal. A view-preset change rebuilds the view pipeline only, since quality uses
the raw intensities. A protocol change that keeps the window only relabels, and rescores the model.
After processing, the model slot checks, builds or pushes the loaded bundle's LiveModel. A step
receives at most ``MAX_STEP_SECONDS`` of data, so a large backlog (after a seek) is processed over
several short steps.

The session has no threads; ``SessionRunner`` runs it on one, and tests call ``step()`` directly.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import replace
from types import MappingProxyType

from fnirs_analyses.analysis.quality import QualityMetrics
from fnirs_analyses.analysis.quality_tracker import BaselineQuality, QualityTracker
from fnirs_analyses.classify.bundle import load_bundle
from fnirs_analyses.core.baseline import BaselineWindow, resolve
from fnirs_analyses.processing.base import PipelineContext, StageUnavailable
from fnirs_analyses.processing.pipeline import Pipeline, Tap
from fnirs_analyses.processing.presets import BUILT_IN_PRESETS, Preset
from fnirs_analyses.session.commands import (
    Command,
    LoadBundle,
    Pause,
    Resume,
    Seek,
    SetBaselineRule,
    SetProtocol,
    SetSpeed,
    SetViewPreset,
    StopModel,
)
from fnirs_analyses.session.intake import Intake
from fnirs_analyses.session.messages import MessageLog
from fnirs_analyses.session.model_slot import ModelSlot
from fnirs_analyses.session.pending import PendingChunks
from fnirs_analyses.session.settings import DEFAULT_SETTINGS, SessionSettings
from fnirs_analyses.session.snapshot import BaselineStatus, Level, QualityStatus, Snapshot, TapView
from fnirs_analyses.session.stream_status import stream_status
from fnirs_analyses.session.view_pipeline import ViewPipeline
from fnirs_analyses.sources.base import ChunkFeed, FeedStatus, SourceInfo
from fnirs_analyses.sources.file import FileSource

NOW_REFRESH_SECONDS = 1.0  # "now" quality is refreshed at most once per second of data
MAX_STEP_SECONDS = 30.0  # data received per step; keeps steps short while catching up


class Session:
    """The engine: one synchronous step applies commands, drains the feed and processes.

    Every processed tap always equals the view preset's pipeline, built with the current baseline
    window, run over the whole raw history. ``transport`` is the file source behind the feed, for
    pause, speed and seeking; without it those commands give a warning. ``clock`` is the feed's
    clock, which stamps chunk arrivals; the model's lag is measured on it. Owns the feed and
    closes it.

    A view preset with placeholder methods raises ``NotImplementedError`` here; later, through
    ``SetViewPreset``, it gives a warning instead.
    """

    def __init__(
        self,
        feed: ChunkFeed,
        settings: SessionSettings = DEFAULT_SETTINGS,
        *,
        transport: FileSource | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._feed = feed
        self._settings = settings
        self._transport = transport
        self._clock = clock
        info = feed.info
        self._intake = Intake(len(info.channels), info.sfreq)
        self._pending = PendingChunks(max(1, round(MAX_STEP_SECONDS * info.sfreq)))
        self._montage = info.montage if info.montage is not None else settings.montage
        self._window: BaselineWindow | None = None
        self._feed_status = FeedStatus()
        self._messages = MessageLog()
        self._model: ModelSlot | None = None
        self._unavailable_taps: dict[Tap, str] = {}
        self._quality_unavailable: str | None = None
        self._reported_flags: BaselineQuality | None = None
        self._reported_error: str | None = None
        self._reported_finished = False
        self._now: tuple[float, QualityMetrics | None] | None = None
        self._view = ViewPipeline(settings.view_preset, self._context(), self._intake.raw)
        self._note_unavailable_taps()
        self._tracker = self._build_tracker()

    @property
    def info(self) -> SourceInfo:
        """Return what the source provides."""
        return self._feed.info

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

        Raise ``ValueError`` when a source delivers times that don't increase.
        """
        for command in commands:
            self._apply(command)
        start = len(self._intake.raw)
        self._pending.add(self._feed.drain())
        for chunk in self._pending.take():
            self._intake.receive(chunk)
        self._feed_status = self._pending.status(self._feed.status())
        window = self._resolve_window()
        if window != self._window:
            self._change_window(window)
        else:
            self._process(start)
        self._update_model(start)
        self._note_changes()

    def snapshot(self) -> Snapshot:
        """Return the state after the last step, as views and frozen objects."""
        pipeline = self._view.pipeline
        last_time = self._intake.raw.last_time
        window = self._window
        triggers = self._intake.triggers.triggers
        model = self._model
        return Snapshot(
            source=self.info,
            settings=self._settings,
            presets=tuple(BUILT_IN_PRESETS.values()),
            stream=stream_status(self._intake, self._feed_status, self._transport),
            baseline=BaselineStatus(
                window=window,
                complete=window is not None and last_time is not None and last_time >= window.end,
            ),
            taps=self._tap_views(),
            unavailable_taps=pipeline.unavailable,
            triggers=triggers,
            quality=QualityStatus(
                baseline=None if self._tracker is None else self._tracker.baseline,
                now=self._now_quality(),
                unavailable=self._quality_unavailable,
            ),
            model=None
            if model is None
            else model.status(self._settings.protocol, triggers, self.info.marker_source),
            messages=self._messages.messages,
        )

    def close(self) -> None:
        """Close the feed, and with it the source."""
        self._feed.close()

    # commands

    def _apply(self, command: Command) -> None:
        match command:
            case SetProtocol(protocol=protocol):
                self._settings = replace(self._settings, protocol=protocol)
                if protocol is None:
                    self._post(Level.INFO, "No protocol: trigger values only")
                else:
                    self._post(Level.INFO, f"Protocol {protocol.name}")
            case SetBaselineRule(rule=rule):
                self._settings = replace(self._settings, baseline_rule=rule)
                self._post(Level.INFO, f"Baseline rule: {rule.describe()}")
            case SetViewPreset(preset=preset):
                self._set_view_preset(preset)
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
            case LoadBundle(path=path):
                self._load_bundle(path)
            case StopModel() if self._model is None:
                self._post(Level.WARNING, "No model to stop")
            case StopModel():
                self._model.stop()
                self._post(Level.INFO, "Model stopped")
            case _:
                raise ValueError(f"Unknown command {command!r}; add a case in Session._apply()")

    def _set_view_preset(self, preset: Preset) -> None:
        try:
            view = ViewPipeline(preset, self._context(), self._intake.raw)
        except NotImplementedError as error:
            self._post(Level.WARNING, str(error))
            return
        self._view = view
        self._settings = replace(self._settings, view_preset=preset)
        n_samples = len(self._intake.raw)
        self._post(Level.INFO, f"View preset {preset.name}; recomputed {n_samples} samples")
        self._note_unavailable_taps()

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

    def _load_bundle(self, path: str) -> None:
        try:
            bundle = load_bundle(path)
        except (OSError, ValueError) as error:
            self._post(Level.ERROR, f"Could not load bundle {path}: {error}")
            return
        self._model = ModelSlot(bundle, path, self._post)
        info = bundle.info
        self._post(Level.INFO, f"Bundle {info.name} loaded: {info.task.name}, {info.model_kind}")

    # processing

    def _context(self) -> PipelineContext:
        info = self.info
        return PipelineContext(info.channels, info.sfreq, self._montage, self._window)

    def _resolve_window(self) -> BaselineWindow | None:
        raw = self._intake.raw
        first_time = float(raw.times[0]) if len(raw) else None
        return resolve(
            self._settings.baseline_rule,
            first_time,
            self._intake.triggers.triggers,
            self._settings.protocol,
        )

    def _change_window(self, window: BaselineWindow | None) -> None:
        """Rebuild the view pipeline and the quality tracker for ``window`` from the raw history."""
        previous, self._window = self._window, window
        self._view = ViewPipeline(self._settings.view_preset, self._context(), self._intake.raw)
        self._note_unavailable_taps()
        self._tracker = self._build_tracker()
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
        info = self.info
        try:
            tracker = QualityTracker(
                info.channels, info.sfreq, self._window, self._settings.thresholds
            )
        except StageUnavailable as error:
            self._quality_unavailable = str(error)
            self._post(Level.WARNING, f"Quality unavailable: {error}")
            return None
        tracker.push(self._intake.raw.times, self._intake.raw.values)
        return tracker

    def _process(self, start: int) -> None:
        """Push the raw rows from index ``start`` on to the view pipeline and the tracker."""
        raw = self._intake.raw
        if len(raw) == start:
            return
        times, values = raw.times[start:], raw.values[start:]
        self._view.push(times, values)
        if self._tracker is not None:
            self._tracker.push(times, values)

    def _update_model(self, start: int) -> None:
        if self._model is None:
            return
        flags = None if self._tracker is None else self._tracker.baseline
        rule = self._settings.baseline_rule
        self._model.update(self._context(), rule, flags, self._intake, start, self._clock())

    # messages

    def _post(self, level: Level, text: str) -> None:
        self._messages.post(level, text, self._intake.raw.last_time)

    def _note_unavailable_taps(self) -> None:
        unavailable = dict(self._view.pipeline.unavailable)
        if unavailable and unavailable != self._unavailable_taps:
            # Pipeline.build gives every tap after the failing stage the same reason.
            reason = next(iter(unavailable.values()))
            self._post(Level.WARNING, f"Unavailable taps {', '.join(unavailable)}: {reason}")
        self._unavailable_taps = unavailable

    def _note_changes(self) -> None:
        """Post the events of this step: flags frozen, the feed failing, the source finishing."""
        flags = None if self._tracker is None else self._tracker.baseline
        if flags is not None and flags is not self._reported_flags:
            self._reported_flags = flags
            counts = ", ".join(f"{n} {flag}" for flag, n in flags.counts().items())
            self._post(Level.INFO, f"Quality flags from the baseline: {counts}")
        error = self._feed_status.error
        if error is not None and error != self._reported_error:
            self._reported_error = error
            self._post(Level.ERROR, f"Source stopped: {error}")
        if self._feed_status.exhausted and not self._reported_finished:
            self._reported_finished = True
            self._post(Level.INFO, f"Source finished after {len(self._intake.raw)} samples")

    # snapshot parts

    def _tap_views(self) -> MappingProxyType[Tap, TapView]:
        pipeline = self._view.pipeline
        views = {}
        for tap in pipeline.taps:
            info = pipeline.tap(tap)
            history = self._intake.raw if tap == "raw" else self._view.histories[tap]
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
