"""The scoring path: predictions on cut windows, equal to a session's and checked against it."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.classify.scoring import score_trials
from fnirs_analyses.processing.presets import TS_INSPIRED, Preset, StageSettings
from fnirs_analyses.session.dataset import load_config, prepare_recording
from tests.tools.experiments import rounds
from tools.datasets.finger_tapping import L1
from tools.experiments.batch_scoring import (
    SessionMismatch,
    check_against_session,
    held_out_predictions,
    replay,
    replay_settings,
    score_groups,
    second_scores,
)
from tools.training.training import (
    TrainingItem,
    TrainingSetup,
    prepared_windows,
    shrinkage_lda,
    train,
)

SETUP = TrainingSetup(L1.classes)
UNFILTERED = Preset("Unfiltered", (StageSettings("optical_density"), StageSettings("beer_lambert")))


@pytest.fixture
def runs(tmp_path: Path, rng: np.random.Generator) -> tuple[Path, Path]:
    """Return two runs of one subject in a new dataset."""
    folder = rounds.new_dataset(tmp_path)
    return (
        rounds.add_run(folder, "01", 1, rounds.tap_recording(rng)),
        rounds.add_run(folder, "01", 2, rounds.tap_recording(rng)),
    )


def test_every_window_is_predicted_on_a_recording_not_trained_on(
    runs: tuple[Path, Path], tmp_path: Path
) -> None:
    first, second = runs
    model = train([TrainingItem(first)], SETUP, "m", "lda", shrinkage_lda)
    prepared = prepare_recording(second)
    windows = prepared_windows(prepared, SETUP)

    predictions = held_out_predictions(model, windows)

    np.testing.assert_array_equal(predictions.ends, windows.ends)
    np.testing.assert_array_equal(predictions.probabilities, model.predict_proba(windows.features))
    status = replay(model, second, SETUP, tmp_path)
    check_against_session(predictions, status, SETUP.classes, prepared.translated_markers)


def test_only_windows_after_the_trained_span_are_predicted_on_the_trained_recording(
    runs: tuple[Path, Path], tmp_path: Path
) -> None:
    first, _ = runs
    model = train([TrainingItem(first, 330.0)], SETUP, "m", "lda", shrinkage_lda)
    prepared = prepare_recording(first)

    predictions = held_out_predictions(model, prepared_windows(prepared, SETUP))

    trained = model.info.training[0]
    assert trained.until_seconds <= 330.0
    assert predictions.ends[0] >= trained.until_seconds + SETUP.window.window_seconds
    status = replay(model, first, SETUP, tmp_path)
    assert len(status.predictions) == len(predictions) > 0
    check_against_session(predictions, status, SETUP.classes, prepared.translated_markers)


def test_a_session_replays_the_setups_signal_and_not_the_datasets(
    runs: tuple[Path, Path], tmp_path: Path
) -> None:
    first, second = runs
    setup = replace(SETUP, preset=UNFILTERED)
    model = train([TrainingItem(first)], setup, "m", "lda", shrinkage_lda)
    prepared = prepare_recording(second)

    status = replay(model, second, setup, tmp_path)

    assert replay_settings(second, setup).view_preset == UNFILTERED
    assert replay_settings(second, setup).markers == load_config(second.parents[2]).settings.markers
    check = next(check for check in status.checks if check.name == "Preset")
    assert check.text == "Unfiltered, as trained"
    predictions = held_out_predictions(model, prepared_windows(prepared, setup))
    check_against_session(predictions, status, setup.classes, prepared.translated_markers)


def test_any_prediction_that_differs_fails_the_check(
    runs: tuple[Path, Path], tmp_path: Path
) -> None:
    first, second = runs
    model = train([TrainingItem(first)], SETUP, "m", "lda", shrinkage_lda)
    prepared = prepare_recording(second)
    predictions = held_out_predictions(model, prepared_windows(prepared, SETUP))
    status = replay(model, second, SETUP, tmp_path)
    markers = prepared.translated_markers
    probabilities = predictions.probabilities.copy()
    probabilities[3, 0] = np.nextafter(probabilities[3, 0], 2.0)  # the smallest change there is
    changed = replace(predictions, probabilities=probabilities)
    shorter = predictions.up_to(float(predictions.ends[-2]))

    with pytest.raises(SessionMismatch, match="m: 1 predictions differ from the session's"):
        check_against_session(changed, status, SETUP.classes, markers)
    with pytest.raises(SessionMismatch, match="at other ends"):
        check_against_session(shorter, status, SETUP.classes, markers)
    with pytest.raises(SessionMismatch, match="trial onsets"):
        check_against_session(predictions, status, SETUP.classes, markers[:-3])


def test_each_named_set_of_trials_is_scored_alone(runs: tuple[Path, Path]) -> None:
    first, second = runs
    model = train([TrainingItem(first)], SETUP, "m", "lda", shrinkage_lda)
    prepared = prepare_recording(second)
    predictions = held_out_predictions(model, prepared_windows(prepared, SETUP))
    markers = prepared.translated_markers
    times = np.array([1.0, 2.0])

    found = score_groups(predictions, SETUP.classes, {"all": markers, "some": markers[:9]}, times)

    expected = score_trials(predictions, SETUP.classes, markers[:9], times)
    assert list(found) == ["all", "some"]
    np.testing.assert_array_equal(found["some"].onsets, expected.onsets)
    np.testing.assert_array_equal(found["some"].predicted, expected.predicted)
    assert len(found["all"].onsets) == 50


def test_per_second_scores_equal_the_sessions(runs: tuple[Path, Path], tmp_path: Path) -> None:
    first, second = runs
    model = train([TrainingItem(first)], SETUP, "m", "lda", shrinkage_lda)
    prepared = prepare_recording(second)
    predictions = held_out_predictions(model, prepared_windows(prepared, SETUP))

    found = second_scores(
        predictions, SETUP.classes, prepared.translated_markers, SETUP.window.delay_seconds
    )

    session = replay(model, second, SETUP, tmp_path).scores.seconds
    assert found.balanced_accuracy == session.balanced_accuracy
    np.testing.assert_array_equal(found.confusion, session.confusion)


def test_a_session_that_blocks_the_model_fails_the_check(
    runs: tuple[Path, Path], tmp_path: Path
) -> None:
    first, second = runs
    setup = replace(SETUP, preset=TS_INSPIRED)
    model = train([TrainingItem(first)], SETUP, "m", "lda", shrinkage_lda)
    prepared = prepare_recording(second)
    predictions = held_out_predictions(model, prepared_windows(prepared, SETUP))

    # The TS-inspired view can't reach Hb without an age, so the session blocks the model.
    status = replay(model, second, setup, tmp_path)

    with pytest.raises(SessionMismatch, match="at other ends"):
        check_against_session(predictions, status, SETUP.classes, prepared.translated_markers)
