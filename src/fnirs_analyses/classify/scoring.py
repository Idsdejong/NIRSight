"""Scoring: pure functions of the predictions, the translated markers and the classes.

Nothing here is stored. The session scores again whenever the predictions, the markers or the
marker map change, so a map change rescores without reprocessing. Markers come translated by the
marker map: their values are names, compared with the classes' labels.

Grading is trial-locked from the onset.

- **Trials:** every marker whose name is in a class is a trial. At ``t`` s since its onset it takes
  the latest prediction whose end is ≤ ``onset + t``: what a live user had at that moment, so the
  curve is causal. It counts only while the trial runs (``t`` from 0 to its length, rounded to whole
  seconds) and only with a prediction issued during it (``onset ≤ end < next onset``), so time
  before the onset and after the trial is not scored. ``within_trial=False`` is the experiment
  tools' pre-onset control: any latest prediction, from −5 s, past the trial too.
- **The objective:** the mean of that curve over t = 1–10 s (``selection_objective``), the number
  the app shows and experiments select by. ``trial_confusion`` pools the same predictions.
- **Blocks:** every marker whose name is in a class starts a block, which lasts until the next
  strictly later marker (``core.events.blocks``). Its ends are ``onset ≤ e < next onset``. A
  completed block without a prediction (before the first, or while the model didn't predict) is
  not scored.
- **A trial's end** is the next strictly later marker passed in, of any name; the last one passed
  runs on. Scoring a group of trials alone, pass them with the markers between them.
- **Behaviour:** for runs without ground truth, the share of predictions per class, how often
  the prediction switches, how long it holds a class and how sure it is.
"""

from __future__ import annotations

import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

import numpy as np

from fnirs_analyses.classify.model import NO_CLASS, Classes
from fnirs_analyses.classify.predictions import Predictions
from fnirs_analyses.core.events import Marker, blocks

UNCERTAIN_PROBABILITY = 0.6  # a prediction with P(predicted) below this is uncertain
# The times since onset a session scores its trials at: −5 … 15 s in 1 s steps.
TRIAL_TIMES_SECONDS = np.arange(-5.0, 16.0)
TRIAL_TIMES_SECONDS.flags.writeable = False
OBJECTIVE_SECONDS = (1.0, 10.0)  # the mean balanced accuracy over t = 1–10 s favours no single t


class SwitchKind(StrEnum):
    """How a block's switch came out: after some seconds, already right, never, or not yet."""

    SECONDS = "seconds"
    ALREADY = "already"
    NEVER = "never"
    PENDING = "pending"


@dataclass(frozen=True, slots=True)
class Switch:
    """When the prediction switched to the expected class; ``seconds`` is ``e − onset``, set for
    ``SECONDS`` only."""

    kind: SwitchKind
    seconds: float | None = None


@dataclass(frozen=True, slots=True)
class BlockScore:
    """One block: from its marker (translated: the value is its name) to the next.

    - ``next_onset``: the next strictly later marker's time; None while the block runs.
    - ``predicted``: the class with the highest mean probability over the block's ends; None
      without ends.
    - ``mean_probability``: mean P(expected) over the block's ends; NaN without ends.
    """

    marker: Marker
    next_onset: float | None
    expected: int
    predicted: int | None
    mean_probability: float
    complete: bool
    switch: Switch

    @property
    def right(self) -> bool:
        """Return True when the block is complete and its predicted class is the expected one."""
        return self.complete and self.predicted == self.expected


