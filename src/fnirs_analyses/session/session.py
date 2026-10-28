"""Session: the engine. One synchronous ``step()`` applies commands, drains the feed, processes, and
``snapshot()`` publishes a frozen view of the result.

The invariant behind every step: each processed tap equals the view preset's pipeline, built with
the current baseline window, run over the whole raw history (causality rule 5). The window is
resolved again every step, so a late marker, a protocol change under the protocol rule, a rule
change and the first sample are one code path: a window change rebuilds the view pipeline and the
quality tracker from the raw history; otherwise only the step's new rows are pushed, which chunk
invariance makes equal. A view-preset change rebuilds the view pipeline only, since quality uses
the raw intensities. A protocol change that keeps the window only relabels.

The session has no threads; ``SessionRunner`` runs it on one, and tests call ``step()`` directly.
"""

from __future__ import annotations

import logging
from collections import deque
from collections.abc import Sequence
from dataclasses import replace
from types import MappingProxyType

from fnirs_analyses.analysis.quality import QualityMetrics
from fnirs_analyses.analysis.quality_tracker import BaselineQuality, QualityTracker
from fnirs_analyses.core.baseline import BaselineRule, BaselineWindow, FirstSeconds, resolve
from fnirs_analyses.processing.base import PipelineContext, StageUnavailable
from fnirs_analyses.processing.pipeline import Pipeline, Tap
from fnirs_analyses.processing.presets import BUILT_IN_PRESETS, Preset
from fnirs_analyses.session.commands import (
    Command,
    Pause,
    Resume,
    SetBaselineRule,
    SetProtocol,
    SetSpeed,
    SetViewPreset,
)
from fnirs_analyses.session.intake import Intake
from fnirs_analyses.session.settings import DEFAULT_SETTINGS, SessionSettings
from fnirs_analyses.session.snapshot import (
    BaselineStatus,
    Level,
    Message,
    QualityStatus,
    RunState,
    Snapshot,
    StreamStatus,
    TapView,
)
from fnirs_analyses.session.view_pipeline import ViewPipeline
from fnirs_analyses.sources.base import ChunkFeed, FeedStatus, SourceInfo
from fnirs_analyses.sources.file import FileSource

logger = logging.getLogger(__name__)

NOW_REFRESH_SECONDS = 1.0  # "now" quality is refreshed at most once per second of data
MAX_MESSAGES = 100

_LOG_LEVELS = {Level.INFO: logging.INFO, Level.WARNING: logging.WARNING, Level.ERROR: logging.ERROR}


class Session:
    """The engine: one synchronous step applies commands, drains the feed and processes.

    Every processed tap always equals the view preset's pipeline, built with the current baseline
    window, run over the whole raw history. ``transport`` is the file source behind the feed, for
    pause and speed; without it those commands give a warning. Owns the feed and closes it.

    A view preset with placeholder methods raises ``NotImplementedError`` here; later, through
    ``SetViewPreset``, it gives a warning instead.
    """

    def __init__(
        self,
        feed: ChunkFeed,
        settings: SessionSettings = DEFAULT_SETTINGS,
        *,
        transport: FileSource | None = None,
    ) -> None:
        self._feed = feed
        self._settings = settings
        self._transport = transport
        info = feed.info
        self._intake = Intake(len(info.channels), info.sfreq)
        self._montage = info.montage if info.montage is not None else settings.montage
        self._window: BaselineWindow | None = None
        self._feed_status = FeedStatus()
        self._messages: deque[Message] = deque(maxlen=MAX_MESSAGES)
        self._message_count = 0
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

    def step(self, commands: Sequence[Command] = ()) -> None:
        """Apply ``commands``, drain the feed, then process the new samples.

        Raise ``ValueError`` when a source delivers times that don't increase.
        """
        for command in commands:
            self._apply(command)
        start = len(self._intake.raw)
        for chunk in self._feed.drain():
            self._intake.receive(chunk)
        self._feed_status = self._feed.status()
        window = self._resolve_window()
        if window != self._window:
            self._change_window(window)
        else:
            self._process(start)
        self._note_changes()

    def snapshot(self) -> Snapshot:
        """Return the state after the last step, as views and frozen objects."""
        pipeline = self._view.pipeline
        last_time = self._intake.raw.last_time
        window = self._window
        return Snapshot(
            source=self.info,
            settings=self._settings,
            presets=tuple(BUILT_IN_PRESETS.values()),
            stream=self._stream_status(),
            baseline=BaselineStatus(
                window=window,
                complete=window is not None and last_time is not None and last_time >= window.end,
            ),
            taps=self._tap_views(),
            unavailable_taps=pipeline.unavailable,
            triggers=self._intake.triggers.triggers,
            quality=QualityStatus(
                baseline=None if self._tracker is None else self._tracker.baseline,
                now=self._now_quality(),
                unavailable=self._quality_unavailable,
            ),
            messages=tuple(self._messages),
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
                self._post(Level.INFO, f"Baseline rule: {_describe_rule(rule)}")
            case SetViewPreset(preset=preset):
                self._set_view_preset(preset)
            case Pause() | Resume() | SetSpeed() if self._transport is None:
                self._post(Level.WARNING, "Only a file replay can pause or change speed")
            case Pause():
                self._transport.pause()
            case Resume():
                self._transport.resume()
            case SetSpeed(speed=speed):
                self._transport.set_speed(speed)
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
            self._post(Level.INFO, f"Baseline {_describe_window(window)}")
        else:
            n_samples = len(self._intake.raw)
            self._post(
                Level.INFO,
                f"Baseline changed to {_describe_window(window)}; recomputed {n_samples} samples",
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

    # messages

    def _post(self, level: Level, text: str) -> None:
        self._message_count += 1
        self._messages.append(Message(self._message_count, level, text, self._intake.raw.last_time))
        logger.log(_LOG_LEVELS[level], "%s", text)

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

    def _run_state(self) -> RunState:
        if self._feed_status.error is not None:
            return RunState.FAILED
        if self._feed_status.exhausted:
            return RunState.FINISHED
        if self._transport is not None and self._transport.progress.paused:
            return RunState.PAUSED
        if len(self._intake.raw) == 0:
            return RunState.WAITING
        return RunState.RUNNING

    def _stream_status(self) -> StreamStatus:
        intake, status = self._intake, self._feed_status
        last_time = intake.raw.last_time
        newest_received = None
        if status.newest_time is not None:
            newest_received = intake.session_time(status.newest_time)
        backlog = None
        if last_time is not None and newest_received is not None:
            backlog = max(0.0, newest_received - last_time)
        return StreamStatus(
            state=self._run_state(),
            n_samples=len(intake.raw),
            newest_time=last_time,
            received_rate_hz=intake.received_rate_hz(),
            gaps=intake.gaps,
            backlog_seconds=backlog,
            queue_length=status.queue_length,
            error=status.error,
            progress=None if self._transport is None else self._transport.progress,
        )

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


def _describe_rule(rule: BaselineRule) -> str:
    if isinstance(rule, FirstSeconds):
        return f"first {rule.seconds:g} s"
    return "protocol baseline"


def _describe_window(window: BaselineWindow) -> str:
    return f"{window.start:.1f}–{window.end:.1f} s"
