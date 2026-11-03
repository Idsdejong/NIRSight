"""The model slot: a loaded model in a session, with its checks, channel use, LiveModel and log.

The session calls ``update()`` once per step, after its own processing, and ``status()`` for each
snapshot. The model classifies the view pipeline's tap, so the slot follows the view: checks run
on load, when the baseline rule changes and when the view is recomputed (a new baseline window,
view preset, positions or processing sample rate); a failure blocks the model, a warning doesn't.
The LiveModel is built from the tap's history when the model starts, when the view is recomputed
and when it is unblocked; while the window is unknown there is none, and the model waits. The
``PredictionLog`` belongs to the slot and carries over every rebuild, so issued predictions are
never revised. On a recording the model was trained on, it predicts only after the trained span
(``ModelInfo.held_out_from``), so trained time is never tested; blocks without predictions are
not scored. Scores are pure and cached until the log, the markers or the marker map change.
Scoring translates the markers with the map and compares the names with the model's classes;
when no marker translates to a class label, scoring is off.
"""

from __future__ import annotations

from collections.abc import Callable

from fnirs_analyses.analysis.quality_tracker import BaselineQuality
from fnirs_analyses.classify.checks import (
    ChannelUse,
    Check,
    CheckLevel,
    RunFacts,
    channel_use,
    check_model,
    first_failure,
)
from fnirs_analyses.classify.live import LiveModel
from fnirs_analyses.classify.model import NO_CLASS, Classes, Model, RecordingRef
from fnirs_analyses.classify.predictions import PredictionLog, Predictions
from fnirs_analyses.classify.scoring import Behaviour, Scores, behaviour, held_since, score
from fnirs_analyses.classify.windows import first_end_from, marker_in_force
from fnirs_analyses.core.baseline import BaselineRule
from fnirs_analyses.core.events import Marker, MarkerMap
from fnirs_analyses.session.intake import Intake
from fnirs_analyses.session.snapshot import (
    ExpectedNow,
    Level,
    ModelNow,
    ModelState,
    ModelStatus,
)
from fnirs_analyses.session.view_pipeline import ViewPipeline

_Scoring = tuple[str | None, Scores | None, ExpectedNow | None]
_CacheKey = tuple[int, tuple[Marker, ...], MarkerMap]