@dataclass(frozen=True, slots=True)
class BlockScores:
    """Every block in time order, running ones included."""

    blocks: tuple[BlockScore, ...]

    @property
    def completed(self) -> tuple[BlockScore, ...]:
        """Return the completed blocks."""
        return tuple(block for block in self.blocks if block.complete)

    @property
    def n_right(self) -> int:
        """Return the number of completed blocks that are right."""
        return sum(block.right for block in self.blocks)

    @property
    def switch_seconds(self) -> tuple[float, ...]:
        """Return the switch delays in s of the completed blocks that have one."""
        return tuple(
            block.switch.seconds
            for block in self.completed
            if block.switch.kind == SwitchKind.SECONDS
        )

    @property
    def median_switch_seconds(self) -> float | None:
        """Return the median of ``switch_seconds``; None when there are none."""
        values = self.switch_seconds
        return statistics.median(values) if values else None

    def expected_at(self, ends: np.ndarray) -> np.ndarray:
        """Return the expected class at each of ``ends`` (in order), ``(m,)`` int: the class of the
        block it falls in, and ``NO_CLASS`` outside every block."""
        result = np.full(len(ends), NO_CLASS, dtype=np.int64)
        for block in self.blocks:
            first = np.searchsorted(ends, block.marker.time, side="left")
            stop = (
                len(ends)
                if block.next_onset is None
                else np.searchsorted(ends, block.next_onset, side="left")
            )
            result[first:stop] = block.expected
        return result


@dataclass(frozen=True, slots=True, eq=False)
class TrialScores:
    """Scores against the time since a trial's onset, ``m`` times and ``n`` trials.

    A trial counts at ``t`` once there is a prediction with end ≤ ``onset + t`` and the log has
    reached that moment (its newest end is ≥ ``onset + t``). So ``n_trials`` can differ per ``t``:
    a trial near the first prediction or the end of the log counts at some times only.

    - ``times_seconds``: ``(m,)``, the times since onset.
    - ``onsets``: ``(n,)`` s; ``expected``: ``(n,)`` int, each trial's class.
    - ``predicted``: ``(n, m)`` int, the class predicted at each time; ``NO_CLASS`` where the
      trial doesn't count.
    - ``balanced_accuracy``: ``(m,)``, mean recall over the classes with a trial at that time; NaN
      without one.
    - ``recall``: ``(m, k)``; NaN for a class without a trial at that time.
    - ``n_trials``: ``(m,)`` int, the trials that count at each time.
    - ``chance``: ``1 / k``.
    """

    times_seconds: np.ndarray
    onsets: np.ndarray
    expected: np.ndarray
    predicted: np.ndarray
    balanced_accuracy: np.ndarray
    recall: np.ndarray
    n_trials: np.ndarray
    chance: float

    def __post_init__(self) -> None:
        for name in (
            "times_seconds",
            "onsets",
            "expected",
            "predicted",
            "balanced_accuracy",
            "recall",
            "n_trials",
        ):
            getattr(self, name).flags.writeable = False


@dataclass(frozen=True, slots=True, eq=False)
class TrialConfusion:
    """Trial-locked predictions pooled over some times since onset.

    - ``counts``: ``(k, k)`` int, rows expected, columns predicted; a trial adds one count per time
      it counts at.
    - ``recall``: ``(k,)``; NaN for a class without a count.
    """

    counts: np.ndarray
    recall: np.ndarray

    def __post_init__(self) -> None:
        for name in ("counts", "recall"):
            getattr(self, name).flags.writeable = False


@dataclass(frozen=True, slots=True)
class Scores:
    """Trial-locked and per-block scores."""

    trials: TrialScores
    blocks: BlockScores


@dataclass(frozen=True, slots=True, eq=False)
class Behaviour:
    """For runs without ground truth: the share of predictions per class, how often they switch,
    how long a class holds and how sure the model is.

    A hold is a run of predictions of one class ended by a switch, so there are ``switches``
    holds; the running one is not counted. It lasts from its first end to the first end of the
    next run.

    - ``share``: ``(k,)``, sums to 1.
    - ``switches``: the number of predictions whose class differs from the one before.
    - ``switches_per_minute``: over the time from the first to the last end; NaN with fewer than 2
      predictions.
    - ``mean_probability``: ``(k,)``, mean P(c) over the predictions of class c; NaN for a class
      never predicted.
    - ``median_hold_seconds``: over every hold; NaN without one.
    - ``median_hold_by_class``: ``(k,)``; NaN for a class without a hold.
    - ``uncertain_share``: the share of predictions with P(predicted) < ``UNCERTAIN_PROBABILITY``.
    """

    share: np.ndarray
    switches: int
    switches_per_minute: float
    mean_probability: np.ndarray
    median_hold_seconds: float
    median_hold_by_class: np.ndarray
    uncertain_share: float

    def __post_init__(self) -> None:
        for name in ("share", "mean_probability", "median_hold_by_class"):
            getattr(self, name).flags.writeable = False


