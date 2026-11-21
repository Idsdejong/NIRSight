"""The own-recording schemes: rest is the cued rest ``still`` plus the late rest, 2 × the stills
against 18 taps per run; trials are grouped by the previous cued trial and the matched control
keeps the stills and taps after a tap; leaving one run out uses only the design's runs; the bad
pairs reach the record; the macro names carry the design's prefix; the pooled scores, bootstrap,
permutations and sign flips are what the record's plan says."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from fnirs_analyses.classify.model import NO_CLASS, Classes
from fnirs_analyses.classify.predictions import Predictions
from fnirs_analyses.classify.scoring import score_trials
from fnirs_analyses.core.baseline import BaselineMarkers
from fnirs_analyses.core.events import Marker
from tools.experiments import own_recording_schemes as own
from tools.experiments.offline_regimes import write_csv
from tools.experiments.own_recording_schemes import (
    AFTER_STILL,
    AFTER_TAP,
    DRAWS,
    LATE_REST_GROUP,
    SCHEMES_BY_NAME,
    STILL_AFTER_STILL,
    STILL_AFTER_TAP,
    TIMES,
    Design,
    LateRestCache,
    Pooled,
    balanced,
    bootstrap_curves,
    check_trials,
    class_weights,
    null_curves,
    numbers,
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
from tools.experiments.paper_numbers import write_numbers
from tools.experiments.subjects import SubjectInclusion
from tools.experiments.sweep import Configuration
from tools.training.training import (
    balanced_logistic_regression,
    logistic_regression,
    shrinkage_lda,
)

PREDICTABLE = Design("01", "pred", (1, 2, 3, 4, 5))


def test_the_rest_class_is_the_cued_and_the_late_rest_and_the_finger_schemes_have_none() -> None:
    l1, l3 = SCHEMES_BY_NAME["L1"].classes, SCHEMES_BY_NAME["L3"].classes
    assert l1.index_of("still") == l1.names.index("rest")
    assert l1.index_of("late rest") == l1.names.index("rest")
    assert l3.index_of("still") == 0
    assert l3.index_of("late rest") == 0
    assert l1.index_of("rest") == NO_CLASS  # the rest of a rest is in no class
    assert l1.classes[l1.names.index("rest")][1] == ("still", "late rest")
    assert "rest" not in SCHEMES_BY_NAME["L2b"].classes.names
    assert SCHEMES_BY_NAME["L3b"].classes.names == ("thumb", "index_middle", "ring_little")


def test_trials_are_grouped_by_the_previous_cued_trial() -> None:
    names = [
        "thumb", "rest", "still", "rest", "late rest", "index", "rest", "ring", "rest",
        "still", "rest", "late rest", "still", "rest", "late rest", "thumb",
    ]  # fmt: skip
    markers = [Marker(10.0 * i, name) for i, name in enumerate(names)]

    groups = trial_groups(markers)

    assert groups == {
        0.0: "",  # the first cued trial has no previous one
        20.0: STILL_AFTER_TAP,
        40.0: LATE_REST_GROUP,
        50.0: AFTER_STILL,  # neither the rest nor the late rest is a cued trial
        70.0: AFTER_TAP,
        90.0: STILL_AFTER_TAP,
        110.0: LATE_REST_GROUP,
        120.0: STILL_AFTER_STILL,
        140.0: LATE_REST_GROUP,
        150.0: AFTER_STILL,
    }
    assert trial_groups([Marker(0.0, "still"), Marker(10.0, "thumb")]) == {
        0.0: "",
        10.0: AFTER_STILL,
    }


def test_the_matched_control_keeps_the_stills_and_taps_after_a_tap() -> None:
    groups = (
        STILL_AFTER_TAP, STILL_AFTER_STILL, LATE_REST_GROUP, AFTER_TAP, AFTER_STILL, "",
    )  # fmt: skip
    n, m = len(groups), len(TIMES)
    pooled = Pooled(
        SCHEMES_BY_NAME["L1"].classes,
        np.zeros((n, m), dtype=np.int64),
        np.array([0, 0, 0, 1, 1, 1]),
        np.ones(n, dtype=np.int64),
        np.arange(n, dtype=np.float64),
        ("still", "still", "late rest", "thumb", "index", "ring"),
        groups,
    )

    matched = pooled.matched()

    assert matched.groups == (STILL_AFTER_TAP, AFTER_TAP)
    assert matched.names == ("still", "thumb")
    assert matched.onsets.tolist() == [0.0, 3.0]


def test_a_design_needs_a_letters_only_prefix_two_distinct_runs_and_a_still() -> None:
    assert PREDICTABLE.stills == 9
    assert Design("02", "bal", (1, 2), 14).stills == 14
    for stills in (0, -1):
        with pytest.raises(ValueError, match="one or more cued rests"):
            Design("02", "bal", (1, 2), stills)
    with pytest.raises(ValueError, match="letters only"):
        Design("01", "pred1", (1, 2))
    with pytest.raises(ValueError, match="two or more"):
        Design("01", "pred", (1,))
    with pytest.raises(ValueError, match="two or more"):
        Design("01", "pred", (1, 1))
    assert Design("02", "bal", (1, 2)).recordings() == (
        recording(1, subject="02"),
        recording(2, subject="02"),
    )
    assert recording(5, subject="01").name == "sub-01_task-motor_run-05_nirs.snirf"


def test_the_macro_names_start_with_the_designs_prefix() -> None:
    names = [number.name for number in numbers(Design("02", "bal", (1, 2, 3, 4, 5)))]

    assert all(name.startswith("bal") for name in names)
    assert not any(name.startswith("own") or "Chosen" in name for name in names)
    assert len(names) == len(set(names))
    for name in (
        "balLOneRiseHolmP",
        "balLOnePeakTime",
        "balLOneMatchedBeforeOnsetMean",
        "balLOneMatchedRiseP",
        "balLThreeMatchedObjectiveCiHigh",
        "balLTwoBDetectableAtFive",
        "balLThreeRecallRestCiLow",
        "balLThreeBConfusionThumbAsRingLittle",
        "balBadPairsMin",
        "balBadPairsMax",
    ):
        assert name in names
    assert "balLOneMatchedRiseHolmP" not in names  # Holm is over the four schemes only
    assert "balLOneAtZeroP" not in names  # p values for the three tested quantities only
    assert [n.name for n in numbers(PREDICTABLE)][0].startswith("pred")


class _FakeCache:
    """Windows that name their run's file, and prepared runs with a still and a tap."""

    def windows(self, path: Path, setup: object) -> SimpleNamespace:
        return SimpleNamespace(used=lambda: path)

    def prepared(self, path: Path, setup: object) -> SimpleNamespace:
        markers = (Marker(5.0, "index"), Marker(10.0, "still"), Marker(30.0, "thumb"))
        return SimpleNamespace(translated_markers=markers, baseline=SimpleNamespace(end=0.0))


