"""The own-recording schemes: rest is the cued rest ``still`` plus the late rest, 2 × the stills
against 18 taps per run; trials are grouped by the previous cued trial and the matched control
keeps the stills and taps after a tap; leaving one run out uses only the design's runs; the bad
pairs reach the record; the macro names carry the design's prefix; the pooled scores, bootstrap,
permutations and sign flips are what the record's plan says. In the fixed order rest is the
10 s rest (marker 2), 16 against 15 taps per run, with no late rest, groups or matched control."""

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
    bootstrap_curves,
    check_trials,
    class_trials,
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
from tools.experiments.selection import OVERALL
from tools.experiments.subjects import SubjectInclusion

PREDICTABLE = Design("01", "pred", (1, 2, 3, 4, 5))
FIXED = Design("03", "fix", (1, 2, 3), fixed_order=True)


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
    monkeypatch.setattr(
        own, "held_out_predictions", lambda model, test, every_window, batched: None
    )
    monkeypatch.setattr(own, "score_trials", fake_score)
    monkeypatch.setattr(own, "windows_to_train_on", lambda configuration, windows, markers: windows)
    configuration = SimpleNamespace(
        setup=SimpleNamespace(classes=SCHEMES_BY_NAME["L1"].classes), name="c", model="logistic"
    )
    by_run = dict.fromkeys(design.runs, configuration)

    pooled = own.score_runs(_FakeCache(), by_run, 4.0, design)  # type: ignore[arg-type]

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


def _nested_trials(folder: Path, rows: list[tuple[int, str, str, float, int, int]]) -> None:
    """Write a unit's nested-trials.csv: per row the graded run, configuration, model, onset,
    class and the class predicted at every t."""
    write_csv(
        folder / own.NESTED_TRIALS,
        [
            {
                "graded_run": run,
                "configuration": point,
                "model": model,
                "onset": onset,
                "expected": expected,
                **{f"t{t:+g}": predicted for t in TIMES},
            }
            for run, point, model, onset, expected, predicted in rows
        ],
    )


def test_l1_must_equal_the_sweeps_nested_trials(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "own-fixed").mkdir()
    _nested_trials(
        tmp_path / "own-fixed",
        [(1, "aaa", "svm", 30.5, 0, 0), (2, "bbb", "lda", 40.25, 1, 1)],
    )
    monkeypatch.setattr(own, "SWEEP_RECORD", tmp_path)
    by_run = {
        1: SimpleNamespace(model="svm", id="aaa"),
        2: SimpleNamespace(model="lda", id="bbb"),
    }
    m = len(TIMES)

    def pooled(predicted: list[int], onsets: tuple[float, float] = (30.5, 40.25)) -> Pooled:
        return Pooled(
            SCHEMES_BY_NAME["L1"].classes,
            np.array([[p] * m for p in predicted], dtype=np.int64),
            np.array([0, 1]),
            np.array([1, 2]),
            np.array(onsets),
            ("still", "thumb"),
            ("", ""),
        )

    own.check_nested(pooled([0, 1]), by_run, "own-fixed")  # type: ignore[arg-type]
    for wrong in (pooled([0, 0]), pooled([0, 1], (30.5, 40.0)), pooled([NO_CLASS, 1])):
        with pytest.raises(RuntimeError, match="differ"):
            own.check_nested(wrong, by_run, "own-fixed")  # type: ignore[arg-type]
    other = {**by_run, 2: SimpleNamespace(model="xgboost", id="bbb")}
    with pytest.raises(RuntimeError, match="differ"):
        own.check_nested(pooled([0, 1]), other, "own-fixed")  # type: ignore[arg-type]


def test_a_nested_unit_must_be_the_designs_recording() -> None:
    own.check_nested_unit(Design("02", "bal", (1, 2, 3, 4, 5), 12), "own-balanced")
    own.check_nested_unit(Design("03", "fix", (1, 2, 3, 4), fixed_order=True), "own-fixed")
    for design, unit in (
        (Design("02", "bal", (1, 2, 3, 4, 5), 9), "own-balanced"),
        (Design("02", "bal", (1, 2, 3, 4), 12), "own-balanced"),
        (FIXED, "own-fixed"),  # runs 1-3, the unit 1-4
        (PREDICTABLE, "own-balanced"),
    ):
        with pytest.raises(ValueError, match="not this design"):
            own.check_nested_unit(design, unit)
    with pytest.raises(ValueError, match="no nested choice"):
        own.check_nested_unit(PREDICTABLE, "open-develop")


