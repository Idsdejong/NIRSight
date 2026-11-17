"""The sweep harness: its budget, cache, regimes, replays, parallel subjects and dry run."""

from __future__ import annotations

import warnings
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.classify.model import NO_CLASS
from fnirs_analyses.classify.predictions import Predictions
from fnirs_analyses.classify.scoring import score_trials, selection_objective
from fnirs_analyses.classify.windows import WindowSpec
from tests.fnirs_analyses import helpers
from tests.tools.experiments import rounds
from tools.datasets.finger_tapping import L1, L2
from tools.datasets.sport2 import CALIBRATION_ROUNDS, TAPS_PER_ROUND
from tools.experiments import signal_cache as signal_cache_module
from tools.experiments.batch_scoring import SessionMismatch
from tools.experiments.signal_cache import SignalCache
from tools.experiments.splits import ALL_TRIALS, Split, between_runs_split, within_run_split
from tools.experiments.sweep import (
    CAUSAL,
    Configuration,
    Regime,
    RegimeOutput,
    check_budget,
    check_calibration,
    check_window_grids,
    longest_window_seconds,
    predict_causal,
    quiet_constant_features,
    sweep,
)
from tools.experiments.sweep_estimate import dry_run
from tools.training.training import TrainingSetup, recording_windows, shrinkage_lda, svm

MEAN_SLOPE = TrainingSetup(L1.classes)
MEAN_ONLY = TrainingSetup(L1.classes, features=("mean",))
GRID = (
    Configuration("mean-slope", "L1", "lda", MEAN_SLOPE, shrinkage_lda),
    Configuration("mean", "L1", "lda", MEAN_ONLY, shrinkage_lda),
)
TWO_WINDOW_LENGTHS = (
    Configuration(
        "ten", "L1", "lda", TrainingSetup(L1.classes, window=WindowSpec(10, 1, 5)), shrinkage_lda
    ),
    Configuration(
        "six", "L1", "lda", TrainingSetup(L1.classes, window=WindowSpec(6, 1, 5)), shrinkage_lda
    ),
)
ONE_PAIR = 1
OBJECTIVE_TIMES = np.arange(1.0, 11.0)


def within_run_splits(
    root: Path, rng: np.random.Generator, grid: tuple[Configuration, ...]
) -> list[Split]:
    """Return three subjects' splits within one run, cut for ``grid``, in a new dataset."""
    folder = rounds.new_dataset(root)
    return [
        within_run_split(
            subject,
            rounds.add_run(folder, subject, 1, rounds.tap_recording(rng)),
            TAPS_PER_ROUND,
            CALIBRATION_ROUNDS,
            longest_window_seconds(grid),
        )
        for subject in ("01", "02", "03")
    ]


@pytest.fixture
def splits(tmp_path: Path, rng: np.random.Generator) -> list[Split]:
    """Return three subjects' splits for ``GRID``, whose windows are all 10 s."""
    return within_run_splits(tmp_path, rng, GRID)


@pytest.fixture
def two_window_splits(tmp_path: Path, rng: np.random.Generator) -> list[Split]:
    """Return three subjects' splits for ``TWO_WINDOW_LENGTHS``."""
    return within_run_splits(tmp_path, rng, TWO_WINDOW_LENGTHS)


def perturbed_regime(replayable: bool) -> Regime:
    """Return a regime that nudges one probability of the causal predictions by the least it can."""

    def predict(split, configuration, signals, seed):
        output = predict_causal(split, configuration, signals, seed)
        probabilities = output.predictions.probabilities.copy()
        probabilities[0, 0] = np.nextafter(probabilities[0, 0], 2.0)
        return RegimeOutput(replace(output.predictions, probabilities=probabilities), output.model)

    return Regime("perturbed", predict, replayable=replayable)


def test_every_subject_is_scored_under_every_configuration_at_every_time(
    splits: list[Split],
) -> None:
    found = sweep(splits, GRID, replays=ONE_PAIR)

    assert found.dataset == "study"
    assert found.regime == "causal"
    assert [(item.subject, item.configuration) for item in found.scores] == [
        (subject, configuration)
        for subject in ("01", "02", "03")
        for configuration in ("mean-slope", "mean")
    ]
    for score in found.scores:
        assert list(score.curves) == [ALL_TRIALS, "4", "5"]
        np.testing.assert_array_equal(score.curves["4"].times_seconds, np.arange(-5.0, 16.0))