def score_blocks(
    predictions: Predictions,
    classes: Classes,
    markers: Sequence[Marker],
) -> BlockScores:
    """Return a score per block; ``markers`` are translated and in time order.

    A block's ends are ``onset ≤ e < next onset``; it is complete once the newest end is
    ``≥ next onset``. A completed block without a prediction is left out: there is nothing to
    score. The switch is the first block end ``i`` where the prediction at ``i`` and at ``i + 1``
    (which may lie past the block) are the expected class. It is "already" when that is the block's
    first end and the prediction at the last end before the onset was the expected class too, in
    the block right before (its end ≥ the previous marker's time), not in an earlier trial.
    """
    scored = []
    previous: float | None = None
    for marker, block in zip(markers, blocks(markers, None), strict=True):
        before = previous
        if previous is None or marker.time > previous:
            previous = marker.time
        expected = classes.index_of(marker.value)
        if expected == NO_CLASS:
            continue
        before = None if before == marker.time else before
        found = _score_block(predictions, marker, block.end, expected, before)
        if not (found.complete and found.predicted is None):
            scored.append(found)
    return BlockScores(tuple(scored))


def _score_block(
    predictions: Predictions,
    marker: Marker,
    next_onset: float | None,
    expected: int,
    previous_onset: float | None,
) -> BlockScore:
    ends = predictions.ends
    first = int(np.searchsorted(ends, marker.time, side="left"))
    stop = len(ends) if next_onset is None else int(np.searchsorted(ends, next_onset, side="left"))
    complete = next_onset is not None and len(ends) > 0 and ends[-1] >= next_onset
    if stop > first:
        means = predictions.probabilities[first:stop].mean(axis=0)
        predicted, mean_probability = int(np.argmax(means)), float(means[expected])
    else:
        predicted, mean_probability = None, float("nan")
    switch = _switch(predictions, first, stop, expected, complete, marker.time, previous_onset)
    return BlockScore(marker, next_onset, expected, predicted, mean_probability, complete, switch)


def _switch(
    predictions: Predictions,
    first: int,
    stop: int,
    expected: int,
    complete: bool,
    onset: float,
    previous_onset: float | None,
) -> Switch:
    """``previous_onset``: the latest marker strictly before ``onset``; None without one."""
    predicted = predictions.predicted
    held = (predicted[:-1] == expected) & (predicted[1:] == expected)
    found = np.flatnonzero(held[first:stop])
    if found.size == 0:
        return Switch(SwitchKind.NEVER if complete else SwitchKind.PENDING)
    end = first + int(found[0])
    right_before = (
        first > 0
        and predicted[first - 1] == expected
        and (previous_onset is None or predictions.ends[first - 1] >= previous_onset)
    )
    if end == first and right_before:
        return Switch(SwitchKind.ALREADY)
    return Switch(SwitchKind.SECONDS, float(predictions.ends[end] - onset))


