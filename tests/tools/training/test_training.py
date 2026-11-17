"""Training on dataset recordings, and evaluating the model through a headless session."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.classify.checks import Check, CheckLevel
from fnirs_analyses.classify.features import segment_names
from fnirs_analyses.classify.model import NO_CLASS, Classes, RecordingRef, load_model
from fnirs_analyses.classify.windows import WindowSpec
from fnirs_analyses.core.baseline import FirstSeconds
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.formats.bids.paths import recording_path
from fnirs_analyses.formats.bids.write import create_dataset, import_recording
from fnirs_analyses.processing.presets import Preset, StageSettings
from fnirs_analyses.session.dataset import (
    DatasetConfig,
    load_config,
    model_path,
    prepare_recording,
    save_config,
)
from fnirs_analyses.session.preparation import process_run
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import ModelState, ModelStatus
from tests.fnirs_analyses import helpers
from tools.training.evaluation import evaluate, report
from tools.training.training import (
    EstimatorFactory,
    TrainingItem,
    TrainingSetup,
    class_counts,
    cut_windows,
    fit,
    knn,
    label_windows,
    minirocket,
    rbf_svm,
    recording_windows,
    riemann_lr,
    save_in_datasets,
    select_best,
    shrinkage_lda,
    spatial_pca,
    summary,
    svm,
    train,
    training_windows,
    xgboost,
)

RULE = FirstSeconds(20.0)
SETUP = TrainingSetup(helpers.REST_VS_TASK, baseline_rule=RULE)


def test_by_default_a_window_is_labelled_by_the_class_at_its_end() -> None:
    assert SETUP.window.delay_seconds == 0.0


def dataset(root: Path, name: str) -> Path:
    """Return a new dataset whose config maps the synthetic markers, with a 20 s baseline."""
    folder = create_dataset(root / name, name)
    settings = SessionSettings(helpers.SYNTHETIC_MARKERS, RULE)
    save_config(folder, DatasetConfig("motor", settings))
    return folder


def add_run(folder: Path, recording: Recording, run: int) -> Path:
    """Import ``recording`` as run ``run`` of subject 01 and return its file."""
    source = helpers.write_snirf(recording, folder.parent / f"{folder.name}-{run}.snirf")
    target = recording_path(folder, "01", "motor", run)
    import_recording(source, target)
    return target


def ref(name: str, run: int) -> RecordingRef:
    return RecordingRef(name, (("sub", "01"), ("task", "motor"), ("run", f"{run:02d}")))


def check(status: ModelStatus, name: str) -> Check:
    return next(check for check in status.checks if check.name == name)


@pytest.fixture
def study(tmp_path: Path, rng: np.random.Generator) -> tuple[Path, Path, Path]:
    """Return a dataset with two runs of the synthetic blocks, and the runs' files."""
    folder = dataset(tmp_path, "study")
    first = add_run(folder, helpers.classify_recording(rng), 1)
    second = add_run(folder, helpers.classify_recording(rng), 2)
    return folder, first, second


def test_the_windows_stop_at_until_and_record_the_exact_span(
    study: tuple[Path, Path, Path],
) -> None:
    _, first, _ = study

    every = recording_windows(first, SETUP)
    used = training_windows(first, SETUP, 60.0)
    trained = used.trained(SETUP.window.window_seconds)

    labelled = every.ends[every.classes != NO_CLASS]
    np.testing.assert_array_equal(used.ends, labelled[labelled <= 60.0])
    assert used.recording == ref("study", 1)
    assert trained.from_seconds == used.ends[0] - 10.0
    assert trained.until_seconds == used.ends[-1] <= 60.0
    assert not np.any(used.classes == NO_CLASS)


def test_the_windows_are_the_whole_run_without_until(study: tuple[Path, Path, Path]) -> None:
    _, first, _ = study

    every = recording_windows(first, SETUP)
    used = training_windows(first, SETUP)

    np.testing.assert_array_equal(used.ends, every.ends[every.classes != NO_CLASS])
    assert every.ends[0] == SETUP.window.first_end(20.0)