def test_the_rounds_are_scored_apart_and_together(splits: list[Split]) -> None:
    score = sweep(splits, GRID, replays=ONE_PAIR).scores[0]
    t_ten = np.flatnonzero(score.curves[ALL_TRIALS].times_seconds == 10.0)[0]

    assert score.curves[ALL_TRIALS].n_trials[t_ten] == 20  # 5 taps and 5 rests per round
    assert score.curves["4"].n_trials[t_ten] == score.curves["5"].n_trials[t_ten] == 10


def test_the_grids_longest_window_comes_from_its_configurations() -> None:
    assert longest_window_seconds(TWO_WINDOW_LENGTHS) == 10.0
    with pytest.raises(ValueError, match="one or more configurations"):
        longest_window_seconds(())


def test_every_window_length_is_graded_on_the_same_trials_from_one_to_ten_seconds(
    two_window_splits: list[Split],
) -> None:
    found = sweep(two_window_splits, TWO_WINDOW_LENGTHS, replays=2)

    by_subject = {}
    for score in found.scores:
        by_subject.setdefault(score.subject, []).append(score)
    for ten, six in by_subject.values():
        assert (ten.configuration, six.configuration) == ("ten", "six")
        for group in (ALL_TRIALS, "4", "5"):
            times = ten.curves[group].times_seconds
            in_objective = np.isin(times, OBJECTIVE_TIMES)
            assert in_objective.sum() == 10
            np.testing.assert_array_equal(
                ten.curves[group].n_trials[in_objective],
                six.curves[group].n_trials[in_objective],
            )
            np.testing.assert_array_equal(
                ten.curves[group].predicted[:, in_objective] != NO_CLASS,
                six.curves[group].predicted[:, in_objective] != NO_CLASS,
            )


def test_round_4s_first_tap_is_scored_at_one_second_under_every_window_length(
    two_window_splits: list[Split],
) -> None:
    found = sweep(two_window_splits, TWO_WINDOW_LENGTHS, replays=ONE_PAIR)

    for score in found.scores:
        round_4 = score.curves["4"]
        assert round_4.onsets[0] == 330.0
        at_one = round_4.times_seconds == 1.0
        assert round_4.predicted[0, at_one] != NO_CLASS, score.configuration
        assert round_4.n_trials[at_one] == 10  # all of round 4's taps and rests
        assert score.curves["5"].n_trials[at_one] == 10
        assert score.curves[ALL_TRIALS].n_trials[at_one] == 20


def test_every_configuration_trains_up_to_one_calibration_end(
    two_window_splits: list[Split],
) -> None:
    split = two_window_splits[0]
    signals = SignalCache()

    spans = [
        predict_causal(split, item, signals, 0).model.info.training[0]
        for item in TWO_WINDOW_LENGTHS
    ]

    assert split.train.until_seconds == 320.0
    assert {span.until_seconds for span in spans} == {319.5}  # the last end of the shared grid


def test_the_margin_costs_the_rest_before_round_4_and_the_end_of_the_tap_before_it(
    splits: list[Split],
) -> None:
    setup = TrainingSetup(L1.classes, window=WindowSpec(10, 1, 5))
    windows = SignalCache().windows(splits[0].test, setup)

    without_margin = windows.used(330.0)
    with_margin = windows.used(splits[0].train.until_seconds)

    # W = 10 s, D = 5 s: ends 320.5–329.5 read their labels at 315.5–324.5.
    dropped = without_margin.classes[len(with_margin.classes) :]
    rest, tapping = L1.classes.index_of("rest"), L1.classes.index_of("index")
    np.testing.assert_array_equal(dropped, [tapping] * 5 + [rest] * 5)
    np.testing.assert_array_equal(
        with_margin.classes, without_margin.classes[: len(with_margin.classes)]
    )