def test_leaving_one_run_out_uses_only_the_designs_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    design = Design("01", "pred", (1, 2, 3))
    trained: dict[str, list[Path]] = {}

    def fake_fit(train, setup, name, model, factory, seed):
        trained[name] = list(train)
        return name

    def fake_score(predictions, classes, markers, times, within_trial):
        onsets = np.array([marker.time for marker in markers])
        return SimpleNamespace(
            predicted=np.zeros((len(onsets), len(times)), dtype=np.int64),
            expected=np.array([classes.index_of(m.value) for m in markers]),
            onsets=onsets,
        )

    monkeypatch.setattr(own, "fit", fake_fit)
    monkeypatch.setattr(own, "held_out_predictions", lambda model, test, every_window: None)
    monkeypatch.setattr(own, "score_trials", fake_score)
    configuration = SimpleNamespace(
        setup=SimpleNamespace(classes=SCHEMES_BY_NAME["L1"].classes), name="c", model="logistic"
    )

    pooled = own.score_runs(_FakeCache(), configuration, 4.0, design)  # type: ignore[arg-type]

    def runs_of(paths: list[Path]) -> list[int]:
        return [int(path.name.split("run-")[1][:2]) for path in paths]

    assert {name: runs_of(paths) for name, paths in trained.items()} == {
        "sub-01-run-1-held-out-c": [2, 3],
        "sub-01-run-2-held-out-c": [1, 3],
        "sub-01-run-3-held-out-c": [1, 2],
    }
    assert pooled.runs.tolist() == [1, 1, 1, 2, 2, 2, 3, 3, 3]
    assert pooled.groups == ("", STILL_AFTER_TAP, AFTER_STILL) * 3