@pytest.mark.data
def test_the_open_access_choice_scores_every_run_and_scheme_of_sub_01() -> None:
    if not recording(1, subject="01").is_file():
        pytest.skip(f"needs {recording(1, subject='01')}")
    (row,) = [
        r for r in own.read_rows(own.OPEN_CHOICE) if r["scheme"] == "L1" and r["pool"] == OVERALL
    ]
    found, longest = own.configurations(PREDICTABLE)

    assert (row["model"], row["configuration"]) == ("logistic", "d3db289f1a")
    assert longest == 10.0
    assert list(found) == list(SCHEMES_BY_NAME)
    for scheme, by_run in found.items():
        assert list(by_run) == list(PREDICTABLE.runs)
        assert {(item.model, item.id) for item in by_run.values()} == {("logistic", "d3db289f1a")}
        assert all(item.scheme == scheme for item in by_run.values())
    # The grid's own estimator, already class-balanced: no conversion.
    assert found["L1"][1].factory.__name__.startswith("balanced_")


@pytest.mark.data
def test_each_run_of_sub_02_is_scored_by_its_nested_choice_on_every_scheme() -> None:
    if not recording(1, subject="02").is_file():
        pytest.skip(f"needs {recording(1, subject='02')}")
    design = Design("02", "bal", (1, 2, 3, 4, 5), 12)
    rows = own.read_rows(own.SWEEP_RECORD / "own-balanced" / own.NESTED_CHOICES)
    chosen = {
        int(r["graded_run"]): (r["model"], r["configuration"]) for r in rows if r["pool"] == OVERALL
    }

    found, longest = own.configurations(design, "own-balanced")

    assert longest == 10.0
    for scheme, by_run in found.items():
        assert {run: (item.model, item.id) for run, item in by_run.items()} == chosen
        assert all(item.setup.classes == design.schemes[0].classes for item in by_run.values()) == (
            scheme == "L1"
        )


def _run_with(names: list[str]) -> SimpleNamespace:
    markers = tuple(Marker(10.0 * i, name) for i, name in enumerate(names))
    return SimpleNamespace(translated_markers=markers, ref=SimpleNamespace(describe=lambda: "run"))


def test_the_count_check_needs_a_late_rest_per_still_and_18_taps() -> None:
    taps = ["thumb"] * 18
    good = _run_with(["still", "rest", "late rest"] * 2 + taps)
    two, three = Design("01", "pred", (1, 2), 2), Design("01", "pred", (1, 2), 3)

    assert check_trials(good, two) == {"rest": 4, "tapping": 18}  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="expected"):
        check_trials(good, three)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="expected"):
        check_trials(_run_with(["still", "rest", "late rest"] * 2 + taps[1:]), two)  # type: ignore[arg-type]
    # Four rests, but three stills and one late rest: not a late rest per still.
    with pytest.raises(ValueError, match="1 late rests"):
        check_trials(_run_with(["still"] * 3 + ["late rest"] + taps), two)  # type: ignore[arg-type]


@pytest.mark.data
@pytest.mark.parametrize("run", PREDICTABLE.runs)
def test_every_run_of_sub_01_has_9_stills_9_late_rests_and_18_taps(run: int) -> None:
    path = recording(run, subject="01")
    if not path.is_file():
        pytest.skip(f"needs {path}")
    setup = setup_for(SCHEMES_BY_NAME["L1"].classes)
    prepared = LateRestCache().prepared(path, setup)

    assert check_trials(prepared, PREDICTABLE) == {"rest": 18, "tapping": 18}
    names = [marker.value for marker in prepared.translated_markers]
    assert names.count("still") == 9
    assert names.count("late rest") == 9
    groups = trial_groups(prepared.translated_markers)
    stills = [groups[m.time] for m in prepared.translated_markers if m.value == "still"]
    # The predictable order: every still follows a tap, unless it is the run's first cued trial.
    assert stills.count(STILL_AFTER_TAP) >= 8
    assert set(stills) <= {STILL_AFTER_TAP, ""}


