"""Tests for classify/scoring.py, one hand-made sequence per rule.

Classes: rest is 0, task is 1 (translated markers: the values are names); the label delay is 5 s.
Blocks: task from 20 s (ends 25–34), rest from 30 s (ends 35–49), task from 45 s (ends 50–59),
rest from 55 s (running).
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from fnirs_analyses.classify.model import NO_CLASS, Classes
from fnirs_analyses.classify.predictions import Predictions
from fnirs_analyses.classify.scoring import (
    TRIAL_TIMES_SECONDS,
    UNCERTAIN_PROBABILITY,
    BlockScores,
    Switch,
    SwitchKind,
    TrialScores,
    behaviour,
    held_since,
    score,
    score_blocks,
    score_seconds,
    score_trials,
    selection_objective,
)
from fnirs_analyses.core.events import Marker
from tests.fnirs_analyses import helpers

CLASSES = helpers.REST_VS_TASK
MARKERS = (
    Marker(0.0, "baseline"),
    Marker(20.0, "task"),
    Marker(30.0, "rest"),
    Marker(45.0, "task"),
    Marker(55.0, "rest"),
)
DELAY = 5.0
REST, TASK = 0, 1


def one_hot(ends: np.ndarray, predicted: np.ndarray, n_classes: int = 2) -> Predictions:
    probabilities = np.eye(n_classes)[predicted]
    n = len(ends)
    return Predictions(ends, probabilities, np.full(n, np.nan), np.full(n, np.nan))


def predictions_from(first: float, classes: list[int]) -> Predictions:
    """Predictions at ends first, first + 1, … with the given classes."""
    return one_hot(first + np.arange(len(classes), dtype=float), np.array(classes))


def perfect(last_end: float) -> Predictions:
    """From 15 s to ``last_end``, each end predicting the class of the label at e − 5 s."""
    ends = np.arange(15.0, last_end + 1)
    labels = np.where(ends - DELAY >= 45, TASK, np.where(ends - DELAY >= 30, REST, TASK))
    labels = np.where(ends - DELAY >= 55, REST, labels)
    return one_hot(ends, labels)


def block(scores: BlockScores, onset: float):
    return next(b for b in scores.blocks if b.marker.time == onset)


# ---------------------------------------------------------------------------
# per second
# ---------------------------------------------------------------------------


def test_seconds_without_a_class_are_not_scored() -> None:
    predictions = perfect(40.0)

    scores = score(predictions, CLASSES, MARKERS, DELAY)

    # Ends 15–24 look at labels before 20 s: the baseline (value 1, no class).
    assert scores.seconds.n_scored == len(predictions) - 10
    assert scores.seconds.balanced_accuracy == 1.0


def test_confusion_recall_balanced_accuracy_and_chance() -> None:
    expected = np.array([0, 0, 0, 0, 1, 1, NO_CLASS])
    predicted = np.array([0, 0, 0, 1, 1, 0, 1])

    scores = score_seconds(expected, predicted, 2)

    np.testing.assert_array_equal(scores.confusion, [[3, 1], [1, 1]])
    np.testing.assert_allclose(scores.recall, [0.75, 0.5])
    assert scores.balanced_accuracy == pytest.approx(0.625)
    assert scores.chance == 0.5
    assert scores.n_scored == 6


def test_the_expected_class_per_prediction_is_kept_read_only() -> None:
    predictions = perfect(40.0)

    seconds = score(predictions, CLASSES, MARKERS, DELAY).seconds

    assert seconds.expected.shape == predictions.ends.shape
    np.testing.assert_array_equal(seconds.expected[:10], NO_CLASS)
    np.testing.assert_array_equal(seconds.expected[10:], predictions.predicted[10:])
    assert not seconds.expected.flags.writeable


def test_scoring_seconds_leaves_the_expected_array_writeable() -> None:
    expected = np.array([0, 1, NO_CLASS])

    score_seconds(expected, np.array([0, 0, 1]), 2)

    assert expected.flags.writeable


def test_a_class_never_expected_has_nan_recall_and_is_left_out() -> None:
    scores = score_seconds(np.array([0, 0, 2]), np.array([0, 1, 2]), 3)

    assert math.isnan(scores.recall[1])
    assert scores.balanced_accuracy == pytest.approx(0.75)
    assert scores.chance == pytest.approx(1 / 3)


def test_nothing_scored_gives_nan() -> None:
    scores = score_seconds(np.array([NO_CLASS]), np.array([0]), 2)

    assert scores.n_scored == 0
    assert math.isnan(scores.balanced_accuracy)


# ---------------------------------------------------------------------------
# blocks
# ---------------------------------------------------------------------------


def test_blocks_right_and_wrong() -> None:
    predictions = perfect(62.0)
    classes = predictions.predicted.copy()
    classes[(predictions.ends >= 35) & (predictions.ends < 50)] = TASK  # rest block all wrong
    predictions = one_hot(predictions.ends, classes)

    scores = score_blocks(predictions, CLASSES, MARKERS, DELAY)

    assert [b.marker.time for b in scores.blocks] == [20.0, 30.0, 45.0, 55.0]
    assert [b.right for b in scores.blocks] == [True, False, True, False]
    assert block(scores, 30.0).predicted == TASK
    assert block(scores, 30.0).mean_probability == 0.0
    assert scores.n_right == 2
    assert len(scores.completed) == 3


def test_block_edges_include_onset_plus_delay_and_exclude_next_onset_plus_delay() -> None:
    ends = np.array([24.0, 25.0, 34.0, 35.0])
    predictions = one_hot(ends, np.array([REST, TASK, TASK, REST]))

    scores = score_blocks(predictions, CLASSES, MARKERS, DELAY)

    # Task block: ends 25 and 34 only; 24 is before it, 35 belongs to the rest block.
    assert block(scores, 20.0).mean_probability == 1.0
    assert block(scores, 30.0).predicted == REST


def test_a_block_completes_once_an_end_reaches_next_onset_plus_delay() -> None:
    assert not block(score_blocks(perfect(34.0), CLASSES, MARKERS, DELAY), 20.0).complete
    assert block(score_blocks(perfect(35.0), CLASSES, MARKERS, DELAY), 20.0).complete


def test_a_running_block_is_not_counted() -> None:
    scores = score_blocks(perfect(70.0), CLASSES, MARKERS, DELAY)

    last = block(scores, 55.0)
    assert last.next_onset is None
    assert not last.complete
    assert not last.right
    assert last.predicted == REST
    assert scores.n_right == 3


def test_a_block_without_ends_has_no_prediction() -> None:
    scores = score_blocks(Predictions.empty(2), CLASSES, MARKERS, DELAY)

    first = block(scores, 20.0)
    assert first.predicted is None
    assert math.isnan(first.mean_probability)
    assert first.switch == Switch(SwitchKind.PENDING)


def test_a_completed_block_without_a_prediction_is_not_scored() -> None:
    # The first prediction comes at 40 s: the task block (ends 25–34) completed without one.
    predictions = predictions_from(40.0, [REST] * 11)

    scores = score_blocks(predictions, CLASSES, MARKERS, DELAY)

    assert [b.marker.time for b in scores.blocks] == [30.0, 45.0, 55.0]
    assert [b.right for b in scores.completed] == [True]
    assert scores.n_right == 1


# ---------------------------------------------------------------------------
# switch
# ---------------------------------------------------------------------------


def task_block_switch(first: float, classes: list[int]) -> Switch:
    return block(
        score_blocks(predictions_from(first, classes), CLASSES, MARKERS, DELAY), 20.0
    ).switch


def test_switched_after_seconds() -> None:
    # Ends 20–26 rest, then task from 27: the switch is at 27, 7 s after the onset.
    assert task_block_switch(20.0, [REST] * 7 + [TASK] * 10) == Switch(SwitchKind.SECONDS, 7.0)


def test_already_when_the_prediction_before_the_onset_was_right() -> None:
    # The end at 20 (≤ onset) already says task, and so do 25 and 26.
    assert task_block_switch(20.0, [TASK] * 17) == Switch(SwitchKind.ALREADY)


def test_not_already_when_the_prediction_before_the_onset_was_wrong() -> None:
    classes = [REST] * 5 + [TASK] * 12  # 20–24 rest, task from 25
    assert task_block_switch(20.0, classes) == Switch(SwitchKind.SECONDS, 5.0)


def test_a_one_end_blip_does_not_count_and_the_switch_is_found_on_the_second_step() -> None:
    classes = [REST] * 5 + [TASK, REST, TASK, TASK] + [TASK] * 8  # 25 task, 26 rest, 27–28 task
    assert task_block_switch(20.0, classes) == Switch(SwitchKind.SECONDS, 7.0)


def test_the_next_end_may_lie_past_the_block() -> None:
    classes = [REST] * 14 + [TASK, TASK]  # task only at 34 (last block end) and 35
    assert task_block_switch(20.0, classes) == Switch(SwitchKind.SECONDS, 14.0)


def test_never_when_complete_and_pending_while_it_may_still_come() -> None:
    assert task_block_switch(20.0, [REST] * 17) == Switch(SwitchKind.NEVER)
    assert task_block_switch(20.0, [REST] * 10) == Switch(SwitchKind.PENDING)
    # The last end so far says task, but its successor hasn't come.
    assert task_block_switch(20.0, [REST] * 9 + [TASK]) == Switch(SwitchKind.PENDING)


def test_the_median_switch_uses_numeric_completed_blocks_only() -> None:
    classes = np.array(
        [REST] * 7
        + [TASK] * 8  # 20–34: task block, switch at 27 → 7 s
        + [REST] * 15  # 35–49: rest block; the end at 30 said task, so 35 → 5 s
        + [REST] * 3
        + [TASK] * 7  # 50–59: task block, switch at 53 → 8 s
        + [TASK] * 3  # 60–62: rest block, running and pending
    )
    predictions = one_hot(20.0 + np.arange(len(classes), dtype=float), classes)

    scores = score_blocks(predictions, CLASSES, MARKERS, DELAY)

    assert [b.switch.kind for b in scores.blocks] == [
        SwitchKind.SECONDS,
        SwitchKind.SECONDS,
        SwitchKind.SECONDS,
        SwitchKind.PENDING,
    ]
    assert block(scores, 30.0).switch.seconds == 5.0
    assert scores.switch_seconds == (7.0, 5.0, 8.0)
    assert scores.median_switch_seconds == 7.0
    assert BlockScores(()).median_switch_seconds is None


# ---------------------------------------------------------------------------
# multi-class
# ---------------------------------------------------------------------------


def test_the_block_class_is_the_highest_mean_probability_not_the_majority_vote() -> None:
    classes = Classes((("a", ("a",)), ("b", ("b",)), ("c", ("c",))))
    markers = (Marker(0.0, "b"), Marker(3.0, "a"))
    probabilities = np.array([[0.5, 0.45, 0.05], [0.5, 0.45, 0.05], [0.0, 1.0, 0.0]])
    ends = np.array([0.0, 1.0, 2.0])
    predictions = Predictions(ends, probabilities, np.zeros(3), np.zeros(3))

    first = score_blocks(predictions, classes, markers, 0.0).blocks[0]

    assert np.bincount(predictions.predicted).argmax() == 0  # the majority says a
    assert first.predicted == 1
    assert first.mean_probability == pytest.approx(1.9 / 3)


# ---------------------------------------------------------------------------
# trials
# ---------------------------------------------------------------------------

TIMES = np.array([-1.0, 0.0, 1.5, 2.0])


def test_a_trial_takes_the_latest_prediction_at_or_before_onset_plus_t() -> None:
    # A task trial at 20 s; ends 18–23 predict rest at 18 and 19, task at 20, 21, then rest.
    predictions = predictions_from(18.0, [REST, REST, TASK, TASK, REST, REST])

    trials = score_trials(predictions, CLASSES, (Marker(20.0, "task"),), TIMES)

    # t −1 → the end at 19; t 0 → exactly at 20; t 1.5 → still 21; t 2 → exactly at 22.
    np.testing.assert_array_equal(trials.predicted, [[REST, TASK, TASK, REST]])
    np.testing.assert_array_equal(trials.balanced_accuracy, [0.0, 1.0, 1.0, 0.0])
    np.testing.assert_array_equal(trials.onsets, [20.0])
    np.testing.assert_array_equal(trials.expected, [TASK])
    np.testing.assert_array_equal(trials.n_trials, [1, 1, 1, 1])
    assert trials.chance == 0.5


def test_a_trial_does_not_count_before_the_first_prediction() -> None:
    predictions = predictions_from(20.5, [TASK, TASK, TASK])

    trials = score_trials(predictions, CLASSES, (Marker(20.0, "task"),), TIMES)

    np.testing.assert_array_equal(trials.predicted, [[NO_CLASS, NO_CLASS, TASK, TASK]])
    np.testing.assert_array_equal(trials.n_trials, [0, 0, 1, 1])
    assert np.isnan(trials.balanced_accuracy[:2]).all()
    assert np.isnan(trials.recall[:2]).all()


def test_a_trial_does_not_count_past_the_newest_end() -> None:
    predictions = predictions_from(18.0, [TASK, TASK, TASK])  # ends 18, 19, 20

    trials = score_trials(predictions, CLASSES, (Marker(20.0, "task"),), TIMES)

    np.testing.assert_array_equal(trials.n_trials, [1, 1, 0, 0])


def test_later_predictions_never_change_what_a_moment_already_had() -> None:
    predictions = predictions_from(15.0, [REST, TASK] * 20)
    markers = (Marker(20.0, "task"), Marker(30.0, "rest"))
    whole = score_trials(predictions, CLASSES, markers)

    early = score_trials(predictions.up_to(33.0), CLASSES, markers)

    counted = early.predicted != NO_CLASS
    assert counted.any()
    assert (~counted).any()
    np.testing.assert_array_equal(early.predicted[counted], whole.predicted[counted])


def test_markers_in_no_class_are_not_trials() -> None:
    trials = score_trials(perfect(70.0), CLASSES, MARKERS, TIMES)

    np.testing.assert_array_equal(trials.onsets, [20.0, 30.0, 45.0, 55.0])
    np.testing.assert_array_equal(trials.expected, [TASK, REST, TASK, REST])


def test_the_accuracy_is_the_mean_recall_over_the_classes_with_a_trial() -> None:
    classes = Classes((("a", ("a",)), ("b", ("b",)), ("c", ("c",))))
    markers = (Marker(10.0, "a"), Marker(11.0, "a"), Marker(12.0, "a"), Marker(13.0, "b"))
    ends = np.array([9.0, 10.0, 11.0, 12.0, 13.0, 14.0])
    # At t 0 the trials of a get a, a, b (recall 2/3), the trial of b gets b (recall 1), c has none.
    predictions = one_hot(ends, np.array([0, 0, 0, 1, 1, 1]), 3)

    trials = score_trials(predictions, classes, markers, np.array([0.0]))

    np.testing.assert_allclose(trials.recall[0, :2], [2 / 3, 1.0])
    assert math.isnan(trials.recall[0, 2])
    assert trials.balanced_accuracy[0] == pytest.approx((2 / 3 + 1) / 2)
    assert trials.n_trials[0] == 4
    assert trials.chance == pytest.approx(1 / 3)


def test_some_of_the_markers_score_those_trials_alone() -> None:
    predictions = perfect(70.0)

    trials = score_trials(predictions, CLASSES, MARKERS[3:], TIMES)

    np.testing.assert_array_equal(trials.onsets, [45.0, 55.0])


def test_no_trial_or_no_prediction_scores_nothing() -> None:
    without_trials = score_trials(perfect(40.0), CLASSES, (Marker(0.0, "baseline"),), TIMES)
    without_predictions = score_trials(Predictions.empty(2), CLASSES, MARKERS, TIMES)

    for trials in (without_trials, without_predictions):
        np.testing.assert_array_equal(trials.n_trials, [0, 0, 0, 0])
        assert np.isnan(trials.balanced_accuracy).all()


def test_the_scores_hold_the_trials_at_the_default_times_read_only() -> None:
    trials = score(perfect(70.0), CLASSES, MARKERS, DELAY).trials

    np.testing.assert_array_equal(trials.times_seconds, np.arange(-5.0, 16.0))
    np.testing.assert_array_equal(TRIAL_TIMES_SECONDS, trials.times_seconds)
    for array in (trials.times_seconds, trials.predicted, trials.balanced_accuracy, trials.recall):
        assert not array.flags.writeable


# ---------------------------------------------------------------------------
# the objective
# ---------------------------------------------------------------------------

CURVE_TIMES = np.arange(-5.0, 16.0)


def curve(accuracy: np.ndarray, times: np.ndarray = CURVE_TIMES) -> TrialScores:
    """Return a curve with these balanced accuracies; the rest doesn't matter here."""
    n = len(times)
    return TrialScores(
        times,
        np.empty(0),
        np.empty(0, dtype=np.int64),
        np.empty((0, n), dtype=np.int64),
        accuracy,
        np.full((n, 2), np.nan),
        np.full(n, 10, dtype=np.int64),
        0.5,
    )