def test_no_test_window_overlaps_what_the_model_trained_on(
    two_window_splits: list[Split],
) -> None:
    signals = SignalCache()

    for configuration in TWO_WINDOW_LENGTHS:
        output = predict_causal(two_window_splits[0], configuration, signals, 0)
        trained = output.model.info.training[0]
        first_window_start = output.predictions.ends[0] - configuration.setup.window.window_seconds
        assert first_window_start >= trained.until_seconds, configuration.name


def test_a_split_cut_for_another_grid_is_refused(two_window_splits: list[Split]) -> None:
    longer = Configuration(
        "twenty", "L1", "lda", TrainingSetup(L1.classes, window=WindowSpec(20, 1, 5)), shrinkage_lda
    )

    with pytest.raises(ValueError, match="01: calibration ends at 320 s, but this grid's longest"):
        sweep(two_window_splits, (*TWO_WINDOW_LENGTHS, longer))
    with pytest.raises(ValueError, match="grid's longest window of 20 s needs 310 s"):
        dry_run(two_window_splits, (*TWO_WINDOW_LENGTHS, longer))


def test_a_split_between_runs_doesnt_depend_on_the_grid(
    tmp_path: Path, rng: np.random.Generator
) -> None:
    folder = rounds.new_dataset(tmp_path)
    first = rounds.add_run(folder, "01", 1, rounds.tap_recording(rng))
    second = rounds.add_run(folder, "01", 2, rounds.tap_recording(rng))
    split = between_runs_split("01", first, second, TAPS_PER_ROUND)

    check_calibration([split], TWO_WINDOW_LENGTHS)

    assert split.train.until_seconds is None


def test_splits_of_different_kinds_arent_mixed(tmp_path: Path, rng: np.random.Generator) -> None:
    folder = rounds.new_dataset(tmp_path)
    first = rounds.add_run(folder, "01", 1, rounds.tap_recording(rng))
    second = rounds.add_run(folder, "01", 2, rounds.tap_recording(rng))
    between = between_runs_split("01", first, second, TAPS_PER_ROUND)
    within = within_run_split("02", first, TAPS_PER_ROUND, CALIBRATION_ROUNDS, 10.0)

    with pytest.raises(ValueError, match="one calibration end rule"):
        check_calibration([between, within], GRID)


@pytest.fixture
def two_way_splits(tmp_path: Path, rng: np.random.Generator) -> list[Split]:
    """Return run 1 → 2 and run 2 → 1 for two subjects, in a new dataset."""
    folder = rounds.new_dataset(tmp_path)
    found = []
    for subject in ("01", "02"):
        first = rounds.add_run(folder, subject, 1, rounds.tap_recording(rng))
        second = rounds.add_run(folder, subject, 2, rounds.tap_recording(rng))
        found += [
            between_runs_split(subject, first, second, TAPS_PER_ROUND),
            between_runs_split(subject, second, first, TAPS_PER_ROUND),
        ]
    return found


def test_a_subject_has_several_splits_and_one_job_processes_its_runs_once(
    two_way_splits: list[Split], monkeypatch: pytest.MonkeyPatch
) -> None:
    processed = []
    real_process = signal_cache_module.process_run

    def counting_process(*args, **kwargs):
        processed.append(args[0].ref.describe())
        return real_process(*args, **kwargs)

    monkeypatch.setattr(signal_cache_module, "process_run", counting_process)

    found = sweep(two_way_splits, GRID, replays=100)  # every split × configuration replayed

    assert [split.name for split in two_way_splits] == ["run-1-to-2", "run-2-to-1"] * 2
    assert [(item.subject, item.split, item.configuration) for item in found.scores] == [
        (subject, split, configuration)
        for subject in ("01", "02")
        for split in ("run-1-to-2", "run-2-to-1")
        for configuration in ("mean-slope", "mean")
    ]
    assert len(processed) == 4  # each subject's two runs once, for both of its splits
    assert len(found.replayed) == 8
    assert found.replayed[0] == ("01", "run-1-to-2", "L1-lda-mean-slope")
    assert [split.name for split in found.splits] == [split.name for split in two_way_splits]


def test_a_subjects_splits_are_kept_together_whatever_their_order(
    two_way_splits: list[Split],
) -> None:
    shuffled = [two_way_splits[index] for index in (0, 2, 1, 3)]

    found = sweep(shuffled, GRID, replays=ONE_PAIR)

    assert [(split.subject, split.name) for split in found.splits] == [
        ("01", "run-1-to-2"),
        ("01", "run-2-to-1"),
        ("02", "run-1-to-2"),
        ("02", "run-2-to-1"),
    ]
    assert [item.subject for item in found.scores] == ["01"] * 4 + ["02"] * 4


