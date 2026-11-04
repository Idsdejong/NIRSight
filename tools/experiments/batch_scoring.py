"""The scoring path: predictions on cut windows, and the check that a session gives the same.

A headless replay (``evaluate``) is the reference, since it is what the app computes, but it is
too slow for a sweep. So a sweep predicts on the windows directly: the windows a session would
predict on, through ``Model.predict_proba``, the call the live model makes, one window at a time.
Scoring is the program's own (``score_trials``, ``score_seconds``). ``check_against_session``
compares the two exactly, on a sample of what a sweep scores, so the paper's claim that its numbers
are what the app computes stays checked in every run.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path

import numpy as np

from fnirs_analyses.classify.model import Classes, Model, save_model
from fnirs_analyses.classify.predictions import Predictions
from fnirs_analyses.classify.scoring import (
    TRIAL_TIMES_SECONDS,
    SecondScores,
    TrialScores,
    expected_classes,
    score_seconds,
    score_trials,
)
from fnirs_analyses.core.events import Marker
from fnirs_analyses.session.dataset import dataset_of, load_config
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import ModelStatus
from tools.training.evaluation import evaluate
from tools.training.training import RecordingWindows, TrainingSetup


class SessionMismatch(RuntimeError):
    """A session's predictions or scores differ from the scoring path's."""


def held_out_predictions(model: Model, windows: RecordingWindows) -> Predictions:
    """Return what a session's model issues over ``windows``, every window of a recording: all of
    them, or on a recording the model was trained on, those after the trained span."""
    start = model.info.held_out_from(windows.recording)
    keep = np.ones(len(windows.ends), dtype=bool) if start is None else windows.ends >= start
    ends = windows.ends[keep]
    unknown = np.full(len(ends), np.nan)  # no session clock outside a session
    return Predictions(ends, model.predict_proba(windows.features[keep]), unknown, unknown)


def score_groups(
    predictions: Predictions,
    classes: Classes,
    trials: Mapping[str, Sequence[Marker]],
    times_seconds: np.ndarray = TRIAL_TIMES_SECONDS,
) -> dict[str, TrialScores]:
    """Return the trial-locked scores of each named set of translated markers."""
    return {
        name: score_trials(predictions, classes, markers, times_seconds)
        for name, markers in trials.items()
    }


def second_scores(
    predictions: Predictions, classes: Classes, markers: Sequence[Marker], delay_seconds: float
) -> SecondScores:
    """Return the per-second scores of ``predictions`` against translated ``markers``, each end
    graded at ``e − delay_seconds``: unlike the trial-locked scores, they depend on the delay."""
    expected = expected_classes(classes, markers, predictions.ends, delay_seconds)
    return score_seconds(expected, predictions.predicted, len(classes))


def replay_settings(path: str | os.PathLike[str], setup: TrainingSetup) -> SessionSettings:
    """Return the settings of a session that computes the signal ``setup`` trains on, for the
    dataset recording at ``path``: its dataset's, with the setup's signal settings."""
    return replace(
        load_config(dataset_of(path)).settings,
        view_preset=setup.preset,
        baseline_rule=setup.baseline_rule,
        processing_sample_rate_hz=setup.processing_sample_rate_hz,
    )


def replay(
    model: Model,
    path: str | os.PathLike[str],
    setup: TrainingSetup,
    folder: str | os.PathLike[str],
) -> ModelStatus:
    """Save ``model`` in ``folder`` under its name and return its status after a headless session
    replays the dataset recording at ``path`` with the signal settings of ``setup``."""
    json_path = Path(folder) / f"{model.info.name}.json"
    save_model(json_path, model)
    return evaluate(path, json_path, settings=replay_settings(path, setup))


def check_against_session(
    predictions: Predictions,
    status: ModelStatus,
    classes: Classes,
    markers: Sequence[Marker],
) -> None:
    """Raise ``SessionMismatch`` unless the session issued exactly ``predictions`` and the trial
    curve from them over translated ``markers`` is exactly the session's own."""
    name = status.info.name
    issued = status.predictions
    if not np.array_equal(predictions.ends, issued.ends):
        raise SessionMismatch(
            f"{name}: the session issued {len(issued)} predictions and the scoring path "
            f"{len(predictions)}, at other ends"
        )
    if not np.array_equal(predictions.probabilities, issued.probabilities):
        differs = np.flatnonzero((predictions.probabilities != issued.probabilities).any(axis=1))
        raise SessionMismatch(
            f"{name}: {len(differs)} predictions differ from the session's, the first at "
            f"{predictions.ends[differs[0]]:.1f} s"
        )
    if status.scores is None:
        raise SessionMismatch(f"{name}: the session has no scores: {status.scoring_off}")
    session = status.scores.trials
    ours = score_trials(predictions, classes, markers, session.times_seconds)
    for field in ("onsets", "expected", "predicted"):
        if not np.array_equal(getattr(ours, field), getattr(session, field)):
            raise SessionMismatch(f"{name}: the session's trial {field} differ from the path's")
    if not np.array_equal(ours.balanced_accuracy, session.balanced_accuracy, equal_nan=True):
        raise SessionMismatch(f"{name}: the session's trial curve differs from the path's")