def test_the_objective_is_the_mean_over_one_to_ten_seconds_both_included() -> None:
    accuracy = np.zeros(len(CURVE_TIMES))
    accuracy[(CURVE_TIMES >= 1) & (CURVE_TIMES <= 10)] = np.arange(10.0)  # 0 … 9 at t = 1 … 10

    assert selection_objective(curve(accuracy)) == pytest.approx(4.5)


def test_the_objective_is_nan_with_a_time_without_a_trial() -> None:
    accuracy = np.full(len(CURVE_TIMES), 0.7)
    accuracy[CURVE_TIMES == 3.0] = np.nan

    assert math.isnan(selection_objective(curve(accuracy)))


def test_a_curve_without_the_objectives_times_is_refused() -> None:
    times = np.array([-5.0, 15.0])

    with pytest.raises(ValueError, match="none within 1–10 s"):
        selection_objective(curve(np.full(2, 0.7), times))


# ---------------------------------------------------------------------------
# behaviour and held since
# ---------------------------------------------------------------------------


def test_behaviour() -> None:
    predictions = predictions_from(0.0, [REST, REST, TASK, TASK, TASK, REST, REST])

    found = behaviour(predictions, 2)

    np.testing.assert_allclose(found.share, [4 / 7, 3 / 7])
    assert found.switches == 2
    assert found.switches_per_minute == pytest.approx(2 / (6 / 60))
    assert behaviour(Predictions.empty(2), 2) is None
    assert math.isnan(behaviour(predictions_from(0.0, [TASK]), 2).switches_per_minute)


