"""The own-recording schemes: rest is still + late rest, 18 against 18 per run; trials are grouped
by the previous cued trial; the pooled scores, bootstrap, permutations and sign flips are what the
record's plan says."""

from __future__ import annotations

import numpy as np
import pytest

from fnirs_analyses.classify.model import NO_CLASS, Classes
from fnirs_analyses.classify.predictions import Predictions
from fnirs_analyses.classify.scoring import score_trials
from fnirs_analyses.core.events import Marker
from tools.experiments import own_recording_schemes as own
from tools.experiments.own_recording_schemes import (
    AFTER_STILL,
    AFTER_TAP,
    DRAWS,
    LATE_REST_GROUP,
    SCHEMES_BY_NAME,
    STILL_GROUP,
    TIMES,
    LateRestCache,
    Pooled,
    balanced,
    bootstrap_curves,
    check_late_rests,
    class_weights,
    null_curves,
    peak_time,
    permuted_labels,
    pooled_scores,
    quantities,
    recording,
    setup_for,
    sign_flip_p,
    trial_groups,
    two_sided_p,
)
from tools.experiments.sweep import Configuration
from tools.training.train_eps_finger_tapping_2026 import LATE_REST
from tools.training.training import (
    balanced_logistic_regression,
    logistic_regression,
    shrinkage_lda,
)


def test_the_rest_class_is_still_and_late_rest_and_the_finger_schemes_have_none() -> None:
    l1, l3 = SCHEMES_BY_NAME["L1"].classes, SCHEMES_BY_NAME["L3"].classes
    assert l1.index_of("still") == l1.index_of(LATE_REST) == l1.names.index("rest")
    assert l3.index_of("still") == l3.index_of(LATE_REST) == 0
    assert l1.index_of("rest") == NO_CLASS  # the between-trial rest is in no class
    assert "rest" not in SCHEMES_BY_NAME["L2b"].classes.names
    assert SCHEMES_BY_NAME["L3b"].classes.names == ("thumb", "index_middle", "ring_little")


def test_trials_are_grouped_by_the_previous_cued_trial() -> None:
    names = ["thumb", "rest", "still", "rest", LATE_REST, "index", "rest", "ring", "rest"]
    markers = [Marker(10.0 * i, name) for i, name in enumerate(names)]

    groups = trial_groups(markers)

    assert groups == {
        0.0: "",  # the first tap has no previous trial
        20.0: STILL_GROUP,
        40.0: LATE_REST_GROUP,
        50.0: AFTER_STILL,  # the late rest isn't a cued trial: the still is the previous one
        70.0: AFTER_TAP,
    }


def _pooled(expected: list[int], predicted: list[list[int]], runs: list[int]) -> Pooled:
    m = len(TIMES)
    rows = np.array([(row * m)[:m] for row in predicted], dtype=np.int64)
    classes = Classes((("a", ("a",)), ("b", ("b",))))
    n = len(expected)
    return Pooled(
        classes,
        rows,
        np.array(expected, dtype=np.int64),
        np.array(runs),
        np.arange(n, dtype=np.float64),
        ("a",) * n,
        ("",) * n,
    )


def test_pooled_scores_are_what_score_trials_gives() -> None:
    classes = Classes((("a", ("a",)), ("b", ("b",))))
    rng = np.random.default_rng(1)
    ends = np.arange(0.0, 200.0, 1.0) + 0.5
    probabilities = rng.random((len(ends), 2))
    predictions = Predictions(ends, probabilities, ends * np.nan, ends * np.nan)
    markers = [
        Marker(t, name) for t, name in ((20.0, "a"), (60.0, "b"), (100.0, "a"), (150.0, "b"))
    ]
    scores = score_trials(predictions, classes, markers, TIMES, within_trial=False)

    found = pooled_scores(scores.predicted, scores.expected, scores.onsets, 2)

    np.testing.assert_array_equal(found.balanced_accuracy, scores.balanced_accuracy)
    np.testing.assert_array_equal(found.recall, scores.recall)
    np.testing.assert_array_equal(found.n_trials, scores.n_trials)


def test_the_bootstrap_of_the_trials_themselves_and_the_unpermuted_null_give_the_curve() -> None:
    pooled = _pooled([0, 0, 1, 1, 1], [[0], [1], [1], [NO_CLASS], [0]], [1, 1, 1, 2, 2])
    curve = pooled.scores().balanced_accuracy
    identity = [np.tile(np.flatnonzero(pooled.expected == k), (3, 1)) for k in (0, 1)]

    np.testing.assert_allclose(bootstrap_curves(pooled, identity), np.tile(curve, (3, 1)))
    np.testing.assert_allclose(null_curves(pooled, pooled.expected[None]), curve[None])
    # Every class at 0.5 here: a has one of two right, b one of two scored.
    np.testing.assert_allclose(curve, 0.5)