# --- The fixed order --------------------------------------------------------------------------


def _fixed_run() -> list[str]:
    """A fixed-order run's marker names: initial rest, a rest, then thumb to little three times,
    each followed by a rest, and the final rest."""
    fingers = ["thumb", "index", "middle", "ring", "little"] * 3
    return [
        "initial rest",
        "rest",
        *(n for finger in fingers for n in (finger, "rest")),
        "final rest",
    ]


def test_the_fixed_order_rest_is_marker_2_without_late_rests_or_stills() -> None:
    schemes = {scheme.name: scheme.classes for scheme in FIXED.schemes}

    assert FIXED.fixed_order and not FIXED.matched
    assert FIXED.rest_labels == ("rest",)
    assert list(schemes) == ["L1", "L2b", "L3b", "L3"]
    l1, l3 = schemes["L1"], schemes["L3"]
    assert l1.classes[l1.names.index("rest")][1] == ("rest",)
    assert l1.index_of("rest") == l1.names.index("rest")
    assert l3.index_of("rest") == 0
    for name in ("still", "late rest", "initial rest", "final rest"):
        assert l1.index_of(name) == NO_CLASS
    assert l1.index_of("thumb") == l1.names.index("tapping")
    assert "rest" not in schemes["L2b"].names
    assert schemes["L3b"].names == ("thumb", "index_middle", "ring_little")
    # The class names stay those of the other designs, so the macros and rows do too.
    assert {s.name: s.classes.names for s in FIXED.schemes} == {
        name: scheme.classes.names for name, scheme in SCHEMES_BY_NAME.items()
    }
    assert PREDICTABLE.schemes == own.SCHEMES
    assert type(FIXED.cache()) is own.SignalCache
    assert isinstance(PREDICTABLE.cache(), LateRestCache)


def test_the_fixed_order_check_needs_16_rests_and_15_taps() -> None:
    names = _fixed_run()
    assert names.count("rest") == 16

    assert check_trials(_run_with(names), FIXED) == {"rest": 16, "tapping": 15}  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="expected"):  # a rest missing, as in some open runs
        check_trials(_run_with(names[:-3] + names[-2:]), FIXED)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="expected"):  # a tap missing
        check_trials(_run_with([n for i, n in enumerate(names) if i != 2]), FIXED)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="1 late rests"):
        check_trials(_run_with([*names, "late rest"]), FIXED)  # type: ignore[arg-type]
    # The predictable design's check refuses a fixed-order run.
    with pytest.raises(ValueError, match="expected"):
        check_trials(_run_with(names), PREDICTABLE)  # type: ignore[arg-type]


def test_the_trial_rule_leaves_out_the_first_rest_of_a_fixed_order_run() -> None:
    times = [0.0, 20.0, *(30.0 + 10.0 * i for i in range(30)), 330.0]
    markers = tuple(Marker(t, n) for t, n in zip(times, _fixed_run(), strict=True))
    prepared = SimpleNamespace(translated_markers=markers, baseline=SimpleNamespace(end=20.0))

    kept = own.gradable(prepared, 10.0)  # type: ignore[arg-type]

    counts = class_trials(kept, FIXED.schemes[0].classes)
    assert counts == {"rest": 15, "tapping": 15}
    assert kept[0] == Marker(30.0, "thumb")