def test_a_split_named_twice_for_a_subject_is_refused(two_way_splits: list[Split]) -> None:
    with pytest.raises(ValueError, match=r"Splits \[\('01', 'run-1-to-2'\)\] are given twice"):
        sweep([two_way_splits[0], two_way_splits[0]], GRID)


def test_fits_are_configurations_times_subjects(splits: list[Split]) -> None:
    calls = []

    def counting(seed: int):
        calls.append(seed)
        return shrinkage_lda(seed)

    grid = tuple(replace(item, factory=counting) for item in GRID)

    sweep(splits, grid, seed=7, replays=ONE_PAIR)

    assert calls == [7] * (len(splits) * len(GRID))


def test_a_subjects_signal_is_processed_once_per_preset_and_cut_once_per_feature_set(
    splits: list[Split], monkeypatch: pytest.MonkeyPatch
) -> None:
    processed, cut = [], []
    real_process = signal_cache_module.process_run
    real_cut = signal_cache_module.cut_windows

    def counting_process(*args, **kwargs):
        processed.append(args[1].name)
        return real_process(*args, **kwargs)

    def counting_cut(*args, **kwargs):
        cut.append(args[2].features)
        return real_cut(*args, **kwargs)

    monkeypatch.setattr(signal_cache_module, "process_run", counting_process)
    monkeypatch.setattr(signal_cache_module, "cut_windows", counting_cut)
    grid = (
        *GRID,
        Configuration("again", "L1", "svm", MEAN_SLOPE, svm),
        Configuration("again-mean", "L1", "svm", MEAN_ONLY, svm),
        Configuration("L2", "L2", "lda", replace(MEAN_SLOPE, classes=L2.classes), shrinkage_lda),
        Configuration("L2-mean", "L2", "svm", replace(MEAN_ONLY, classes=L2.classes), svm),
    )

    sweep(splits[:2], grid, replays=ONE_PAIR)

    assert len(processed) == 2  # one signal per subject, whatever the features, model or scheme
    assert len(cut) == 4  # two feature sets per subject


def test_the_cache_gives_what_a_recording_cut_alone_gives(splits: list[Split]) -> None:
    path = splits[0].test

    found = SignalCache().windows(path, MEAN_ONLY)

    whole = recording_windows(path, MEAN_ONLY)
    np.testing.assert_array_equal(found.ends, whole.ends)
    np.testing.assert_array_equal(found.features, whole.features)
    np.testing.assert_array_equal(found.classes, whole.classes)


def with_delay(delay_seconds: float, window_seconds: float = 10.0) -> Configuration:
    """Return a configuration that differs from the others only in its label delay."""
    window = WindowSpec(window_seconds, 1, delay_seconds)
    return Configuration(
        f"delay-{delay_seconds:g}",
        "L1",
        "lda",
        TrainingSetup(L1.classes, window=window),
        shrinkage_lda,
    )


def test_the_label_delay_changes_the_training_labels_of_the_same_windows(
    splits: list[Split],
) -> None:
    signals = SignalCache()
    path = splits[0].test

    early = signals.windows(path, with_delay(2.0).setup)
    late = signals.windows(path, with_delay(5.0).setup)

    np.testing.assert_array_equal(early.ends, late.ends)
    np.testing.assert_array_equal(early.features, late.features)
    assert not np.array_equal(early.classes, late.classes)


def test_the_label_delay_doesnt_change_what_is_graded(splits: list[Split]) -> None:
    grid = (with_delay(2.0), with_delay(5.0))

    found = sweep(splits, grid, replays=2)

    by_subject = {}
    for score in found.scores:
        by_subject.setdefault(score.subject, []).append(score)
    for early, late in by_subject.values():
        for group in (ALL_TRIALS, "4", "5"):
            first, second = early.curves[group], late.curves[group]
            np.testing.assert_array_equal(first.times_seconds, second.times_seconds)
            np.testing.assert_array_equal(first.onsets, second.onsets)
            np.testing.assert_array_equal(first.expected, second.expected)
            at_objective = np.isin(first.times_seconds, OBJECTIVE_TIMES)
            np.testing.assert_array_equal(
                first.predicted[:, at_objective] != NO_CLASS,
                second.predicted[:, at_objective] != NO_CLASS,
            )
            np.testing.assert_array_equal(
                first.n_trials[at_objective], second.n_trials[at_objective]
            )


