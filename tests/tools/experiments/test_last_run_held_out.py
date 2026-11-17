"""Each subject's last run held out: what trains, what is graded, the session check and the text."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.classify.scoring import score, selection_objective
from fnirs_analyses.processing.presets import REFERENCE
from fnirs_analyses.session.dataset import models, prepare_recording
from tests.tools.experiments import rounds
from tools.datasets.finger_tapping import L1
from tools.experiments.batch_scoring import SessionMismatch, held_out_predictions
from tools.experiments.last_run_held_out import (
    HeldOutScore,
    held_out_subjects,
    last_run_held_out,
    results_text,
    score_subject,
)
from tools.training.training import (
    TrainingSetup,
    balanced_logistic_regression,
    fit,
    logistic_regression,
    prepared_windows,
    shrinkage_lda,
    training_windows,
)

SCHEMES = {"rest vs tapping": L1.classes}
LDA = {"lda": shrinkage_lda}
LOGISTIC = {"logreg": logistic_regression}


@pytest.fixture
def dataset(tmp_path: Path, rng: np.random.Generator) -> Path:
    """Return a dataset with a subject of three runs, one of two and one of one."""
    folder = rounds.new_dataset(tmp_path)
    for subject, count in (("01", 3), ("02", 2), ("03", 1)):
        for run in range(1, count + 1):
            rounds.add_run(folder, subject, run, rounds.tap_recording(rng))
    return folder


def test_a_subject_with_one_run_has_nothing_to_hold_out(dataset: Path) -> None:
    subjects = held_out_subjects(dataset)

    assert list(subjects) == ["01", "02"]
    assert len(subjects["01"]) == 3


def test_a_model_trains_on_the_earlier_runs_and_is_graded_on_the_last(dataset: Path) -> None:
    runs = held_out_subjects(dataset)["01"]
    setup = TrainingSetup(L1.classes)

    found = score_subject("01", runs, {("L1", "Reference"): setup}, LDA, 0, (3.0, 10.0))

    windows = [training_windows(path, setup) for path in runs[:2]]
    model = fit(windows, setup, "m", "lda", shrinkage_lda)
    prepared = prepare_recording(runs[2])
    predictions = held_out_predictions(model, prepared_windows(prepared, setup))
    expected = score(predictions, setup.classes, prepared.translated_markers)
    assert len(found) == 1
    assert found[0].key == ("01", "L1", "Reference", "lda")
    assert found[0].objective == selection_objective(expected.trials)
    curve = expected.trials
    assert found[0].at_seconds[3.0] == curve.balanced_accuracy[curve.times_seconds == 3.0][0]
    assert found[0].blocks_right == expected.blocks.n_right
    assert found[0].blocks_completed == len(expected.blocks.completed)


def test_the_experiment_replays_in_a_session_and_leaves_the_dataset(dataset: Path) -> None:
    scores = last_run_held_out(dataset, SCHEMES, (REFERENCE,), LDA, replays=1)

    assert [item.subject for item in scores] == ["01", "02"]
    assert models(dataset) == []


def test_a_replayed_session_has_to_match(dataset: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def differs(*args: object) -> None:
        raise SessionMismatch("differs")

    monkeypatch.setattr("tools.experiments.last_run_held_out.check_against_session", differs)
    runs = held_out_subjects(dataset)["02"]
    setups = {("L1", "Reference"): TrainingSetup(L1.classes)}

    with pytest.raises(SessionMismatch):
        score_subject("02", runs, setups, LDA, 0, (), {("02", "L1", "Reference", "lda")})


def test_an_experiment_without_a_subject_with_two_runs_is_refused(
    tmp_path: Path, rng: np.random.Generator
) -> None:
    folder = rounds.new_dataset(tmp_path)
    rounds.add_run(folder, "01", 1, rounds.tap_recording(rng))

    with pytest.raises(ValueError, match="No subject in .* has two or more runs"):
        last_run_held_out(folder, SCHEMES, (REFERENCE,), LDA)


def held_out(subject: str, preset: str, algorithm: str, objective: float) -> HeldOutScore:
    return HeldOutScore(subject, "s", preset, algorithm, objective, {3.0: 0.25}, 3, 4, 5.0)


def test_the_text_lists_subjects_summaries_and_paired_differences() -> None:
    scores = [
        held_out("01", "A", "svm", 0.5),
        held_out("01", "A", "lda", 0.75),
        held_out("01", "B", "svm", 0.5),
        held_out("01", "B", "lda", 0.5),
        held_out("02", "A", "svm", 0.5),
        held_out("02", "A", "lda", 0.25),
        held_out("02", "B", "svm", 0.75),
        held_out("02", "B", "lda", 0.75),
    ]

    lines = results_text(scores, "svm", "A").splitlines()

    assert lines[1].split() == ["01", "s", "A", "svm", "0.500", "0.250", "3/4", "5.0"]
    summary = next(line for line in lines if line.startswith("s") and "A" in line and "lda" in line)
    assert "mean 0.500 ± 0.354" in summary
    assert "range 0.250–0.750" in summary
    assert "t=3 0.250" in summary
    assert "blocks right 0.750" in summary
    paired = next(line for line in lines if " lda " in f" {line} " and "better" in line)
    assert "+0.000 ± 0.354 · 1 better, 1 worse" in paired
    assert any(line.startswith("Presets minus A") for line in lines)
    assert any("B svm" in line and "+0.125" in line for line in lines)


def test_logistic_regression_fills_a_nan_feature_and_uses_the_seed() -> None:
    features = np.array([[0.0, 1.0], [1.0, np.nan], [0.1, 0.9], [0.9, 0.1]])
    classes = np.array([0, 1, 0, 1])

    model = logistic_regression(3).fit(features, classes)

    assert model.predict_proba(features).shape == (4, 2)
    assert model.steps[-1][1].random_state == 3


def test_balanced_logistic_regression_weighs_the_classes_and_fills_a_nan_feature() -> None:
    features = np.array([[0.0, 1.0], [1.0, np.nan], [0.1, 0.9], [0.9, 0.1], [0.8, 0.2]])
    classes = np.array([0, 1, 0, 1, 1])

    model = balanced_logistic_regression(3).fit(features, classes)

    assert model.predict_proba(features).shape == (5, 2)
    assert model.steps[-1][1].class_weight == "balanced"
    assert model.steps[-1][1].random_state == 3