def test_pairs_flagged_bad_are_nan(tmp_path: Path, rng: np.random.Generator) -> None:
    folder = dataset(tmp_path, "study")
    path = add_run(folder, helpers.classify_recording(rng, uncoupled_pairs=(2,)), 1)

    windows = training_windows(path, SETUP)

    assert windows.imputed == ("S2_D2",)
    mask = windows.feature_input.pair_mask(("S2_D2",))
    assert np.all(np.isnan(windows.features[:, mask]))
    assert not np.any(np.isnan(windows.features[:, ~mask]))


def test_one_processed_signal_gives_every_feature_set_and_labelling(
    study: tuple[Path, Path, Path],
) -> None:
    _, first, _ = study
    prepared = prepare_recording(first, RULE)
    signal = process_run(prepared, SETUP.preset, SETUP.processing_sample_rate_hz)
    other_classes = Classes((("task", ("task",)), ("rest", ("rest",))))
    setups = (
        SETUP,
        replace(SETUP, measures=("hbo",), features=("mean", "mean_last_third")),
        replace(SETUP, window=WindowSpec(8, 1, 4)),
        replace(SETUP, classes=other_classes),
    )

    for setup in setups:
        cut = cut_windows(prepared, signal, setup)
        found = label_windows(prepared, cut, setup.classes, setup.window.delay_seconds)

        whole = recording_windows(first, setup)
        np.testing.assert_array_equal(found.ends, whole.ends)
        np.testing.assert_array_equal(found.features, whole.features)
        np.testing.assert_array_equal(found.classes, whole.classes)
        assert found.recording == whole.recording
        assert found.feature_input == whole.feature_input
        assert (found.sfreq, found.wavelengths_nm) == (whole.sfreq, whole.wavelengths_nm)


def test_a_recording_in_no_dataset_is_refused(tmp_path: Path, rng: np.random.Generator) -> None:
    path = helpers.write_snirf(helpers.classify_recording(rng), tmp_path / "run.snirf")

    with pytest.raises(ValueError, match="not a BIDS recording in a dataset"):
        recording_windows(path, SETUP)


def test_the_setup_takes_the_signal_settings_from_the_dataset(
    study: tuple[Path, Path, Path],
) -> None:
    folder, _, _ = study

    setup = TrainingSetup.from_dataset(folder, helpers.REST_VS_TASK, window=WindowSpec(8, 1, 4))

    assert setup.baseline_rule == RULE
    assert setup.preset.name == "Reference"
    assert setup.processing_sample_rate_hz is None
    assert setup.window == WindowSpec(8, 1, 4)
    assert setup.thresholds == load_config(folder).settings.thresholds


def test_two_datasets_train_one_model_saved_in_both(
    tmp_path: Path, rng: np.random.Generator
) -> None:
    study = dataset(tmp_path, "study")
    other = dataset(tmp_path, "other")
    items = [
        TrainingItem(add_run(study, helpers.classify_recording(rng), 1), 80.0),
        TrainingItem(add_run(other, helpers.classify_recording(rng), 1)),
    ]
    setup = TrainingSetup(helpers.REST_VS_TASK, baseline_rule=RULE, window=WindowSpec(8, 1, 4))

    model = train(items, setup, "both", "svm", svm)
    paths = save_in_datasets(model, items)

    info = model.info
    assert [trained.recording for trained in info.training] == [ref("study", 1), ref("other", 1)]
    assert info.training[0].until_seconds <= 80.0
    assert info.window == WindowSpec(8, 1, 4)
    assert info.baseline_rule == RULE
    assert info.preset == setup.preset
    assert info.algorithm == "svm"
    assert paths == [model_path(study, "both"), model_path(other, "both")]
    for path in paths:
        assert load_model(path).info == info


