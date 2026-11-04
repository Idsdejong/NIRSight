"""Nested leave-one-subject-out selection: tuned numbers that are still fair.

For each target subject, the configuration is the one with the best objective on the *other*
included subjects, and the target's score is its score under that configuration, so a subject's
test data plays no part in choosing what it is scored with. There is one configuration per label
scheme and model. Each subject's curve is stored once, so this needs no retraining: its cost is
configurations × subjects, not × subjects². Pure functions of the stored curves.

Configurations are only compared on the same trials: ``check_same_trials`` refuses a set of scores
in which one subject's configurations are graded on different trials at a time of the objective.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from fnirs_analyses.classify.model import NO_CLASS
from fnirs_analyses.classify.scoring import TrialScores
from tools.experiments.splits import ALL_TRIALS

OBJECTIVE_SECONDS = (1.0, 10.0)  # the mean balanced accuracy over t = 1–10 s favours no single t


@dataclass(frozen=True, slots=True, eq=False)
class ConfigurationScore:
    """A subject's score under one configuration of a label scheme and a model.

    ``curves`` holds the trial-locked scores of each named set of test trials (``ALL_TRIALS``, and
    each test round on a split within a run).
    """

    subject: str
    scheme: str
    model: str
    configuration: str
    curves: Mapping[str, TrialScores]


@dataclass(frozen=True, slots=True, eq=False)
class Selection:
    """What nested selection chose for a target subject of a label scheme and a model.

    - ``configuration``: the best on the other subjects.
    - ``objective_on_others``: its mean objective over them.
    - ``curves``: the target's scores under it, the numbers to report.
    """

    subject: str
    scheme: str
    model: str
    configuration: str
    objective_on_others: float
    curves: Mapping[str, TrialScores]


def selection_objective(
    curve: TrialScores, seconds: tuple[float, float] = OBJECTIVE_SECONDS
) -> float:
    """Return the mean balanced accuracy over the curve's times within ``seconds``, both inclusive.

    NaN when a time in it has no trial: selection then refuses it rather than favour a curve with
    fewer points. Raise ``ValueError`` when the curve has no time within ``seconds``.
    """
    times = curve.times_seconds
    within = _within(curve, seconds)
    if not within.any():
        raise ValueError(
            f"The curve's times {times[0]:g} to {times[-1]:g} s have none within "
            f"{seconds[0]:g}–{seconds[1]:g} s; score the trials at those times"
        )
    return float(curve.balanced_accuracy[within].mean())


def check_same_trials(
    scores: Sequence[ConfigurationScore], seconds: tuple[float, float] = OBJECTIVE_SECONDS
) -> None:
    """Raise ``ValueError`` unless, per label scheme and subject, every configuration is graded on
    the same trials at every time within ``seconds``, over all the test trials."""
    first: dict[tuple[str, str], tuple[str, np.ndarray, np.ndarray]] = {}
    for score in scores:
        curve = score.curves[ALL_TRIALS]
        counted = curve.predicted[:, _within(curve, seconds)] != NO_CLASS
        seen = first.setdefault(
            (score.scheme, score.subject), (score.configuration, curve.onsets, counted)
        )
        if not (np.array_equal(seen[1], curve.onsets) and np.array_equal(seen[2], counted)):
            raise ValueError(
                f"{score.scheme} {score.subject}: {seen[0]} and {score.configuration} are graded "
                f"on different trials within {seconds[0]:g}–{seconds[1]:g} s, so comparing them "
                "isn't fair; check where calibration ends"
            )


def nested_selection(
    scores: Sequence[ConfigurationScore], seconds: tuple[float, float] = OBJECTIVE_SECONDS
) -> list[Selection]:
    """Return one selection per label scheme, model and target subject, in the order scored.

    A tie goes to the configuration scored first, so the grid's order decides and the result is
    the same every time. Raise ``ValueError`` with fewer than two subjects, when a configuration
    lacks a subject (each would be compared on different subjects), when configurations are graded
    on different trials (``check_same_trials``), or when an objective is NaN.
    """
    check_same_trials(scores, seconds)
    groups: dict[tuple[str, str], list[ConfigurationScore]] = {}
    for score in scores:
        groups.setdefault((score.scheme, score.model), []).append(score)
    selected = []
    for (scheme, model), members in groups.items():
        subjects = list(dict.fromkeys(score.subject for score in members))
        configurations = list(dict.fromkeys(score.configuration for score in members))
        if len(subjects) < 2:
            raise ValueError(f"{scheme} {model}: selecting on other subjects needs two or more")
        table = _objectives(scheme, model, members, subjects, configurations, seconds)
        curves = {(score.configuration, score.subject): score.curves for score in members}
        for target, subject in enumerate(subjects):
            on_others = np.delete(table, target, axis=1).mean(axis=1)
            best = int(np.argmax(on_others))  # the first of equals, the grid's first
            chosen = configurations[best]
            selected.append(
                Selection(
                    subject,
                    scheme,
                    model,
                    chosen,
                    float(on_others[best]),
                    curves[chosen, subject],
                )
            )
    return selected


def _within(curve: TrialScores, seconds: tuple[float, float]) -> np.ndarray:
    times = curve.times_seconds
    return (times >= seconds[0]) & (times <= seconds[1])


def _objectives(
    scheme: str,
    model: str,
    members: Sequence[ConfigurationScore],
    subjects: Sequence[str],
    configurations: Sequence[str],
    seconds: tuple[float, float],
) -> np.ndarray:
    """Return the objectives ``(n_configurations, n_subjects)``; raise when one is missing."""
    objectives = {
        (score.configuration, score.subject): selection_objective(score.curves[ALL_TRIALS], seconds)
        for score in members
    }
    table = np.full((len(configurations), len(subjects)), np.nan)
    for row, configuration in enumerate(configurations):
        for column, subject in enumerate(subjects):
            if (configuration, subject) not in objectives:
                raise ValueError(f"{scheme} {model} {configuration} has no score for {subject}")
            value = objectives[configuration, subject]
            if np.isnan(value):
                raise ValueError(
                    f"{scheme} {model} {configuration}: {subject} has a time within "
                    f"{seconds[0]:g}–{seconds[1]:g} s without a trial, so no objective"
                )
            table[row, column] = value
    return table