def test_labels_are_permuted_within_each_run() -> None:
    expected = np.array([0, 1, 1, 0, 0, 1, 1])
    runs = np.array([1, 1, 1, 2, 2, 2, 2])

    labels = permuted_labels(expected, runs, 0)

    assert labels.shape == (DRAWS, 7)
    for run in (1, 2):
        members = runs == run
        np.testing.assert_array_equal(
            np.sort(labels[:, members], axis=1), np.tile(np.sort(expected[members]), (DRAWS, 1))
        )
    assert len({tuple(row) for row in labels[:50]}) > 1


def test_quantities_follow_the_plan() -> None:
    curve = np.linspace(0.0, 1.0, len(TIMES))
    found = quantities(curve, peak_time(curve))

    assert found["objective"] == pytest.approx(curve[(TIMES >= 1) & (TIMES <= 10)].mean())
    assert found["before_onset"] == pytest.approx(curve[(TIMES >= -5) & (TIMES <= -1)].mean())
    assert found["rise"] == pytest.approx(found["objective"] - found["before_onset"])
    assert found["at_0s"] == pytest.approx(curve[TIMES == 0][0])
    assert peak_time(curve) == 10.0
    assert peak_time(np.where(TIMES >= 3, 0.7, 0.2)) == 3.0  # the first on a tie


def test_two_sided_p_counts_the_draws_at_least_as_far_from_the_centre() -> None:
    null = np.array([0.4, 0.5, 0.6, 0.7])
    assert two_sided_p(0.6, null, 0.5) == pytest.approx(4 / 5)  # 0.4, 0.6 and 0.7
    assert two_sided_p(0.9, null, 0.5) == pytest.approx(1 / 5)


def test_class_weights_give_the_balanced_mean_and_a_null_rise_isnt_significant() -> None:
    expected = np.array([0, 0, 0, 1])
    weights = class_weights(expected, 2)
    assert weights.sum() == pytest.approx(1.0)
    assert weights @ np.array([1.0, 1.0, 1.0, 0.0]) == pytest.approx(0.5)
    assert sign_flip_p(np.zeros(4), expected, 2, 0) == 1.0
    strong = np.ones(40)
    assert sign_flip_p(strong, np.repeat([0, 1], 20), 2, 0) < 0.001


def test_balanced_weights_the_logistic_regression_and_gives_the_lda_uniform_priors() -> None:
    setup = setup_for(SCHEMES_BY_NAME["L3"].classes)
    logistic = Configuration("x", "L3", "logistic", setup, logistic_regression)
    lda = Configuration(
        "y", "L3", "lda", setup, shrinkage_lda, {"lineardiscriminantanalysis__shrinkage": "auto"}
    )

    assert balanced(logistic).factory is balanced_logistic_regression
    found = balanced(lda)
    assert found.factory is shrinkage_lda
    assert found.parameters["lineardiscriminantanalysis__priors"] == (0.25,) * 4
    assert found.parameters["lineardiscriminantanalysis__shrinkage"] == "auto"
    with pytest.raises(ValueError, match="tunes itself"):
        balanced(Configuration("z", "L3", "logistic", setup, logistic_regression, {}, {"C": [1]}))


def test_the_chosen_and_default_points_are_found_on_every_scheme() -> None:
    if not recording(1).is_file():
        pytest.skip(f"needs {recording(1)}")
    found, longest = own.configurations()

    assert longest == 10.0
    assert {item.id for (name, _), item in found.items() if name == own.CHOSEN} == {"047b7c4010"}
    assert {item.id for (name, _), item in found.items() if name == own.DEFAULT} == {"d97983d73e"}
    chosen = found[own.CHOSEN, "L1"]
    assert chosen.setup.window.window_seconds == 4.0
    assert chosen.factory is balanced_logistic_regression
    assert found[own.DEFAULT, "L1"].setup.window.window_seconds == 10.0


@pytest.mark.parametrize("run", own.RUNS)
def test_the_late_rests_give_18_rests_against_18_taps_in_every_run(run: int) -> None:
    path = recording(run)
    if not path.is_file():
        pytest.skip(f"needs {path}")
    setup = setup_for(SCHEMES_BY_NAME["L1"].classes)
    prepared = LateRestCache().prepared(path, setup)

    assert check_late_rests(prepared) == {"rest": 18, "tapping": 18}
    names = [marker.value for marker in prepared.translated_markers]
    assert names.count(LATE_REST) == 9
    assert names.count("still") == 9