def score_trials(
    predictions: Predictions,
    classes: Classes,
    markers: Sequence[Marker],
    times_seconds: np.ndarray = TRIAL_TIMES_SECONDS,
    *,
    within_trial: bool = True,
) -> TrialScores:
    """Return the scores of ``markers``' trials at ``times_seconds (m,)`` since each onset.

    ``markers`` are translated; those whose name is in no class are left out, but still end the
    trial before them. Pass some of the markers to score those trials alone. See ``TrialScores``
    for when a trial counts; ``within_trial=False`` is the pre-onset control's rule (module
    docstring).
    """
    times = np.array(times_seconds, dtype=np.float64)
    trials = [
        (marker, block.end)
        for marker, block in zip(markers, blocks(markers, None), strict=True)
        if classes.index_of(marker.value) != NO_CLASS
    ]
    onsets = np.array([marker.time for marker, _ in trials], dtype=np.float64)
    expected = np.array([classes.index_of(marker.value) for marker, _ in trials], dtype=np.int64)
    if within_trial:
        next_onsets = np.array(
            [np.inf if end is None else end for _, end in trials], dtype=np.float64
        )
        predicted = _predicted_within(predictions, onsets, next_onsets, times)
    else:
        predicted = _predicted_at(predictions, onsets[:, None] + times)
    n_classes = len(classes)
    counted = np.zeros((len(times), n_classes), dtype=np.int64)
    right = np.zeros((len(times), n_classes), dtype=np.int64)
    for index in range(n_classes):
        of_class = predicted[expected == index]
        counted[:, index] = np.sum(of_class != NO_CLASS, axis=0)
        right[:, index] = np.sum(of_class == index, axis=0)
    recall = np.full(counted.shape, np.nan)
    present = counted > 0
    recall[present] = right[present] / counted[present]
    n_present = present.sum(axis=1)
    balanced = np.full(len(times), np.nan)
    some = n_present > 0
    balanced[some] = np.nansum(recall[some], axis=1) / n_present[some]
    return TrialScores(
        times, onsets, expected, predicted, balanced, recall, counted.sum(axis=1), 1.0 / n_classes
    )


def times_within(curve: TrialScores, seconds: tuple[float, float]) -> np.ndarray:
    """Return which of the curve's times lie within ``seconds``, both inclusive, ``(m,)`` bool."""
    times = curve.times_seconds
    return (times >= seconds[0]) & (times <= seconds[1])


def selection_objective(
    curve: TrialScores, seconds: tuple[float, float] = OBJECTIVE_SECONDS
) -> float:
    """Return the mean balanced accuracy over the curve's times within ``seconds``, both inclusive:
    what experiments select by and what the app shows, so the two are one number.

    NaN when a time in it has no trial: selection then refuses it rather than favour a curve with
    fewer points. Raise ``ValueError`` when the curve has no time within ``seconds``.
    """
    times = curve.times_seconds
    within = times_within(curve, seconds)
    if not within.any():
        raise ValueError(
            f"The curve's times {times[0]:g} to {times[-1]:g} s have none within "
            f"{seconds[0]:g}–{seconds[1]:g} s; score the trials at those times"
        )
    return float(curve.balanced_accuracy[within].mean())


def objective_trials(curve: TrialScores, seconds: tuple[float, float] = OBJECTIVE_SECONDS) -> int:
    """Return the most trials any time within ``seconds`` has, 0 without a time or a trial."""
    return int(curve.n_trials[times_within(curve, seconds)].max(initial=0))


def trial_confusion(
    curve: TrialScores, seconds: tuple[float, float] = OBJECTIVE_SECONDS
) -> TrialConfusion:
    """Return the predictions of ``curve`` pooled over its times within ``seconds``."""
    n_classes = curve.recall.shape[1]
    predicted = curve.predicted[:, times_within(curve, seconds)]
    expected = np.broadcast_to(curve.expected[:, None], predicted.shape)
    counted = predicted != NO_CLASS
    counts = np.zeros((n_classes, n_classes), dtype=np.int64)
    np.add.at(counts, (expected[counted], predicted[counted]), 1)
    totals = counts.sum(axis=1)
    recall = np.full(n_classes, np.nan)
    present = totals > 0
    recall[present] = np.diag(counts)[present] / totals[present]
    return TrialConfusion(counts, recall)