class ModelSlot:
    """The loaded model: its checks, its channel use, its LiveModel and every prediction it issued.

    The session calls ``update()`` once per step after its own processing. The LiveModel is built
    from the view tap's history when the model starts, when the view is recomputed and when it is
    unblocked; the log carries over, so issued predictions are never revised. ``post`` adds a
    message to the session's log. ``recording`` is the dataset recording a file replay plays, of
    ``length_seconds``; None for both in a stream.
    """

    def __init__(
        self,
        model: Model,
        path: str,
        post: Callable[[Level, str], None],
        *,
        recording: RecordingRef | None = None,
        length_seconds: float | None = None,
    ) -> None:
        self._model = model
        self._path = path
        self._post = post
        self._recording = recording
        self._length = length_seconds
        self._held_out_from = model.info.held_out_from(recording)
        self._log = PredictionLog(len(model.info.classes))
        self._live: LiveModel | None = None
        self._stopped = False
        self._checks: tuple[Check, ...] = ()
        self._checked_rule: BaselineRule | None = None
        self._view: ViewPipeline | None = None
        self._failed: Check | None = None
        self._flags: BaselineQuality | None = None
        self._channels = ChannelUse(model.info.feature_input.pairs())
        self._first_end: float | None = None
        self._first_prediction: float | None = None
        self._window_known = False
        self._cache_key: _CacheKey | None = None
        self._cache: tuple[ModelNow | None, Behaviour | None, _Scoring] | None = None

    @property
    def model(self) -> Model:
        """Return the loaded model."""
        return self._model

    @property
    def predictions(self) -> Predictions:
        """Return every issued prediction as a read-only log view."""
        return self._log.view()

    @property
    def state(self) -> ModelState:
        """Return stopped, then blocked, waiting (the baseline window became unknown after
        predictions began), warming up (no prediction yet) or running."""
        if self._stopped:
            return ModelState.STOPPED
        if self._blocked_reason() is not None:
            return ModelState.BLOCKED
        if not self._window_known and len(self._log) > 0:
            return ModelState.WAITING
        if len(self._log) == 0:
            return ModelState.WARMING_UP
        return ModelState.RUNNING

    def stop(self) -> None:
        """Stop predicting for good; the log stays."""
        self._stopped = True
        self._live = None

    def update(
        self,
        view: ViewPipeline,
        rule: BaselineRule,
        flags: BaselineQuality | None,
        intake: Intake,
        start: int,
        now: float,
    ) -> None:
        """Check, then build or push the LiveModel with the view tap's rows from index ``start`` on.

        ``view`` is the session's, built with its current baseline window; a new one (a
        recompute) rebuilds the LiveModel. ``flags`` are the frozen baseline flags (None while
        pending or unavailable); ``now`` the session clock.
        """
        window = view.pipeline.context.baseline
        info = self._model.info
        self._first_end = None if window is None else info.window.first_end(window.end)
        self._first_prediction = self._first_prediction_end()
        if view is not self._view or rule != self._checked_rule:
            self._check(RunFacts.of(view.pipeline, rule, self._recording, self._length))
        if view is not self._view:
            self._view = view
            self._live = None
        if flags is not self._flags:
            self._use_flags(flags)
        self._note_window(window is not None)
        if self._stopped or self._failed is not None or window is None:
            self._live = None
            return
        had_predictions = len(self._log) > 0
        history = view.history(info.feature_input.tap)
        if self._live is None:
            self._rebuild(view, window.end, intake, now)
        elif len(history) > start:
            self._live.push(
                history.times[start:],
                history.values[start:],
                arrival_times=intake.arrival_times[start:],
                now=now,
            )
        if not had_predictions and len(self._log) > 0:
            first_end = self._log.view().ends[0]
            self._post(Level.INFO, f"First prediction at {first_end:.1f} s")

    def status(self, marker_map: MarkerMap, markers: tuple[Marker, ...]) -> ModelStatus:
        """Return the model's status, with scores against ``markers`` translated by
        ``marker_map``."""
        predictions = self._log.view()
        key = (len(predictions), markers, marker_map)
        if self._cache is None or not _same_key(self._cache_key, key):
            self._cache_key = key
            self._cache = (
                _now(predictions),
                behaviour(predictions, self._log.n_classes),
                self._scoring(predictions, marker_map, markers),
            )
        now, behaviour_now, (scoring_off, scores, expected) = self._cache
        return ModelStatus(
            info=self._model.info,
            path=self._path,
            state=self.state,
            blocked_reason=self._blocked_reason(),
            checks=self._checks,
            channels=self._channels,
            first_end_seconds=self._first_end,
            first_prediction_seconds=self._first_prediction,
            predictions=predictions,
            now=now,
            expected=expected,
            scoring_off=scoring_off,
            scores=scores,
            behaviour=behaviour_now,
        )

    # update steps

    def _check(self, facts: RunFacts) -> None:
        """Run the checks; post a newly failed check, the pass after a failure, new warnings."""
        first = self._checked_rule is None
        was_failed = self._failed
        warned = {check for check in self._checks if check.level is CheckLevel.WARNING}
        self._checked_rule = facts.rule
        self._checks = check_model(self._model.info, facts)
        self._failed = first_failure(self._checks)
        if self._failed is not None:
            if self._failed != was_failed:
                self._post(Level.WARNING, f"Model blocked: {self._blocked_reason()}")
        elif first or was_failed is not None:
            self._post(Level.INFO, "Model checks pass")
        for check in self._checks:
            if check.level is CheckLevel.WARNING and check not in warned:
                self._post(Level.WARNING, f"Model check {check.name}: {check.text}")

    def _note_window(self, known: bool) -> None:
        was_waiting = self.state is ModelState.WAITING
        self._window_known = known
        if not was_waiting and self.state is ModelState.WAITING:
            self._post(
                Level.WARNING, "Model waits for the baseline; no predictions until it is found"
            )

    def _use_flags(self, flags: BaselineQuality | None) -> None:
        self._flags = flags
        self._channels = channel_use(self._model.info, flags)
        if self._live is not None:
            self._live.set_imputed_pairs(self._channels.imputed)
        if self._channels.imputed:
            pairs = ", ".join(self._channels.imputed)
            self._post(Level.WARNING, f"Model fills bad channels from training statistics: {pairs}")

    def _rebuild(self, view: ViewPipeline, baseline_end: float, intake: Intake, now: float) -> None:
        """Build a LiveModel on the view's tap and push it the tap's whole history."""
        tap = self._model.info.feature_input.tap
        channels = view.pipeline.tap(tap).channels
        live = LiveModel(
            self._model, channels, baseline_end, log=self._log, from_seconds=self._held_out_from
        )
        live.set_imputed_pairs(self._channels.imputed)
        self._live = live
        history = view.history(tap)
        if len(history):
            live.push(history.times, history.values, arrival_times=intake.arrival_times, now=now)

    # status parts

    def _first_prediction_end(self) -> float | None:
        """Return the first end the model may issue: the first grid end, or the first after the
        trained span on a recording it was trained on; None while the window is unknown."""
        if self._first_end is None or self._held_out_from is None:
            return self._first_end
        step = self._model.info.window.step_seconds
        return first_end_from(self._first_end, step, self._held_out_from)

    def _blocked_reason(self) -> str | None:
        if self._failed is None:
            return None
        return f"{self._failed.name}: {self._failed.text}"

    def _scoring(
        self, predictions: Predictions, marker_map: MarkerMap, markers: tuple[Marker, ...]
    ) -> _Scoring:
        """Return why scoring is off, or the scores and the expected class at the newest end."""
        info = self._model.info
        classes = info.classes
        if not markers:
            return "No markers: scoring off", None, None
        translated = marker_map.translate(markers)
        if all(classes.index_of(marker.value) == NO_CLASS for marker in translated):
            labels = ", ".join(label for _, labels in classes.classes for label in labels)
            return (
                f"No marker name matches the model's labels ({labels}): scoring off; map the "
                "marker values in Session",
                None,
                None,
            )
        delay = info.window.delay_seconds
        scores = score(predictions, classes, translated, delay)
        return None, scores, _expected(predictions, classes, markers, translated, delay)


def _same_key(cached: _CacheKey | None, key: _CacheKey) -> bool:
    """Return True for the same log length, markers and marker map; the markers tuple and the
    map are compared by identity, as both are replaced, never changed."""
    if cached is None:
        return False
    return cached[0] == key[0] and cached[1] is key[1] and cached[2] is key[2]


def _now(predictions: Predictions) -> ModelNow | None:
    if len(predictions) == 0:
        return None
    predicted = int(predictions.predicted[-1])
    return ModelNow(
        end_seconds=float(predictions.ends[-1]),
        predicted=predicted,
        probability=float(predictions.probabilities[-1, predicted]),
        since_seconds=float(held_since(predictions)),
        lag_seconds=float(predictions.lag_seconds[-1]),
    )


def _expected(
    predictions: Predictions,
    classes: Classes,
    markers: tuple[Marker, ...],
    translated: tuple[Marker, ...],
    delay: float,
) -> ExpectedNow | None:
    if len(predictions) == 0:
        return None
    end = float(predictions.ends[-1])
    named = marker_in_force(translated, end - delay)
    expected = classes.index_of(None if named is None else named.value)
    return ExpectedNow(end, expected, marker_in_force(markers, end - delay))
