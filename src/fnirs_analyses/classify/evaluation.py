"""Evaluation: folds over runs, a test run replayed through the live model, and its scores.

A test run is replayed through ``LiveModel`` in one chunk, after the bundle checks, with the run's
own bad pairs filled in. That is the session's code path, so a batch's predictions equal what the
app shows for the same file and bundle.

Extension point: ``EVALUATIONS`` maps a scheme's name to a function from groups of runs to folds.
A scheme is one function and one entry (M11.2 adds ``leave_one_run_out``).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from fnirs_analyses.classify.bundle import Bundle
from fnirs_analyses.classify.checks import channel_use, check_bundle, first_failure
from fnirs_analyses.classify.live import LiveModel
from fnirs_analyses.classify.predictions import Predictions
from fnirs_analyses.classify.runs import PreparedRun
from fnirs_analyses.classify.scoring import behaviour, score
from fnirs_analyses.classify.tasks import Classes
from fnirs_analyses.classify.windows import label_margins
from fnirs_analyses.core.triggers import Trigger


@dataclass(frozen=True, slots=True)
class Fold:
    """One fold: its group (a subject), a name unique among the folds, the training runs and the
    test run, by run name."""

    group: str
    name: str
    train: tuple[str, ...]
    test: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "train", tuple(self.train))
        if not self.train:
            raise ValueError(f"Fold {self.name} has no training runs; give it one or more")
        if self.test in self.train:
            raise ValueError(f"Fold {self.name} tests on {self.test}, a training run")


def last_run_held_out(groups: Mapping[str, Sequence[str]]) -> tuple[Fold, ...]:
    """Return a fold per group that trains on every run before the last and tests on the last.

    ``groups`` maps a group to its run names in recording order; a group with one run gives no
    fold. The fold is named after its group.
    """
    return tuple(
        Fold(group, group, tuple(runs[:-1]), runs[-1])
        for group, runs in groups.items()
        if len(runs) >= 2
    )


Evaluation = Callable[[Mapping[str, Sequence[str]]], tuple[Fold, ...]]

EVALUATIONS: dict[str, Evaluation] = {"last_run_held_out": last_run_held_out}


def replay(bundle: Bundle, run: PreparedRun) -> Predictions:
    """Return the predictions a session makes on the run with the bundle, as the live model
    issues them (lag and issued times NaN).

    Raise ``ValueError`` when a bundle check fails, naming the run and the check.
    """
    context = run.context()
    failed = first_failure(check_bundle(bundle.info, context, run.rule))
    if failed is not None:
        raise ValueError(f"Model blocked on {run.name}: {failed.name}: {failed.text}")
    model = LiveModel(bundle, context)
    model.set_imputed_pairs(channel_use(bundle.info, run.flags).imputed)
    model.push(run.recording.times, run.recording.intensities)
    return model.log.view()


@dataclass(frozen=True, slots=True)
class RunScores:
    """A test run's scores, as plain numbers.

    - Per second: ``n_scored`` of ``n_predictions`` ends, ``accuracy``, ``balanced_accuracy``,
      ``chance``, ``recall`` per class (NaN for a class never expected) and ``confusion`` (rows
      expected, columns predicted).
    - Per block: ``blocks_right`` of ``blocks_completed``, ``median_switch_seconds`` (NaN
      without a switch).
    - Behaviour: ``switches_per_minute`` and ``uncertain_share``.
    - ``min_label_margin_seconds``: the smallest distance from a label time to a trigger.
    """

    n_predictions: int
    n_scored: int
    accuracy: float
    balanced_accuracy: float
    chance: float
    recall: tuple[float, ...]
    confusion: tuple[tuple[int, ...], ...]
    blocks_right: int
    blocks_completed: int
    median_switch_seconds: float
    switches_per_minute: float
    uncertain_share: float
    min_label_margin_seconds: float


def run_scores(
    predictions: Predictions,
    classes: Classes,
    triggers: Sequence[Trigger],
    delay_seconds: float,
) -> RunScores:
    """Return the per-second, per-block and behaviour scores of a run's predictions."""
    scores = score(predictions, classes, triggers, delay_seconds)
    seconds, blocks = scores.seconds, scores.blocks
    confusion = seconds.confusion
    accuracy = float(np.trace(confusion) / seconds.n_scored) if seconds.n_scored else math.nan
    model_behaviour = behaviour(predictions, len(classes))
    margins = label_margins(triggers, predictions.ends, delay_seconds)
    median_switch = blocks.median_switch_seconds
    return RunScores(
        n_predictions=len(predictions),
        n_scored=seconds.n_scored,
        accuracy=accuracy,
        balanced_accuracy=seconds.balanced_accuracy,
        chance=seconds.chance,
        recall=tuple(float(value) for value in seconds.recall),
        confusion=tuple(tuple(int(n) for n in row) for row in confusion),
        blocks_right=blocks.n_right,
        blocks_completed=len(blocks.completed),
        median_switch_seconds=math.nan if median_switch is None else float(median_switch),
        switches_per_minute=(
            math.nan if model_behaviour is None else model_behaviour.switches_per_minute
        ),
        uncertain_share=math.nan if model_behaviour is None else model_behaviour.uncertain_share,
        min_label_margin_seconds=float(margins.min()) if len(margins) else math.inf,
    )