def _predicted_within(
    predictions: Predictions, onsets: np.ndarray, next_onsets: np.ndarray, times: np.ndarray
) -> np.ndarray:
    """Return the class each trial had at each time since its onset, ``(n, m)`` int.

    It is the latest prediction with end ≤ ``onset + t``, if that one was issued during the trial
    (``onset ≤ end < next onset``) and ``t`` is at most the trial's length rounded to whole seconds
    (markers snap to samples: 10 s blocks last 9.97–10.23 s at 3.91 Hz). A running trial
    (``next_onsets`` inf) counts up to the log's newest end; a completed one's predictions are
    final, so it counts past it too. ``NO_CLASS`` where the trial doesn't count.
    """
    result = np.full((len(onsets), len(times)), NO_CLASS, dtype=np.int64)
    if len(predictions) == 0 or len(onsets) == 0:
        return result
    ends = predictions.ends
    moments = onsets[:, None] + times
    latest = np.searchsorted(ends, moments, side="right") - 1
    latest_end = np.where(latest >= 0, ends[np.maximum(latest, 0)], -np.inf)
    own = (latest_end >= onsets[:, None]) & (latest_end < next_onsets[:, None])
    running = np.isinf(next_onsets)[:, None]
    during = times <= np.round(next_onsets - onsets)[:, None]
    reached = ~running | (moments <= ends[-1])
    known = own & during & reached
    result[known] = predictions.predicted[latest[known]]
    return result


def _predicted_at(predictions: Predictions, moments: np.ndarray) -> np.ndarray:
    """Return the class of the latest prediction with end ≤ each of ``moments``, an int array of
    their shape; ``NO_CLASS`` before the first prediction and after the log's newest end."""
    if len(predictions) == 0:
        return np.full(moments.shape, NO_CLASS, dtype=np.int64)
    ends = predictions.ends
    latest = np.searchsorted(ends, moments, side="right") - 1
    known = (latest >= 0) & (moments <= ends[-1])
    result = np.full(moments.shape, NO_CLASS, dtype=np.int64)
    result[known] = predictions.predicted[latest[known]]
    return result


def score(
    predictions: Predictions,
    classes: Classes,
    markers: Sequence[Marker],
) -> Scores:
    """Return the trial-locked and per-block scores of the predictions; ``markers`` are translated
    and in time order."""
    return Scores(
        score_trials(predictions, classes, markers),
        score_blocks(predictions, classes, markers),
    )


def behaviour(predictions: Predictions, n_classes: int) -> Behaviour | None:
    """Return the share per class, the switches, the holds and the uncertain share; None without
    predictions."""
    if len(predictions) == 0:
        return None
    predicted = predictions.predicted
    ends = predictions.ends
    share = np.bincount(predicted, minlength=n_classes) / len(predicted)
    starts = np.flatnonzero(predicted[1:] != predicted[:-1]) + 1
    switches = len(starts)
    span_minutes = float(ends[-1] - ends[0]) / 60.0
    per_minute = switches / span_minutes if len(predictions) >= 2 else float("nan")
    chosen = predictions.probabilities[np.arange(len(predicted)), predicted]
    mean_probability = np.full(n_classes, np.nan)
    by_class = np.full(n_classes, np.nan)
    run_starts = np.concatenate(([0], starts))
    holds = np.diff(ends[run_starts])  # every run but the running one
    held = predicted[run_starts[:-1]]
    for c in range(n_classes):
        if share[c] > 0:
            mean_probability[c] = float(chosen[predicted == c].mean())
        if np.any(held == c):
            by_class[c] = float(np.median(holds[held == c]))
    return Behaviour(
        share=share,
        switches=switches,
        switches_per_minute=per_minute,
        mean_probability=mean_probability,
        median_hold_seconds=float(np.median(holds)) if switches else float("nan"),
        median_hold_by_class=by_class,
        uncertain_share=float(np.mean(chosen < UNCERTAIN_PROBABILITY)),
    )


def held_since(predictions: Predictions) -> float | None:
    """Return the end of the first prediction in the newest run of one class; None without any."""
    if len(predictions) == 0:
        return None
    predicted = predictions.predicted
    changes = np.flatnonzero(predicted[1:] != predicted[:-1])
    start = int(changes[-1]) + 1 if changes.size else 0
    return float(predictions.ends[start])
