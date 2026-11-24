"""The scoring path: predictions on cut windows, and the check that a session gives the same.

A headless replay (``evaluate``) is the reference, since it is what the app computes, but it is
too slow for a sweep. So a sweep predicts on the windows directly: the windows a session would
predict on, through ``Model.predict_proba``, the call the live model makes, one window at a time.
Scoring is the program's own (``score_trials``). ``check_against_session``
compares the two exactly, on a sample of what a sweep scores, so the paper's claim that its numbers
are what the app computes stays checked in every run.

A session with markers predicts only during trials, and so does ``held_out_predictions``. The
paper's pre-onset control is offline only: ``every_window=True`` predicts on every window, and
``within_trial=False`` scores from −5 s (``score_trials``).
"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path

import numpy as np

from fnirs_analyses.classify.model import Classes, Model, save_model
from fnirs_analyses.classify.predictions import Predictions
from fnirs_analyses.classify.scoring import TRIAL_TIMES_SECONDS, TrialScores, score_trials
from fnirs_analyses.core.events import Marker
from fnirs_analyses.session.dataset import dataset_of, load_config
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import ModelStatus
from tools.training.evaluation import evaluate
from tools.training.training import RecordingWindows, TrainingSetup


class SessionMismatch(RuntimeError):
    """A session's predictions or scores differ from the scoring path's."""


def held_out_predictions(
    model: Model, windows: RecordingWindows, *, every_window: bool = False, batched: bool = False
) -> Predictions:
    """Return what a session's model issues over ``windows``, every window of a recording: those in
    a trial, or on a recording the model was trained on, those after the trained span.

    ``every_window`` keeps the windows outside trials too, for the pre-onset control; a session
    issues those only without markers. ``batched`` predicts all windows at once
    (``batched_probabilities``): the predicted class of every window is still the session's, but
    the probabilities may differ from it in the last bits.
    """
    start = model.info.held_out_from(windows.recording)
    keep = np.ones(len(windows.ends), dtype=bool) if every_window else windows.in_trial.copy()
    if start is not None:
        keep &= windows.ends >= start
    ends = windows.ends[keep]
    unknown = np.full(len(ends), np.nan)  # no session clock outside a session
    features = windows.features[keep]
    found = batched_probabilities(model, features) if batched else model.predict_proba(features)
    return Predictions(ends, found, unknown, unknown)


# A batch of rows is rounded differently from single rows by about 1e-15; a window whose two most
# likely classes are closer than this is predicted alone, as a session does, so its class is too.
TIE_MARGIN = 1e-9


def batched_probabilities(model: Model, features: np.ndarray) -> np.ndarray:
    """Return the probabilities of ``features (k, n_features)``, all rows at once: about a hundred
    times faster than a session's one window at a time (``Model.predict_proba``). Each row's most
    likely class is the session's: rows whose two highest probabilities lie within
    ``TIE_MARGIN`` are computed one at a time, as a session computes them."""
    features = np.asarray(features, dtype=np.float64)
    if len(features) == 0:
        return model.predict_proba(features)
    found = np.array(model.estimator.predict_proba(features), dtype=np.float64)
    if found.shape[1] > 1:
        top = np.sort(found, axis=1)[:, -2:]
        close = np.flatnonzero(top[:, 1] - top[:, 0] < TIE_MARGIN)
        if len(close):
            found[close] = model.predict_proba(features[close])
    return found


def score_groups(
    predictions: Predictions,
    classes: Classes,
    trials: Mapping[str, Sequence[Marker]],
    times_seconds: np.ndarray = TRIAL_TIMES_SECONDS,
    *,
    within_trial: bool = True,
) -> dict[str, TrialScores]:
    """Return the trial-locked scores of each named set of translated markers; ``within_trial``
    as in ``score_trials``."""
    return {
        name: score_trials(predictions, classes, markers, times_seconds, within_trial=within_trial)
        for name, markers in trials.items()
    }


def replay_settings(path: str | os.PathLike[str], setup: TrainingSetup) -> SessionSettings:
    """Return the settings of a session that computes the signal ``setup`` trains on, for the
    dataset recording at ``path``: its dataset's, with the setup's signal settings and quality
    thresholds."""
    settings = replace(
        load_config(dataset_of(path)).settings,
        view_preset=setup.preset,
        baseline_rule=setup.baseline_rule,
        processing_sample_rate_hz=setup.processing_sample_rate_hz,
    )
    if setup.thresholds is None:
        return settings
    return replace(settings, thresholds=setup.thresholds)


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
