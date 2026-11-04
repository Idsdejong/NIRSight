"""Evaluation: a model tested by the program itself, in a headless replay of a dataset recording.

``evaluate`` opens the recording as the app does (``open_session`` with the dataset's
``nirsight.json`` settings), replays it at max speed with the model loaded, and returns the
model's status once every sample is processed: its checks, predictions and scores. On a
recording the model was trained on, the session predicts only after the trained span, so the
scores are of held-out time only. ``report`` writes the status out as text.
"""

from __future__ import annotations

import math
import os
import time

from fnirs_analyses.classify.model import Classes
from fnirs_analyses.classify.scoring import (
    BlockScore,
    SwitchKind,
    objective_trials,
    selection_objective,
    trial_confusion,
)
from fnirs_analyses.session.dataset import dataset_of, load_config
from fnirs_analyses.session.factory import FileSpec, open_session
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import Level, ModelStatus, RunState, Snapshot
from fnirs_analyses.sources.file import MAX_SPEED

POLL_SECONDS = 0.05


def evaluate(
    recording: str | os.PathLike[str],
    model: str | os.PathLike[str],
    *,
    settings: SessionSettings | None = None,
    timeout_seconds: float = 600.0,
) -> ModelStatus:
    """Return the status of ``model`` (its JSON file) after a max-speed replay of the dataset
    recording at ``recording``, with ``settings`` in place of the dataset's when given.

    Raise ``ValueError`` for a recording in no dataset, ``RuntimeError`` when the session fails
    or the model doesn't load, and ``TimeoutError`` after ``timeout_seconds``.
    """
    dataset = dataset_of(recording)
    if dataset is None:
        raise ValueError(f"{recording} is in no dataset")
    # The model classifies the session's signal, so a model trained on another preset needs it here.
    settings = load_config(dataset).settings if settings is None else settings
    deadline = time.monotonic() + timeout_seconds
    with open_session(FileSpec(recording, MAX_SPEED), settings, model=model) as runner:
        while True:
            if runner.error is not None:
                raise RuntimeError(f"The session failed: {runner.error}")
            snapshot = runner.latest
            if snapshot is not None and snapshot.stream.state is RunState.FAILED:
                raise RuntimeError(f"The replay failed: {_errors(snapshot)}")
            if snapshot is not None and snapshot.stream.state is RunState.FINISHED:
                break
            if time.monotonic() > deadline:
                raise TimeoutError(f"The replay took longer than {timeout_seconds:g} s")
            time.sleep(POLL_SECONDS)
    if snapshot.model is None:
        raise RuntimeError(f"The model didn't load: {_errors(snapshot)}")
    return snapshot.model


def report(status: ModelStatus) -> str:
    """Return the model, its checks, its first prediction and its scores as text lines."""
    info = status.info
    classes = info.classes
    lines = [
        f"Model {info.name} ({info.algorithm}): {' vs '.join(classes.names)}",
        f"State: {status.state}",
        "Checks:",
        *(f"  {check.level:<7} {check.name}: {check.text}" for check in status.checks),
        _channels(status),
    ]
    predictions = status.predictions
    if len(predictions) == 0:
        return "\n".join([*lines, "No predictions"])
    lines.append(
        f"Predictions: {len(predictions)}, the first at {predictions.ends[0]:.1f} s, the last "
        f"at {predictions.ends[-1]:.1f} s"
    )
    if status.scores is None:
        return "\n".join([*lines, status.scoring_off or "Not scored"])
    trials = status.scores.trials
    accuracy = selection_objective(trials)
    if math.isnan(accuracy):
        return "\n".join([*lines, "No trial-locked score: a time within t = 1–10 s has no trial"])
    confusion = trial_confusion(trials)
    recalls = zip(classes.names, confusion.recall, strict=True)
    lines += [
        f"Trial-locked balanced accuracy, mean over t = 1–10 s: {accuracy:.3f} (chance "
        f"{trials.chance:.3f}), up to {objective_trials(trials)} trials",
        "  recall: " + ", ".join(f"{name} {recall:.3f}" for name, recall in recalls),
        "  confusion pooled over t = 1–10 s (rows expected, columns predicted):",
        *_confusion(classes, confusion.counts),
    ]
    blocks = status.scores.blocks
    completed = blocks.completed
    median = blocks.median_switch_seconds
    lines += [
        f"Blocks: {blocks.n_right} of {len(completed)} completed blocks right; median switch "
        + ("–" if median is None else f"{median:.1f} s"),
        *(_block(classes, block) for block in blocks.blocks),
    ]
    return "\n".join(lines)


def _channels(status: ModelStatus) -> str:
    channels = status.channels
    if not channels.flags_known:
        return f"Pairs: {len(channels.pairs)} read; no quality flags"
    imputed = ", ".join(channels.imputed) or "none"
    return f"Pairs: {len(channels.pairs)} read; flagged bad and filled from training: {imputed}"


def _confusion(classes: Classes, confusion: object) -> list[str]:
    width = max(len(name) for name in classes.names) + 2
    head = " " * (width + 2) + "".join(f"{name:>{width}}" for name in classes.names)
    rows = [
        f"  {name:<{width}}" + "".join(f"{int(count):>{width}}" for count in row)
        for name, row in zip(classes.names, confusion, strict=True)
    ]
    return [head, *rows]


def _block(classes: Classes, block: BlockScore) -> str:
    end = "running" if block.next_onset is None else f"{block.next_onset:6.1f} s"
    predicted = "–" if block.predicted is None else classes.names[block.predicted]
    switch = block.switch
    if switch.kind is SwitchKind.SECONDS and switch.seconds is not None:
        switched = f"switched after {switch.seconds:.1f} s"
    else:
        switched = str(switch.kind)
    mark = "right" if block.right else ("wrong" if block.complete else "")
    return (
        f"  {block.marker.time:6.1f} s – {end}  {block.marker.value:<12} expected "
        f"{classes.names[block.expected]:<8} predicted {predicted:<8} "
        f"P {block.mean_probability:.2f}  {switched:<22} {mark}"
    ).rstrip()


def _errors(snapshot: Snapshot) -> str:
    texts = [message.text for message in snapshot.messages if message.level is Level.ERROR]
    return "; ".join(texts) or "no error message"