def test_holds_end_at_a_switch_and_the_running_one_is_not_counted() -> None:
    # rest 0–1, task 2–4, rest 5–6, task 7 (running)
    predictions = predictions_from(0.0, [REST, REST, TASK, TASK, TASK, REST, REST, TASK])

    found = behaviour(predictions, 2)

    assert found.switches == 3
    assert found.median_hold_seconds == 2.0  # holds of 2, 3 and 2 s
    np.testing.assert_allclose(found.median_hold_by_class, [2.0, 3.0])


def test_a_single_run_has_no_holds() -> None:
    found = behaviour(predictions_from(0.0, [TASK, TASK, TASK]), 2)

    assert math.isnan(found.median_hold_seconds)
    assert np.isnan(found.median_hold_by_class).all()
    assert math.isnan(behaviour(predictions_from(0.0, [TASK]), 2).median_hold_seconds)


def test_mean_probability_is_over_the_predictions_of_each_class() -> None:
    probabilities = np.array([[0.9, 0.1], [0.7, 0.3], [0.2, 0.8]])
    n = len(probabilities)
    predictions = Predictions(np.arange(3.0), probabilities, np.full(n, np.nan), np.zeros(n))

    found = behaviour(predictions, 2)

    np.testing.assert_allclose(found.mean_probability, [0.8, 0.8])
    never = behaviour(predictions_from(0.0, [REST, REST]), 2).mean_probability
    assert never[REST] == 1.0
    assert math.isnan(never[TASK])


def test_uncertain_predictions_are_strictly_below_the_threshold() -> None:
    p = UNCERTAIN_PROBABILITY
    probabilities = np.array([[p, 1 - p], [p - 0.01, 1 - p + 0.01], [0.99, 0.01], [0.5, 0.5]])
    n = len(probabilities)
    predictions = Predictions(np.arange(4.0), probabilities, np.full(n, np.nan), np.zeros(n))

    found = behaviour(predictions, 2)

    # P 0.60 is not uncertain; P 0.59 and P 0.50 are
    assert found.uncertain_share == pytest.approx(2 / 4)


def test_held_since() -> None:
    assert held_since(predictions_from(10.0, [REST, TASK, TASK, REST, REST])) == 13.0
    assert held_since(predictions_from(10.0, [TASK, TASK])) == 10.0
    assert held_since(Predictions.empty(2)) is None