def test_the_objective_is_the_trial_locked_score_whatever_the_delay(splits: list[Split]) -> None:
    split = splits[0]
    signals = SignalCache()

    for delay in (0.0, 2.0, 5.0):
        configuration = with_delay(delay)
        output = predict_causal(split, configuration, signals, 0)
        # The sweep scores as its record was committed: from −5 s, on every window.
        direct = score_trials(
            output.predictions,
            configuration.setup.classes,
            split.test_trials[ALL_TRIALS],
            within_trial=False,
        )
        score = sweep(splits[:2], (configuration,), replays=1).scores[0]

        np.testing.assert_array_equal(
            score.curves[ALL_TRIALS].balanced_accuracy, direct.balanced_accuracy
        )
        at_objective = np.isin(direct.times_seconds, OBJECTIVE_TIMES)
        assert selection_objective(score.curves[ALL_TRIALS]) == pytest.approx(
            direct.balanced_accuracy[at_objective].mean()
        )


def test_the_label_delay_is_part_of_a_configurations_identity() -> None:
    first, second = with_delay(2.0), with_delay(5.0)

    assert first.identity != second.identity
    assert replace(first, id="other").identity == first.identity
    check_budget((first, second))


def test_one_configuration_under_two_ids_is_refused() -> None:
    first = with_delay(2.0)

    with pytest.raises(ValueError, match="L1-lda-delay-2 and L1-lda-other are the same"):
        check_budget((first, replace(first, id="other")))


def test_delays_a_whole_number_of_steps_apart_share_one_grid_of_windows() -> None:
    check_window_grids((with_delay(0.0), with_delay(2.0), with_delay(5.0, 6.0)))


def test_a_delay_that_would_move_the_windows_is_refused(splits: list[Split]) -> None:
    grid = (with_delay(5.0), with_delay(2.5))

    with pytest.raises(ValueError, match="different grids; give label delays a whole number"):
        check_window_grids(grid)
    with pytest.raises(ValueError, match="different grids"):
        sweep(splits, grid)
    with pytest.raises(ValueError, match="different grids"):
        dry_run(splits, grid)


def test_another_step_has_a_grid_of_its_own() -> None:
    half_step = Configuration(
        "half-step",
        "L1",
        "lda",
        TrainingSetup(L1.classes, window=WindowSpec(10, 0.5, 5)),
        shrinkage_lda,
    )

    check_window_grids((with_delay(5.0), half_step))


def test_label_delays_on_one_grid_share_one_cut(
    splits: list[Split], monkeypatch: pytest.MonkeyPatch
) -> None:
    cut = []
    real_cut = signal_cache_module.cut_windows

    def counting_cut(*args, **kwargs):
        cut.append(args[2].window)
        return real_cut(*args, **kwargs)

    monkeypatch.setattr(signal_cache_module, "cut_windows", counting_cut)
    signals = SignalCache()

    for delay in (0.0, 2.0, 5.0):
        signals.windows(splits[0].test, with_delay(delay).setup)

    assert len(cut) == 1


def test_a_grid_with_unequal_budgets_is_refused() -> None:
    grid = (*GRID, Configuration("only", "L1", "svm", MEAN_SLOPE, svm))

    with pytest.raises(ValueError, match="L1: models have different search budgets"):
        check_budget(grid)


def test_each_scheme_has_its_own_budget() -> None:
    grid = (*GRID, Configuration("only", "L2", "svm", MEAN_SLOPE, svm))

    check_budget(grid)


def test_a_name_used_twice_and_an_empty_grid_are_refused() -> None:
    with pytest.raises(ValueError, match="named twice"):
        check_budget((GRID[0], GRID[0]))
    with pytest.raises(ValueError, match="one or more configurations"):
        check_budget(())