def test_a_taken_name_in_any_dataset_writes_nothing(
    tmp_path: Path, rng: np.random.Generator
) -> None:
    study = dataset(tmp_path, "study")
    other = dataset(tmp_path, "other")
    items = [
        TrainingItem(add_run(study, helpers.classify_recording(rng), 1)),
        TrainingItem(add_run(other, helpers.classify_recording(rng), 1)),
    ]
    model = train(items, SETUP, "taken", "svm", svm)
    model_path(other, "taken").with_suffix(".joblib").parent.mkdir(parents=True)
    model_path(other, "taken").with_suffix(".joblib").write_bytes(b"")

    with pytest.raises(FileExistsError, match="taken.joblib exists"):
        save_in_datasets(model, items)

    assert not model_path(study, "taken").exists()


def test_a_class_without_windows_is_refused(study: tuple[Path, Path, Path]) -> None:
    _, first, _ = study
    windows = [training_windows(first, SETUP, 33.0)]  # rest windows only

    with pytest.raises(ValueError, match="task have no training windows"):
        fit(windows, SETUP, "short", "svm", svm)


def test_the_session_predicts_what_the_training_features_give(
    study: tuple[Path, Path, Path],
) -> None:
    folder, first, second = study
    model = train([TrainingItem(first)], SETUP, "first", "svm", svm)
    save_in_datasets(model, [TrainingItem(first)])

    status = evaluate(second, model_path(folder, "first"))

    windows = recording_windows(second, SETUP)
    predictions = status.predictions
    assert status.checks[-1].text == "not trained on this recording"
    np.testing.assert_array_equal(predictions.ends, windows.ends)
    np.testing.assert_array_equal(predictions.probabilities, model.predict_proba(windows.features))


@pytest.mark.parametrize(
    "factory", [shrinkage_lda, select_best(shrinkage_lda, 4)], ids=["shrinkage-lda", "best-4"]
)
def test_the_session_predicts_what_a_chosen_input_and_estimator_give(
    study: tuple[Path, Path, Path], factory: EstimatorFactory
) -> None:
    _, first, second = study
    setup = TrainingSetup(
        helpers.REST_VS_TASK,
        baseline_rule=RULE,
        measures=("hbo",),
        features=("mean", "minimum", "mean_first_third", "mean_last_third"),
    )
    items = [TrainingItem(first)]
    model = train(items, setup, "chosen", "lda", factory)
    path = save_in_datasets(model, items)[0]

    status = evaluate(second, path)

    assert all(channel.endswith(" hbo") for channel in model.info.feature_input.channels)
    assert b"tools.training" not in path.with_suffix(".joblib").read_bytes()  # the app has no tools
    windows = recording_windows(second, setup)
    assert len(status.predictions) == len(windows.ends) > 0
    np.testing.assert_array_equal(
        status.predictions.probabilities, model.predict_proba(windows.features)
    )


# Filled, a pair bad in every window is constant, and f_classif says so.
@pytest.mark.filterwarnings("ignore:Features .* are constant")
@pytest.mark.filterwarnings("ignore:invalid value encountered in divide")
def test_the_selection_keeps_the_features_that_separate_the_classes(
    rng: np.random.Generator,
) -> None:
    classes = np.repeat([0, 1], 50)
    features = rng.standard_normal((100, 6))
    features[:, 4] += 5.0 * classes
    features[:, 0] = np.nan

    estimator = select_best(shrinkage_lda, 1)(0).fit(features, classes)

    selector = estimator.named_steps["selectkbest"]
    np.testing.assert_array_equal(selector.get_support(), [False] * 4 + [True, False])
    assert estimator.predict_proba(features).shape == (100, 2)


