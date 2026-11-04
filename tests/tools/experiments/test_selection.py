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
    ConfigurationScore,
    check_same_trials,
    nested_selection,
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


def score(subject: str, configuration: str, level: float, model: str = "lda") -> ConfigurationScore:
    return ConfigurationScore(subject, "L1", model, configuration, {ALL_TRIALS: curve(level)})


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
        ConfigurationScore(subject, "L2", "x", "a", {ALL_TRIALS: curve(0.4)})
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


def trials_score(configuration: str, counted_at_three: bool, subject: str = "01", scheme="L1"):
    return ConfigurationScore(
        subject, scheme, "lda", configuration, {ALL_TRIALS: counted_curve(counted_at_three)}
    )


def test_configurations_graded_on_the_same_trials_pass() -> None:
    check_same_trials([trials_score("a", True), trials_score("b", True)])


def test_configurations_graded_on_different_trials_are_refused() -> None:
    scores = [trials_score("a", True), trials_score("b", False)]

    with pytest.raises(ValueError, match="L1 01: a and b are graded on different trials"):
        check_same_trials(scores)
    with pytest.raises(ValueError, match="graded on different trials"):
        nested_selection(scores)


def test_only_the_objectives_times_have_to_match() -> None:
    scores = [trials_score("a", True), trials_score("b", False)]

    check_same_trials(scores, seconds=(4.0, 10.0))  # t = 3 s is outside it


def test_each_subject_and_scheme_has_its_own_trials() -> None:
    check_same_trials(
        [
            trials_score("a", True, subject="01"),
            trials_score("a", False, subject="02"),
            trials_score("b", False, subject="01", scheme="L2"),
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
        ConfigurationScore("02", "L1", "lda", "a", {ALL_TRIALS: gap}),
    ]

    with pytest.raises(ValueError, match="L1 lda a: 02 has a time within 1–10 s without a trial"):
        nested_selection(scores)


def test_the_apps_accuracy_is_the_objective_of_the_same_predictions(tmp_path: Path) -> None:
    recording = helpers.classify_recording(np.random.default_rng(0))
    path = helpers.fixture_model(tmp_path / "model.json", recording)
    settings = SessionSettings(helpers.SYNTHETIC_MARKERS, FirstSeconds(20.0))
    snapshot = helpers.session_at(recording, 120.0, settings, [LoadModel(path)])
    markers = helpers.SYNTHETIC_MARKERS.translate(snapshot.markers)

    curves = score_groups(snapshot.model.predictions, helpers.REST_VS_TASK, {ALL_TRIALS: markers})
    score = ConfigurationScore("01", "L1", "lda", "a", curves)
    other = ConfigurationScore("02", "L1", "lda", "a", curves)

    objective = nested_selection([score, other])[0].objective_on_others
    tile = scores_view(snapshot, snapshot.model, ("#000000", "#ffffff")).tiles[0]
    assert selection_objective(curves[ALL_TRIALS]) == objective
    assert not math.isnan(objective)
    assert tile.number == f"{objective:.2f}"