def test_a_configuration_id_must_suit_a_file_name() -> None:
    with pytest.raises(ValueError, match="id 'a/b' needs letters"):
        Configuration("a/b", "L1", "lda", MEAN_SLOPE, shrinkage_lda)


def test_a_sweep_runs_on_one_dataset(tmp_path: Path, rng: np.random.Generator) -> None:
    folders = [rounds.new_dataset(tmp_path, name) for name in ("one", "two")]
    splits = [
        within_run_split(
            f"0{index}",
            rounds.add_run(folder, f"0{index}", 1, rounds.tap_recording(rng)),
            TAPS_PER_ROUND,
            CALIBRATION_ROUNDS,
            longest_window_seconds(GRID),
        )
        for index, folder in enumerate(folders)
    ]

    with pytest.raises(ValueError, match=r"one dataset; got \['one', 'two'\]"):
        sweep(splits, GRID)


def test_every_run_replays_a_seeded_sample_and_it_passes(splits: list[Split]) -> None:
    first = sweep(splits, GRID, seed=3, replays=2)
    again = sweep(splits, GRID, seed=3, replays=2)
    all_of_them = sweep(splits, GRID, seed=3, replays=100)

    assert len(first.replayed) == 2
    assert first.replayed == again.replayed
    assert len(all_of_them.replayed) == len(splits) * len(GRID)
    assert set(first.replayed) <= set(all_of_them.replayed)


def test_a_run_without_a_replay_is_refused(splits: list[Split]) -> None:
    with pytest.raises(ValueError, match="at least one pair"):
        sweep(splits, GRID, replays=0)


def test_any_prediction_that_differs_from_the_session_fails_the_run(splits: list[Split]) -> None:
    with pytest.raises(SessionMismatch, match="predictions differ from the session's"):
        sweep(splits, GRID, replays=100, regime=perturbed_regime(replayable=True))


def test_a_regime_is_one_more_way_to_produce_the_test_predictions(splits: list[Split]) -> None:
    def always_first_class(split, configuration, signals, seed):
        ends = np.arange(30.0, 500.0)
        probabilities = np.tile([1.0, 0.0], (len(ends), 1))
        unknown = np.full(len(ends), np.nan)
        return RegimeOutput(Predictions(ends, probabilities, unknown, unknown))

    regime = Regime("first-class", always_first_class)

    found = sweep(splits, GRID, replays=0, regime=regime)

    assert found.regime == "first-class"
    assert found.replayed == ()
    curve = found.scores[0].curves[ALL_TRIALS]
    at_ten = curve.times_seconds == 10.0
    np.testing.assert_allclose(curve.balanced_accuracy[at_ten], 0.5)  # all rest: chance
    np.testing.assert_array_equal(curve.recall[at_ten], [[1.0, 0.0]])


def test_a_regime_with_no_session_isnt_replayed(splits: list[Split]) -> None:
    found = sweep(splits, GRID, regime=perturbed_regime(replayable=False))

    assert found.replayed == ()


def test_subjects_in_parallel_give_what_they_give_one_at_a_time(splits: list[Split]) -> None:
    one = sweep(splits, GRID, replays=ONE_PAIR, n_jobs=1)
    two = sweep(splits, GRID, replays=ONE_PAIR, n_jobs=2)

    assert [score.subject for score in two.scores] == [score.subject for score in one.scores]
    for first, second in zip(one.scores, two.scores, strict=True):
        for name in first.curves:
            np.testing.assert_array_equal(
                first.curves[name].predicted, second.curves[name].predicted
            )


def test_a_failure_names_the_subject_and_the_configuration(splits: list[Split]) -> None:
    tapping_only = Configuration(
        "bad",
        "L1",
        "lda",
        replace(MEAN_SLOPE, classes=helpers.REST_VS_TASK),
        shrinkage_lda,
    )

    with pytest.raises(
        ValueError, match="01 run-1-from-group-4 L1-lda-bad: Classes task have no training windows"
    ):
        sweep(splits, (tapping_only,))