def test_the_fixed_order_has_no_matched_curves_or_macros() -> None:
    names = [number.name for number in numbers(FIXED)]

    assert FIXED.curves == ("L1", "L2b", "L3b", "L3")
    assert all(name.startswith("fix") for name in names)
    assert len(names) == len(set(names))
    assert not any("Matched" in name for name in names)
    for name in (
        "fixLOneBeforeOnsetMean",
        "fixLOneBeforeOnsetHolmP",
        "fixLOneObjectiveHolmP",
        "fixLOnePeakTime",
        "fixLTwoBDetectableAtFive",
        "fixLThreeRecallRestCiLow",
        "fixLThreeBConfusionThumbAsRingLittle",
        "fixBadPairsMin",
        "fixBadPairsMax",
    ):
        assert name in names
    # The same names as the predictable record's, less the matched ones.
    predictable = {n.name.removeprefix("pred") for n in numbers(PREDICTABLE)}
    assert {n.removeprefix("fix") for n in names} == {n for n in predictable if "Matched" not in n}


def test_fixed_order_trials_have_no_groups_and_the_report_no_matched_rows() -> None:
    fake = SimpleNamespace(
        configuration="chosen", pooled=_pooled([0, 1], [[0], [1]], [1, 2]), chance=0.5
    )
    rows = own.trial_rows({"L1": fake}, FIXED)  # type: ignore[dict-item]
    with_groups = own.trial_rows({"L1": fake}, PREDICTABLE)  # type: ignore[dict-item]

    assert "group" not in rows[0] and "matched" not in rows[0]
    assert {k: v for k, v in with_groups[0].items() if k not in ("group", "matched")} == rows[0]
    assert list(with_groups[0]) == [
        "configuration", "scheme", "run", "onset_seconds", "marker", "class", "group",
        "matched", "t_seconds", "predicted", "right",
    ]  # fmt: skip
    assert FIXED.rest_settings()["design"] == "fixed order"
    assert "stills_per_run" not in FIXED.rest_settings()
    assert "design" not in PREDICTABLE.rest_settings()


def test_fixed_order_scoring_gives_every_trial_an_empty_group(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Cache(_FakeCache):
        def prepared(self, path: Path, setup: object) -> SimpleNamespace:
            markers = (Marker(5.0, "rest"), Marker(10.0, "thumb"), Marker(20.0, "rest"))
            return SimpleNamespace(translated_markers=markers, baseline=SimpleNamespace(end=0.0))

    def fake_score(predictions, classes, markers, times, within_trial):
        onsets = np.array([marker.time for marker in markers])
        return SimpleNamespace(
            predicted=np.zeros((len(onsets), len(times)), dtype=np.int64),
            expected=np.array([classes.index_of(m.value) for m in markers]),
            onsets=onsets,
        )

    monkeypatch.setattr(own, "fit", lambda *args: None)
    monkeypatch.setattr(own, "windows_to_train_on", lambda configuration, windows, markers: windows)
    monkeypatch.setattr(
        own, "held_out_predictions", lambda model, test, every_window, batched: None
    )
    monkeypatch.setattr(own, "score_trials", fake_score)
    configuration = SimpleNamespace(
        setup=SimpleNamespace(classes=FIXED.schemes[0].classes), name="c", model="logistic"
    )

    by_run = dict.fromkeys(FIXED.runs, configuration)

    pooled = own.score_runs(Cache(), by_run, 4.0, FIXED)  # type: ignore[arg-type]

    assert pooled.groups == ("",) * 9
    assert pooled.expected.tolist() == [0, 1, 0] * 3


def test_stills_and_the_fixed_order_exclude_each_other_and_set_the_default_runs() -> None:
    base = ["--subject", "03", "--prefix", "fix", "--out", "x"]

    design, out, nested = own.parse_arguments([*base, "--fixed-order"])
    assert design == FIXED
    assert out == Path("x")
    assert nested is None
    assert own.parse_arguments([*base, "--fixed-order", "--nested", "own-fixed"])[2] == "own-fixed"
    with pytest.raises(SystemExit):
        own.parse_arguments([*base, "--nested", "open-develop"])
    assert own.parse_arguments([*base, "--fixed-order", "--runs", "1", "2"])[0].runs == (1, 2)
    assert own.parse_arguments(base)[0] == Design("03", "fix", (1, 2, 3, 4, 5))
    assert own.parse_arguments([*base, "--stills", "12"])[0].stills == 12
    with pytest.raises(SystemExit):
        own.parse_arguments([*base, "--fixed-order", "--stills", "9"])
