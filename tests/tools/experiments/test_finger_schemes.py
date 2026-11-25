"""The finger schemes: each is the RQ4 sweep's chosen point on its own classes with the sweep's
balanced estimator, L1 is the sweep's scoring, and the metrics, recall, confusion and tests are what
the record's plan says."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from fnirs_analyses.classify.model import NO_CLASS
from fnirs_analyses.classify.scoring import TRIAL_TIMES_SECONDS, TrialScores
from fnirs_analyses.processing.presets import SWEEP
from tests.fnirs_analyses.helpers import REPO_ROOT
from tests.tools.experiments import rounds
from tools.datasets.finger_tapping import L1, L2B, L3, L3B
from tools.experiments import finger_schemes, rq4_grid
from tools.experiments.finger_schemes import (
    ALL,
    BALANCED,
    GOOD,
    RUNS,
    SCHEMES,
    SWEEP_TEST,
    check_reproduces,
    comparison_rows,
    configurations_and_splits,
    confusion_over,
    metrics,
    recall_over,
    scheme_configuration,
    score_subject,
    sweep_curves,
)
from tools.experiments.grid import ON, PER_SECOND, RESOLUTION, Grid
from tools.experiments.rq4_sweep import TIMES, _open_job
from tools.experiments.splits import ALL_TRIALS
from tools.experiments.subject_statistics import holm, wilcoxon_test
from tools.experiments.subjects import subject_runs
from tools.experiments.sweep import Configuration
from tools.experiments.sweep_dataset import DATASETS, TEST, pair_count, stage_splits
from tools.training.training import (
    TrainingSetup,
    balanced_logistic_regression,
    logistic_regression,
)

FINGER_TAPPING = REPO_ROOT / "data" / "bids" / "finger-tapping-2025"


@pytest.fixture
def study(tmp_path: Path, rng: np.random.Generator):  # noqa: ANN201 - a SweepDataset
    """Return a synthetic dataset of two subjects with two runs, as finger-tapping-2025's entry
    reads it, without its guard."""
    folder = rounds.new_dataset(tmp_path / "data")
    for subject in ("01", "02"):
        for run in (1, 2):
            rounds.add_run(folder, subject, run, rounds.tap_recording(rng))
    return replace(DATASETS["finger-tapping-2025"], name="study", path=folder, included=None)


def chosen_on(study) -> tuple[Configuration, Grid]:  # noqa: ANN001
    """Return the sweep's logistic regression on the synthetic dataset at the chosen point's
    signal, window and features (``d3db289f1a``'s), and the L1 grid it comes from."""
    n_pairs = pair_count(next(iter(subject_runs(study.path).values()))[0])
    grid = rq4_grid.grid(
        L1.name, TrainingSetup.from_dataset(study.path, L1.classes), n_pairs, "rest"
    )
    model = next(item for item in grid.models if item.name == "logistic")
    point = grid.normalise(
        model,
        {
            **grid.base_of(model),
            "common_average": ON,
            "window_seconds": 6.0,
            RESOLUTION: PER_SECOND,
        },
    )
    configuration = grid.configuration(model, point)
    assert configuration.setup.preset.stages[: len(SWEEP.stages)] == SWEEP.stages
    return configuration, grid


def test_each_scheme_is_the_chosen_point_on_its_own_classes(study) -> None:  # noqa: ANN001
    chosen, grid = chosen_on(study)

    for scheme in (L1, L2B, L3B, L3):
        found = scheme_configuration(chosen, grid, scheme)
        assert found.id == chosen.id
        assert found.scheme == scheme.name
        assert found.setup.classes == scheme.classes
        assert replace(found.setup, classes=chosen.setup.classes) == chosen.setup
        assert found.parameters == chosen.parameters == {"logisticregression__C": 1.0}
        assert found.factory is balanced_logistic_regression
        estimator = found.factory(0)
        estimator.set_params(**found.parameters)
        assert estimator.steps[-1][1].class_weight == "balanced"
    assert scheme_configuration(chosen, grid, L1).identity == chosen.identity


def test_only_the_sweeps_balanced_logistic_regression_is_accepted(study) -> None:  # noqa: ANN001
    chosen, grid = chosen_on(study)
    model = next(item for item in grid.models if item.name == "lda")
    lda = grid.configuration(model, grid.normalise(model, grid.base_of(model)))

    with pytest.raises(ValueError, match="balanced logistic regression"):
        scheme_configuration(lda, grid, L2B)
    with pytest.raises(ValueError, match="estimator differs"):
        scheme_configuration(replace(chosen, factory=logistic_regression), grid, L2B)


def test_l1_is_the_sweeps_scoring_and_the_finger_schemes_score_taps_only(
    study,  # noqa: ANN001
) -> None:
    chosen, grid = chosen_on(study)
    configurations = {
        (scheme, weights): scheme_configuration(
            chosen, grid, finger_schemes.SCHEMES_BY_NAME[scheme]
        )
        for scheme, weights in RUNS
    }
    splits = stage_splits(study, TEST, 10.0)

    found = [score_subject(split, configurations) for split in splits]
    swept, _ = _open_job([chosen], splits, frozenset())  # as the RQ4 sweep scores a test split

    assert np.array_equal(TIMES, finger_schemes.CURVE_TIMES)
    wanted = {
        (split.subject, float(t)): float(value)
        for split, curves in zip(splits, swept["curves"], strict=True)
        for t, value in zip(TIMES, curves[0], strict=True)
    }
    assert check_reproduces(found, wanted) == len(wanted)
    wanted[next(iter(wanted))] += 1e-12
    with pytest.raises(ValueError, match="differ from the sweep's"):
        check_reproduces(found, wanted)
    markers = splits[0].test_trials[ALL_TRIALS]
    taps = [m for m in markers if L2B.classes.index_of(m.value) != NO_CLASS]
    every = [m for m in markers if L3.classes.index_of(m.value) != NO_CLASS]
    curves = found[0].curves
    assert len(curves[L2B.name, BALANCED].onsets) == len(taps)
    assert len(curves[L3B.name, BALANCED].onsets) == len(taps)
    assert len(curves[L3.name, BALANCED].onsets) == len(every) > len(taps)
    assert set(curves[L3B.name, BALANCED].expected) == {0, 1, 2}


def curve_of(
    balanced: np.ndarray,
    expected: np.ndarray | None = None,
    predicted: np.ndarray | None = None,
    times: np.ndarray = TRIAL_TIMES_SECONDS,
) -> TrialScores:
    """Return a curve with the given balanced accuracy, and the trials' classes and predictions
    when given (recall is then their per-class share right)."""
    n_classes = 3
    if expected is None:
        expected = np.zeros(1, dtype=np.int64)
        predicted = np.zeros((1, len(times)), dtype=np.int64)
    recall = np.full((len(times), n_classes), np.nan)
    for index in range(n_classes):
        of_class = predicted[expected == index]
        if len(of_class):
            recall[:, index] = np.mean(of_class == index, axis=0)
    return TrialScores(
        times,
        np.arange(len(expected), dtype=np.float64) * 20.0,
        expected,
        predicted,
        balanced,
        recall,
        np.full(len(times), len(expected)),
        1 / n_classes,
    )


def test_the_metrics_read_the_level_before_onset_and_the_rise_from_the_curve() -> None:
    times = TRIAL_TIMES_SECONDS
    balanced = np.where(times < 0, 0.4, 0.7)
    balanced[times == 3.0] = 0.9

    found = metrics(curve_of(balanced, times=times))

    assert found["before_onset"] == pytest.approx(0.4)  # −5 to −1 s, t = 0 not in it
    assert found["objective"] == pytest.approx((9 * 0.7 + 0.9) / 10)
    assert found["rise"] == pytest.approx(found["objective"] - 0.4)
    assert found["at_3s"] == pytest.approx(0.9)
    assert found["at_6s"] == pytest.approx(0.7)


def test_the_confusion_is_each_true_class_share_over_1_to_10_s_and_its_diagonal_the_recall() -> (
    None
):
    times = TRIAL_TIMES_SECONDS
    expected = np.array([0, 1, 1, 2])
    predicted = np.zeros((4, len(times)), dtype=np.int64)
    predicted[1] = 1  # an index–middle trial right throughout
    predicted[2] = 2  # the other one taken for ring–little
    predicted[3] = 2
    predicted[3, times == 10.0] = 1
    predicted[0, times < 1.0] = 2  # outside 1–10 s: not counted
    predicted[0, times == 5.0] = NO_CLASS  # not scored: not counted
    curve = curve_of(np.zeros(len(times)), expected, predicted, times)

    found = confusion_over(curve, (1.0, 10.0))

    assert np.allclose(found.sum(axis=1), 1.0)
    assert np.allclose(found[0], [1.0, 0.0, 0.0])
    assert np.allclose(found[1], [0.0, 0.5, 0.5])
    assert np.allclose(found[2], [0.0, 0.1, 0.9])
    # Every t has both classes' trials scored, so the diagonal is the recall averaged over t.
    assert np.allclose(np.diag(found)[1:], recall_over(curve, (1.0, 10.0))[1:])


def subject_rows_of(seed: int) -> list[dict[str, object]]:
    """Return subject rows of 8 subjects, the first 3 good, for every (scheme, weights)."""
    rng = np.random.default_rng(seed)
    rows = []
    for number in range(8):
        for scheme, weights in RUNS:
            chance = finger_schemes.SCHEMES_BY_NAME[scheme].chance
            before = chance + rng.normal(0.1, 0.05)
            objective = before + rng.normal(0.05, 0.05)
            rows.append(
                {
                    "subject": f"{number:02d}",
                    "included": "yes" if number < 3 else "no",
                    "scheme": scheme,
                    "weights": weights,
                    "objective": objective,
                    "before_onset": before,
                    "rise": objective - before,
                    "at_3s": objective,
                    "at_6s": objective,
                }
            )
    return rows


def curve_rows_of(subjects: list[dict[str, object]]) -> list[dict[str, object]]:
    """Return curve rows that peak at 4 s for every subject."""
    return [
        {
            **{key: row[key] for key in ("subject", "included", "scheme", "weights")},
            "t_seconds": float(t),
            "balanced_accuracy": 0.9 if t == 4.0 else 0.5,
        }
        for row in subjects
        for t in finger_schemes.CURVE_TIMES
    ]


def test_the_tests_are_holm_corrected_over_the_three_schemes_for_the_22_only() -> None:
    subjects = subject_rows_of(0)

    rows = comparison_rows(subjects, curve_rows_of(subjects))

    tested = [row for row in rows if row["test"] in ("a", "b", "c")]
    assert {(row["scheme"], row["test"]) for row in tested} == {
        (scheme.name, test) for scheme in SCHEMES for test in "abc"
    }
    assert all(row["group"] == ALL and row["weights"] == BALANCED for row in tested)
    for test, quantity, against in (
        ("a", "objective", "chance"),
        ("b", "before_onset", "chance"),
        ("c", "rise", 0.0),
    ):
        family = {}
        for scheme in SCHEMES:
            values = np.array(
                [
                    float(r[quantity])
                    for r in subjects
                    if r["scheme"] == scheme.name and r["weights"] == BALANCED
                ]
            )
            reference = scheme.chance if against == "chance" else against
            family[scheme.name] = wilcoxon_test(values - reference).p_value
        adjusted = holm(family)
        for row in tested:
            if row["test"] == test:
                assert row["p"] == family[row["scheme"]]
                assert row["p_holm"] == adjusted[row["scheme"]]
    peaks = [row for row in rows if row["quantity"] == "peak"]
    assert {row["t_seconds"] for row in peaks} == {4.0}
    assert {row["n"] for row in peaks if row["group"] == GOOD} == {3}
    assert {row["weights"] for row in rows} == {BALANCED}


def test_every_number_is_named_once() -> None:
    names = [number.name for number in finger_schemes.numbers()]

    assert len(names) == len(set(names))
    assert "fingersLTwoBAllBeforeOnsetHolmP" in names
    assert "fingersLThreeRecallRestAllMean" in names
    assert "fingersLThreeBConfusionIndexMiddleAsRingLittleAllMean" not in names
    assert "fingersLThreeBConfusionIndexMiddleAsRingLittleAll" in names
    assert "fingersLOneAllObjectiveMean" in names
    assert "fingersLOneGoodPeakTime" in names
    assert not [name for name in names if "Unweighted" in name or "WeightsGain" in name]


def test_the_sweeps_curve_is_read_from_its_wide_selected_csv(tmp_path: Path) -> None:
    path = tmp_path / "selected.csv"
    times = ",".join(f"t{t:+g}" for t in finger_schemes.CURVE_TIMES)
    values = ",".join(str(t / 100) for t in finger_schemes.CURVE_TIMES)
    path.write_text(
        f"pool,model,configuration,subject,objective_on_dev,objective,{times}\n"
        f"overall,logistic,abc,01,0.7,0.7,{values}\n"
        f"logistic,logistic,abc,02,0.7,0.7,{values}\n"
        f"overall,lda,abc,03,0.7,0.7,{values}\n",
        encoding="utf-8",
    )
    configuration = SimpleNamespace(model="logistic", id="abc")

    found = sweep_curves(path, configuration)

    assert found == {("01", float(t)): t / 100 for t in finger_schemes.CURVE_TIMES}


@pytest.mark.data
def test_on_finger_tapping_l1_reproduces_the_sweeps_selected_csv() -> None:
    if not FINGER_TAPPING.is_dir():
        pytest.skip(f"needs the dataset {FINGER_TAPPING}")
    configurations, splits, _ = configurations_and_splits()
    split = next(item for item in splits if item.subject == "01")

    result = score_subject(split, configurations)

    wanted = {
        key: value
        for key, value in sweep_curves(
            SWEEP_TEST / "selected.csv", configurations[L1.name, BALANCED]
        ).items()
        if key[0] == "01"
    }
    assert check_reproduces([result], wanted) == len(finger_schemes.CURVE_TIMES)
    trials = {key: len(curve.onsets) for key, curve in result.curves.items()}
    assert trials == {
        (L1.name, BALANCED): 30,
        (L2B.name, BALANCED): 15,
        (L3B.name, BALANCED): 15,
        (L3.name, BALANCED): 30,
    }
    l3b = result.curves[L3B.name, BALANCED]
    assert np.bincount(l3b.expected).tolist() == [3, 6, 6]