def test_the_session_holds_out_the_trained_start(study: tuple[Path, Path, Path]) -> None:
    folder, first, _ = study
    items = [TrainingItem(first, 60.0)]
    model = train(items, SETUP, "start", "xgboost", xgboost)
    save_in_datasets(model, items)

    status = evaluate(first, model_path(folder, "start"))

    until = model.info.training[0].until_seconds
    assert status.state is ModelState.RUNNING
    assert status.predictions.ends[0] >= until + 10.0
    assert (
        status.checks[-1].text == f"trained on {model.info.training[0].span()}; predicts after it"
    )
    assert all(
        block.next_onset is None or block.next_onset > until
        for block in status.scores.blocks.blocks
    )


def test_a_model_trained_on_the_whole_run_is_blocked_on_it(
    study: tuple[Path, Path, Path],
) -> None:
    folder, first, _ = study
    items = [TrainingItem(first)]
    model = train(items, SETUP, "whole", "svm", svm)
    save_in_datasets(model, items)

    status = evaluate(first, model_path(folder, "whole"))

    assert status.state is ModelState.BLOCKED
    assert status.checks[-1].level is CheckLevel.FAILED
    assert status.checks[-1].text.startswith("trained on all of study sub-01 task-motor run-01")
    assert len(status.predictions) == 0
    assert report(status).endswith("No predictions")


def test_the_report_and_the_summary_name_the_scores_and_the_spans(
    study: tuple[Path, Path, Path],
) -> None:
    folder, first, second = study
    windows = [training_windows(first, SETUP)]
    model = fit(windows, SETUP, "first", "svm", svm)
    paths = save_in_datasets(model, [TrainingItem(first)])

    text = report(evaluate(second, paths[0]))
    lines = summary(model, windows, paths).splitlines()

    counts = class_counts(windows, helpers.REST_VS_TASK)
    assert lines[:2] == [f"rest: {counts['rest']} windows", f"task: {counts['task']} windows"]
    assert lines[2] == f"trained on {model.info.training[0].describe()}"
    assert lines[3] == f"saved to {paths[0]}"
    assert "  passed  Training data: not trained on this recording" in text
    assert "Trial-locked balanced accuracy, mean over t = 1–10 s: " in text
    assert "completed blocks right" in text


def test_a_whole_run_model_skips_an_unlabelled_tail_and_scores_none(
    tmp_path: Path, rng: np.random.Generator
) -> None:
    folder = dataset(tmp_path, "study")
    blocks = (*helpers.DEFAULT_BLOCKS, (4, 20.0))  # value 4 maps to no class, like a final rest
    synthetic = helpers.synthetic_recording(
        blocks=blocks, noise=0.002, pulse_amplitude=0.01, rng=rng
    )
    first = add_run(folder, helpers.as_recording(synthetic), 1)
    items = [TrainingItem(first)]
    model = train(items, SETUP, "late", "svm", svm)
    save_in_datasets(model, items)

    status = evaluate(first, model_path(folder, "late"))

    # After the trained span only the tail is left, in no class: nothing is predicted there.
    assert len(status.predictions) == 0
    assert status.state is ModelState.BETWEEN_TRIALS
    assert status.scores.trials.n_trials.max() == 0
    assert "State: between trials" in report(status)
    assert report(status).endswith("No predictions")


def test_the_evaluation_takes_settings_in_place_of_the_datasets(
    study: tuple[Path, Path, Path],
) -> None:
    folder, first, second = study
    unfiltered = Preset(
        "Unfiltered", (StageSettings("optical_density"), StageSettings("beer_lambert"))
    )
    setup = TrainingSetup(helpers.REST_VS_TASK, preset=unfiltered, baseline_rule=RULE)
    model = train([TrainingItem(first)], setup, "unfiltered", "svm", svm)
    path = save_in_datasets(model, [TrainingItem(first)])[0]
    settings = replace(load_config(folder).settings, view_preset=unfiltered)

    shown = evaluate(second, path)
    given = evaluate(second, path, settings=settings)

    assert check(shown, "Preset").level is CheckLevel.WARNING
    assert check(given, "Preset").text == "Unfiltered, as trained"
    windows = recording_windows(second, setup)
    np.testing.assert_array_equal(
        given.predictions.probabilities, model.predict_proba(windows.features)
    )


