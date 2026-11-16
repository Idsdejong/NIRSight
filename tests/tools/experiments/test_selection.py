"""Nested selection, on hand-made curves: the target's own score never decides."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.app.views.classify.scores import scores_view
from fnirs_analyses.classify.model import NO_CLASS
from fnirs_analyses.classify.scoring import TrialScores, selection_objective
from fnirs_analyses.core.baseline import FirstSeconds
from fnirs_analyses.session.commands import LoadModel
from fnirs_analyses.session.settings import SessionSettings
from tests.fnirs_analyses import helpers
from tools.experiments.batch_scoring import score_groups
from tools.experiments.selection import (
    DELAY_MARGIN,
    OVERALL,
    ConfigurationScore,
    check_same_trials,
    development_objectives,
    development_selection,
    nested_selection,
    total_delay_seconds,
)
from tools.experiments.splits import ALL_TRIALS

TIMES = np.arange(-5.0, 16.0)


def curve(level: float, times: np.ndarray = TIMES) -> TrialScores:
    """Return a curve at ``level`` over t = 1–10 s, and at 0 elsewhere so nothing else counts."""
    accuracy = np.where((times >= 1) & (times <= 10), level, 0.0)
    n = len(times)
    return TrialScores(
        times.copy(),
        np.empty(0),
        np.empty(0, dtype=np.int64),
        np.empty((0, n), dtype=np.int64),
        accuracy,
        np.full((n, 2), np.nan),
        np.full(n, 10, dtype=np.int64),
        0.5,
    )


def score(
    subject: str, configuration: str, level: float, model: str = "lda", split: str = "run-1-to-2"
) -> ConfigurationScore:
    return ConfigurationScore(
        subject, split, "L1", model, configuration, {ALL_TRIALS: curve(level)}
    )


def test_a_subject_gets_the_best_configuration_on_the_others_even_when_another_suits_it() -> None:
    scores = [
        # "a" is better on 02 and 03; "b" is far better on 01 alone, and best on average.
        score("01", "a", 0.50),
        score("01", "b", 0.99),
        score("02", "a", 0.80),
        score("02", "b", 0.60),
        score("03", "a", 0.80),
        score("03", "b", 0.60),
    ]

    found = {item.subject: item for item in nested_selection(scores)}

    assert found["01"].configuration == "a"  # its own 0.99 for b plays no part
    assert found["01"].objective_on_others == pytest.approx(0.8)
    assert found["01"].curves[ALL_TRIALS].balanced_accuracy[TIMES == 1.0] == 0.50
    # For 02: b's mean on the others is (0.99 + 0.60) / 2, above a's (0.50 + 0.80) / 2.
    assert found["02"].configuration == "b"
    assert found["02"].objective_on_others == pytest.approx((0.99 + 0.60) / 2)
    assert found["03"].configuration == "b"


def test_there_is_one_selection_per_scheme_model_and_subject() -> None:
    scores = [score(subject, "a", 0.7, model) for subject in ("01", "02") for model in ("x", "y")]
    scores += [
        ConfigurationScore(subject, "run-1-to-2", "L2", "x", "a", {ALL_TRIALS: curve(0.4)})
        for subject in ("01", "02")
    ]

    found = nested_selection(scores)

    assert [(item.scheme, item.model, item.subject) for item in found] == [
        ("L1", "x", "01"),
        ("L1", "x", "02"),
        ("L1", "y", "01"),
        ("L1", "y", "02"),
        ("L2", "x", "01"),
        ("L2", "x", "02"),
    ]


def test_a_tie_goes_to_the_first_configuration_of_the_grid() -> None:
    scores = [
        score("01", "first", 0.7),
        score("01", "second", 0.7),
        score("02", "first", 0.7),
        score("02", "second", 0.7),
    ]

    assert {item.configuration for item in nested_selection(scores)} == {"first"}


def counted_curve(counted_at_three: bool) -> TrialScores:
    """Return a curve of two trials; the second counts at t = 3 s only when ``counted_at_three``."""
    base = curve(0.7)
    predicted = np.zeros((2, len(TIMES)), dtype=np.int64)
    predicted[1, TIMES == 3.0] = 0 if counted_at_three else NO_CLASS
    object.__setattr__(base, "predicted", predicted)
    object.__setattr__(base, "onsets", np.array([10.0, 20.0]))
    return base


def trials_score(
    configuration: str,
    counted_at_three: bool,
    subject: str = "01",
    scheme: str = "L1",
    split: str = "run-1-to-2",
) -> ConfigurationScore:
    return ConfigurationScore(
        subject, split, scheme, "lda", configuration, {ALL_TRIALS: counted_curve(counted_at_three)}
    )


def test_configurations_graded_on_the_same_trials_pass() -> None:
    check_same_trials([trials_score("a", True), trials_score("b", True)])


def test_configurations_graded_on_different_trials_are_refused() -> None:
    scores = [trials_score("a", True), trials_score("b", False)]

    with pytest.raises(
        ValueError, match="L1 01 run-1-to-2: a and b are graded on different trials"
    ):
        check_same_trials(scores)
    with pytest.raises(ValueError, match="graded on different trials"):
        nested_selection(scores)


def test_only_the_objectives_times_have_to_match() -> None:
    scores = [trials_score("a", True), trials_score("b", False)]

    check_same_trials(scores, seconds=(4.0, 10.0))  # t = 3 s is outside it


def test_each_subject_scheme_and_split_has_its_own_trials() -> None:
    check_same_trials(
        [
            trials_score("a", True, subject="01"),
            trials_score("a", False, subject="02"),
            trials_score("b", False, subject="01", scheme="L2"),
            trials_score("b", False, subject="01", split="run-3-to-1"),
        ]
    )


def test_selecting_on_others_needs_another_subject() -> None:
    with pytest.raises(ValueError, match="L1 lda: selecting on other subjects needs two or more"):
        nested_selection([score("01", "a", 0.7)])


def test_a_configuration_without_every_subject_is_refused() -> None:
    scores = [score("01", "a", 0.7), score("02", "a", 0.7), score("01", "b", 0.7)]

    with pytest.raises(ValueError, match="L1 lda b has no score for 02"):
        nested_selection(scores)


def test_an_objective_without_a_value_is_refused() -> None:
    gap = curve(0.7)
    accuracy = gap.balanced_accuracy.copy()
    accuracy[TIMES == 3.0] = np.nan
    object.__setattr__(gap, "balanced_accuracy", accuracy)
    scores = [
        score("01", "a", 0.7),
        ConfigurationScore("02", "run-1-to-2", "L1", "lda", "a", {ALL_TRIALS: gap}),
    ]

    with pytest.raises(ValueError, match="L1 lda a: 02 has a time within 1–10 s without a trial"):
        nested_selection(scores)
    with pytest.raises(ValueError, match="02 run-1-to-2 has a time within 1–10 s without a trial"):
        development_selection(scores)


def test_the_apps_accuracy_is_the_objective_of_the_same_predictions(tmp_path: Path) -> None:
    recording = helpers.classify_recording(np.random.default_rng(0))
    path = helpers.fixture_model(tmp_path / "model.json", recording)
    settings = SessionSettings(helpers.SYNTHETIC_MARKERS, FirstSeconds(20.0))
    snapshot = helpers.session_at(recording, 120.0, settings, [LoadModel(path)])
    markers = helpers.SYNTHETIC_MARKERS.translate(snapshot.markers)

    curves = score_groups(snapshot.model.predictions, helpers.REST_VS_TASK, {ALL_TRIALS: markers})
    score = ConfigurationScore("01", "run-1-to-2", "L1", "lda", "a", curves)
    other = ConfigurationScore("02", "run-1-to-2", "L1", "lda", "a", curves)

    objective = nested_selection([score, other])[0].objective_on_others
    tile = scores_view(snapshot, snapshot.model, ("#000000", "#ffffff")).tiles[0]
    assert selection_objective(curves[ALL_TRIALS]) == objective
    assert not math.isnan(objective)
    assert tile.number == f"{objective:.2f}"


def test_development_selection_weighs_each_subject_once_whatever_its_splits() -> None:
    scores = [
        # 01 has two splits, 02 one. Over subjects, b wins (0.725 > 0.7); pooling the three
        # splits would pick a ((0.9 + 0.9 + 0.5) / 3 > (0.6 + 0.6 + 0.85) / 3).
        score("01", "a", 0.9, split="run-1-to-3"),
        score("01", "a", 0.9, split="run-3-to-1"),
        score("02", "a", 0.5, split="run-1-to-3"),
        score("01", "b", 0.6, split="run-1-to-3"),
        score("01", "b", 0.6, split="run-3-to-1"),
        score("02", "b", 0.85, split="run-1-to-3"),
    ]
    scores = [item for item in scores if (item.subject, item.split) != ("02", "run-3-to-1")]

    objectives = development_objectives(scores)
    (lda, overall) = development_selection(scores)

    assert [item.configuration for item in objectives] == ["a", "b"]
    assert objectives[1].by_subject == pytest.approx({"01": 0.6, "02": 0.85})
    assert (lda.pool, lda.configuration) == ("lda", "b")
    assert lda.objective_on_dev == pytest.approx(0.725)
    assert (overall.pool, overall.configuration) == (OVERALL, "b")


def test_a_test_score_never_changes_the_choice() -> None:
    development = [score(subject, "a", 0.7) for subject in ("01", "02")] + [
        score(subject, "b", 0.6) for subject in ("01", "02")
    ]
    # On the test, b is far better: a choice that saw it would flip.
    test = [score(subject, "a", 0.5) for subject in ("03", "04")] + [
        score(subject, "b", 0.99) for subject in ("03", "04")
    ]

    lda, _ = development_selection(development, test)

    assert lda.configuration == "a"
    assert lda.objective_on_dev == pytest.approx(0.7)
    assert [(item.subject, item.configuration) for item in lda.test] == [("03", "a"), ("04", "a")]
    assert development_selection(development)[0].test == ()  # before the test, no test scores


def test_each_model_has_its_choice_and_overall_is_the_best_of_all() -> None:
    scores = [
        score(subject, configuration, level, model)
        for subject in ("01", "02")
        for model, configuration, level in (
            ("lda", "a", 0.6),
            ("lda", "b", 0.7),
            ("svm", "a", 0.8),
            ("svm", "b", 0.5),
        )
    ]

    found = development_selection(scores)

    assert [(item.pool, item.model, item.configuration) for item in found] == [
        ("lda", "lda", "b"),
        ("svm", "svm", "a"),
        (OVERALL, "svm", "a"),
    ]


def test_a_development_tie_goes_to_the_first_configuration_of_the_grid() -> None:
    scores = [score(subject, name, 0.7) for subject in ("01", "02") for name in ("first", "then")]

    assert {item.configuration for item in development_selection(scores)} == {"first"}


def test_within_the_margin_the_smallest_total_delay_is_chosen() -> None:
    levels = {"best": 0.72, "close": 0.715, "quick": 0.711, "quickest": 0.70}
    scores = [
        score(subject, name, level) for subject in ("01", "02") for name, level in levels.items()
    ]
    delays = {
        ("L1", "lda", "best"): 6.9,
        ("L1", "lda", "close"): 4.9,
        ("L1", "lda", "quick"): 3.9,
        ("L1", "lda", "quickest"): 1.0,  # 2 pp below the best: outside the margin
    }

    lda, overall = development_selection(scores, delays=delays)

    assert DELAY_MARGIN == 0.01
    assert (lda.configuration, overall.configuration) == ("quick", "quick")
    assert lda.objective_on_dev == pytest.approx(0.711)
    assert development_selection(scores)[0].configuration == "best"  # no delays: the best


def test_an_unknown_delay_never_wins_on_delay_and_equal_delays_go_to_the_better() -> None:
    levels = {"detrend": 0.72, "slower": 0.715, "same": 0.712, "better": 0.714}
    scores = [
        score(subject, name, level) for subject in ("01", "02") for name, level in levels.items()
    ]
    delays = {
        ("L1", "lda", "detrend"): None,
        ("L1", "lda", "slower"): 5.0,
        ("L1", "lda", "same"): 3.0,
        ("L1", "lda", "better"): 3.0,
    }

    assert development_selection(scores, delays=delays)[0].configuration == "better"
    alone = {("L1", "lda", "detrend"): None}
    only = [item for item in scores if item.configuration == "detrend"]
    assert development_selection(only, delays=alone)[0].configuration == "detrend"


def test_the_total_delay_is_the_group_delay_plus_half_the_window() -> None:
    assert total_delay_seconds(1.9, 8.0) == pytest.approx(5.9)
    assert total_delay_seconds(None, 8.0) is None


def test_a_split_in_both_development_and_test_is_refused() -> None:
    development = [score("01", "a", 0.7), score("02", "a", 0.7)]
    test = [score("02", "a", 0.7), score("03", "a", 0.7)]

    with pytest.raises(
        ValueError, match=r"\[\('02', 'run-1-to-2'\)\] are both development and test"
    ):
        development_selection(development, test)


def test_a_configuration_without_every_split_is_refused_on_development() -> None:
    scores = [
        score("01", "a", 0.7, split="run-1-to-3"),
        score("01", "a", 0.7, split="run-3-to-1"),
        score("01", "b", 0.7, split="run-1-to-3"),
    ]

    with pytest.raises(ValueError, match="L1 lda b has no score for 01 run-3-to-1"):
        development_selection(scores)


def test_a_chosen_configuration_without_a_test_score_is_refused() -> None:
    development = [score("01", "a", 0.7), score("01", "b", 0.6)]

    with pytest.raises(ValueError, match="L1 lda a, chosen for lda, has no test score"):
        development_selection(development, [score("03", "b", 0.7)])


def test_nested_selection_takes_one_split_per_subject() -> None:
    scores = [
        score("01", "a", 0.7, split="run-1-to-3"),
        score("01", "a", 0.7, split="run-3-to-1"),
        score("02", "a", 0.7, split="run-1-to-3"),
        score("02", "a", 0.7, split="run-3-to-1"),
    ]

    with pytest.raises(ValueError, match="nested selection takes one per subject"):
        nested_selection(scores)