def test_the_bad_pairs_reach_the_settings_the_csv_and_the_macros(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    design = Design("01", "pred", (1, 2, 3))
    calls = []

    def fake_inclusion(runs, *, baseline_rule):
        calls.append((dict(runs), baseline_rule))
        return [SubjectInclusion("01", tuple(runs["01"]), (0, 3, 1), False)]

    monkeypatch.setattr(own, "apply_inclusion", fake_inclusion)

    inclusion = own.bad_pairs(design)
    rows = own.quality_rows(design, inclusion)
    settings = own.quality_settings(design, inclusion)
    write_csv(tmp_path / own.QUALITY_FILE, rows)
    write_numbers(
        tmp_path / "numbers.tex",
        tmp_path,
        [n for n in numbers(design) if "BadPairs" in n.name],
    )

    ((runs, rule),) = calls
    assert runs == {"01": design.recordings()}
    assert isinstance(rule, BaselineMarkers)
    assert rows == [
        {"run": 1, "bad_pairs": 0},
        {"run": 2, "bad_pairs": 3},
        {"run": 3, "bad_pairs": 1},
    ]
    assert settings == {"per_run": {"1": 0, "2": 3, "3": 1}, "max_bad_pairs": 2, "included": False}
    text = (tmp_path / "numbers.tex").read_text(encoding="utf-8")
    assert "\\newcommand{\\predBadPairsMin}{0}" in text
    assert "\\newcommand{\\predBadPairsMax}{3}" in text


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


def test_balanced_weights_the_logistic_regression_and_refuses_anything_else() -> None:
    setup = setup_for(SCHEMES_BY_NAME["L3"].classes)
    logistic = Configuration("x", "L3", "logistic", setup, logistic_regression)
    lda = Configuration("y", "L3", "lda", setup, shrinkage_lda)

    assert balanced(logistic).factory is balanced_logistic_regression
    with pytest.raises(ValueError, match="no balanced form"):
        balanced(lda)
    with pytest.raises(ValueError, match="tunes itself"):
        balanced(Configuration("z", "L3", "logistic", setup, logistic_regression, {}, {"C": [1]}))


@pytest.mark.data
def test_the_chosen_point_is_found_on_every_scheme() -> None:
    if not recording(1, subject="01").is_file():
        pytest.skip(f"needs {recording(1, subject='01')}")
    found, longest = own.configurations(PREDICTABLE)

    assert longest == 10.0
    assert set(found) == set(SCHEMES_BY_NAME)
    assert {item.id for item in found.values()} == {"047b7c4010"}
    assert found["L1"].setup.window.window_seconds == 4.0
    assert all(item.factory is balanced_logistic_regression for item in found.values())


def _run_with(names: list[str]) -> SimpleNamespace:
    markers = tuple(Marker(10.0 * i, name) for i, name in enumerate(names))
    return SimpleNamespace(translated_markers=markers, ref=SimpleNamespace(describe=lambda: "run"))


def test_the_count_check_needs_a_late_rest_per_still_and_18_taps() -> None:
    taps = ["thumb"] * 18
    good = _run_with(["still", "rest", "late rest"] * 2 + taps)

    assert check_trials(good, 2) == {"rest": 4, "tapping": 18}  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="expected"):
        check_trials(good, 3)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="expected"):
        check_trials(_run_with(["still", "rest", "late rest"] * 2 + taps[1:]), 2)  # type: ignore[arg-type]
    # Four rests, but three stills and one late rest: not a late rest per still.
    with pytest.raises(ValueError, match="1 late rests"):
        check_trials(_run_with(["still"] * 3 + ["late rest"] + taps), 2)  # type: ignore[arg-type]


@pytest.mark.data
@pytest.mark.parametrize("run", PREDICTABLE.runs)
def test_every_run_of_sub_01_has_9_stills_9_late_rests_and_18_taps(run: int) -> None:
    path = recording(run, subject="01")
    if not path.is_file():
        pytest.skip(f"needs {path}")
    setup = setup_for(SCHEMES_BY_NAME["L1"].classes)
    prepared = LateRestCache().prepared(path, setup)

    assert check_trials(prepared, PREDICTABLE.stills) == {"rest": 18, "tapping": 18}
    names = [marker.value for marker in prepared.translated_markers]
    assert names.count("still") == 9
    assert names.count("late rest") == 9
    groups = trial_groups(prepared.translated_markers)
    stills = [groups[m.time] for m in prepared.translated_markers if m.value == "still"]
    # The predictable order: every still follows a tap, unless it is the run's first cued trial.
    assert stills.count(STILL_AFTER_TAP) >= 8
    assert set(stills) <= {STILL_AFTER_TAP, ""}