def with_parameters(factory: EstimatorFactory, **parameters: object) -> EstimatorFactory:
    """Return ``factory`` with ``set_params(**parameters)``, as a sweep's configuration sets
    them."""

    def build(seed: int) -> object:
        return factory(seed).set_params(**parameters)

    return build


SEGMENTS = TrainingSetup(helpers.REST_VS_TASK, baseline_rule=RULE, features=segment_names(10))
NEW_ESTIMATORS = {
    "rbf-svm": rbf_svm,
    "knn": knn,
    "spatial-pca": spatial_pca(shrinkage_lda, 1, 10, fit_class=0),
    "spatial-pca-best-8": spatial_pca(select_best(shrinkage_lda, 8), 2, 10, fit_class=0),
    "minirocket": with_parameters(
        minirocket, minirocket__features_per_channel=10, minirocket__n_features=840
    ),
    "riemann": with_parameters(
        riemann_lr,
        tangentspacefeatures__features_per_channel=10,
        tangentspacefeatures__blocks=2,
    ),
}


@pytest.mark.parametrize("name", NEW_ESTIMATORS)
def test_the_session_predicts_what_the_new_estimators_give(
    study: tuple[Path, Path, Path], name: str
) -> None:
    if name == "riemann":
        pytest.importorskip("pyriemann", reason="the riemann extra isn't installed")
    _, first, second = study
    items = [TrainingItem(first)]
    model = train(items, SEGMENTS, name, name, NEW_ESTIMATORS[name])
    path = save_in_datasets(model, items)[0]

    status = evaluate(second, path)

    assert b"tools.training" not in path.with_suffix(".joblib").read_bytes()  # the app has no tools
    windows = recording_windows(second, SEGMENTS)
    assert len(status.predictions) == len(windows.ends) > 0
    np.testing.assert_array_equal(
        status.predictions.probabilities, model.predict_proba(windows.features)
    )


@pytest.mark.parametrize(
    ("factory", "step"),
    [(riemann_lr, "tangentspacefeatures"), (minirocket, "minirocket")],
)
def test_an_estimator_that_reads_the_layout_needs_it(factory: EstimatorFactory, step: str) -> None:
    estimator = factory(0)

    assert estimator.get_params()[f"{step}__features_per_channel"] is None
    with pytest.raises(ValueError, match="Set features_per_channel"):
        estimator.fit(np.zeros((20, 40)), np.repeat([0, 1], 10))


def test_spatial_pca_of_a_factory_is_a_value() -> None:
    first, again = spatial_pca(shrinkage_lda, 1, 2), spatial_pca(shrinkage_lda, 1, 2)
    nested = spatial_pca(select_best(shrinkage_lda, 4), 2, 3, fit_class=0)

    assert first == again and hash(first) == hash(again)
    assert first != spatial_pca(shrinkage_lda, 2, 2)
    assert first.describe() == "spatial_pca(shrinkage_lda, 1)"
    assert nested.describe() == "spatial_pca(select_best(shrinkage_lda, 4), 2)"
    params = nested(0).get_params()
    assert (params["spatialpca__components"], params["spatialpca__fit_class"]) == (2, 0)
    assert params["pipeline__selectkbest__k"] == 4


def test_selecting_the_same_count_of_the_same_factory_is_one_factory() -> None:
    first, again, other = (
        select_best(shrinkage_lda, 4),
        select_best(shrinkage_lda, 4),
        select_best(shrinkage_lda, 8),
    )

    assert first == again and hash(first) == hash(again)
    assert first != other
    assert first.describe() == "select_best(shrinkage_lda, 4)"
    assert first(0).get_params()["selectkbest__k"] == 4
    with pytest.raises(ValueError, match="whole number ≥ 1 of features; got 0"):
        select_best(shrinkage_lda, 0)