def test_hyperparameters_are_tuned_inside_the_calibration_data_and_survive_a_session(
    splits: list[Split], tmp_path: Path
) -> None:
    tuned = Configuration(
        "tuned",
        "L1",
        "svm",
        MEAN_ONLY,
        svm,
        parameters={"calibratedclassifiercv__method": "sigmoid"},
        inner_grid={"calibratedclassifiercv__estimator__C": (0.01, 1.0)},
    )

    output = predict_causal(splits[0], tuned, SignalCache(), 0)
    found = sweep(splits[:2], (tuned,), replays=100)

    search = output.model.estimator
    # Rounds 1–3 are left out in turn; each is one fold, and the trained span ends before round 4.
    assert search.n_splits_ == 3
    assert search.best_params_["calibratedclassifiercv__estimator__C"] in (0.01, 1.0)
    assert output.model.info.training[0].until_seconds <= 320.0
    assert search.best_estimator_.get_params()["calibratedclassifiercv__method"] == "sigmoid"
    assert len(found.replayed) == 2  # the saved search loads and predicts as the batch did


def test_the_inner_folds_of_a_split_between_runs_are_its_groups(
    tmp_path: Path, rng: np.random.Generator
) -> None:
    folder = rounds.new_dataset(tmp_path)
    first = rounds.add_run(folder, "01", 1, rounds.tap_recording(rng))
    second = rounds.add_run(folder, "01", 2, rounds.tap_recording(rng))
    split = between_runs_split("01", first, second, TAPS_PER_ROUND)
    tuned = Configuration(
        "tuned",
        "L1",
        "svm",
        MEAN_ONLY,
        svm,
        inner_grid={"calibratedclassifiercv__estimator__C": (0.01, 1.0)},
    )

    output = predict_causal(split, tuned, SignalCache(), 0)

    assert output.model.estimator.n_splits_ == 5


def test_the_dry_run_times_one_pair_and_estimates_the_total(splits: list[Split]) -> None:
    ticks = iter(range(1000))
    found = dry_run(
        splits,
        (
            *GRID,
            Configuration("svm", "L1", "svm", MEAN_SLOPE, svm),
            Configuration("svm-mean", "L1", "svm", MEAN_ONLY, svm),
        ),
        replays=5,
        n_jobs=2,
        clock=lambda: float(next(ticks)),
    )

    assert (found.subject, found.configuration) == ("01", "L1-lda-mean-slope")
    assert (found.n_subjects, found.n_splits, found.n_configurations) == (3, 3, 4)
    assert (found.n_prepared, found.n_signals, found.n_cuts, found.n_replays) == (1, 1, 2, 5)
    per_subject = (
        found.prepare_seconds
        + found.process_seconds
        + 2 * found.cut_seconds
        + 4 * found.predict_seconds
    )
    assert found.total_seconds == pytest.approx((3 * per_subject + 5 * found.replay_seconds) / 2)
    assert found.total_seconds > 0
    lines = found.text().splitlines()
    assert lines[0].startswith("Timed sub-01 × L1-lda-mean-slope: prepare ")
    assert lines[1].startswith(
        "3 subjects, 3 splits × 4 configurations (1 signals, 2 cuts per subject), 5 "
    )
    assert lines[1].endswith(" min")


def test_the_dry_run_keeps_to_the_budget_rule() -> None:
    with pytest.raises(ValueError, match="different search budgets"):
        dry_run(
            [],
            (*GRID, Configuration("only", "L1", "svm", MEAN_SLOPE, svm)),
        )
    with pytest.raises(ValueError, match="one or more subjects"):
        dry_run([], GRID)


def test_the_causal_regime_is_replayable() -> None:
    assert CAUSAL.replayable and CAUSAL.name == "causal"


def test_progress_silences_constant_features_even_when_their_list_wraps() -> None:
    from sklearn.feature_selection import SelectKBest, f_classif

    features = np.random.default_rng(0).normal(size=(40, 200))
    features[:, ::2] = 1.0  # 100 constant features: numpy wraps their list onto several lines
    classes = np.repeat([0, 1], 20)

    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        quiet_constant_features()
        SelectKBest(f_classif, k=10).fit(features, classes)
    with warnings.catch_warnings(record=True) as unfiltered:
        warnings.simplefilter("always")
        SelectKBest(f_classif, k=10).fit(features, classes)

    assert any("\n" in str(item.message) for item in unfiltered)  # the case that leaked
    assert seen == []
