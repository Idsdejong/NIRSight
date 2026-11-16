"""Selection: a configuration chosen from the stored curves, with no test data in the choice.

Two rules, both pure functions of the stored curves, so neither needs retraining:

- **Development selection** (``development_selection``), the rule the sweeps use: per label
  scheme, the configuration of each model with the best mean objective on the development splits,
  and the best across the scheme's models (``OVERALL``). Given each configuration's total delay,
  the tie-breaker takes the one with the smallest delay within ``DELAY_MARGIN`` of the best. Each
  subject's objective is first averaged over its splits, then over subjects, so a subject with
  two splits counts once. The test
  splits are scored after the choice is committed; their curves are what is reported, and they
  never enter the choice.
- **Nested leave-one-subject-out** (``nested_selection``): for each target subject, the
  configuration with the best objective on the *other* subjects, one split per subject. It gives
  each subject its own configuration and is fair only when the sweep runs once without anyone
  looking; no experiment uses it now.

Configurations are only compared on the same trials: ``check_same_trials`` refuses a set of scores
in which one subject's split is graded on different trials at a time of the objective.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

import numpy as np

from fnirs_analyses.classify.model import NO_CLASS
from fnirs_analyses.classify.scoring import (
    OBJECTIVE_SECONDS,
    TrialScores,
    selection_objective,
    times_within,
)
from tools.experiments.splits import ALL_TRIALS

OVERALL = "overall"  # the pool of every model of a label scheme
# Development selection's tie-breaker: within this much of a pool's best objective (balanced
# accuracy, so 1 pp), the configuration with the smallest total delay is chosen.
DELAY_MARGIN = 0.01


@dataclass(frozen=True, slots=True, eq=False)
class ConfigurationScore:
    """A subject's score on one split under one configuration of a label scheme and a model.

    ``curves`` holds the trial-locked scores of each named set of test trials (``ALL_TRIALS``, and
    each test round on a split within a run).
    """

    subject: str
    split: str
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


@dataclass(frozen=True, slots=True)
class ScoredObjective:
    """One split's objective under one configuration: a ``ConfigurationScore`` reduced to what
    development selection reads, as ``objectives.csv`` holds it."""

    subject: str
    split: str
    scheme: str
    model: str
    configuration: str
    objective: float


@dataclass(frozen=True, slots=True)
class Objective:
    """A configuration's development objective.

    - ``mean``: over subjects, each first averaged over its splits.
    - ``by_subject``: each subject's average over its splits, in the order scored.
    """

    scheme: str
    model: str
    configuration: str
    mean: float
    by_subject: Mapping[str, float]


@dataclass(frozen=True, slots=True, eq=False)
class Choice:
    """What development selection chose in one pool of a label scheme.

    - ``pool``: a model, or ``OVERALL`` for every model of the scheme.
    - ``model``, ``configuration``: the chosen one.
    - ``objective_on_dev``: its mean development objective.
    - ``test``: its scores on the test splits, in the order scored; empty before the test.
    """

    scheme: str
    pool: str
    model: str
    configuration: str
    objective_on_dev: float
    test: tuple[ConfigurationScore, ...] = ()


def check_same_trials(
    scores: Sequence[ConfigurationScore], seconds: tuple[float, float] = OBJECTIVE_SECONDS
) -> None:
    """Raise ``ValueError`` unless, per label scheme, subject and split, every configuration is
    graded on the same trials at every time within ``seconds``, over all the test trials."""
    first: dict[tuple[str, str, str], tuple[str, np.ndarray, np.ndarray]] = {}
    for score in scores:
        curve = score.curves[ALL_TRIALS]
        counted = curve.predicted[:, times_within(curve, seconds)] != NO_CLASS
        seen = first.setdefault(
            (score.scheme, score.subject, score.split),
            (score.configuration, curve.onsets, counted),
        )
        if not (np.array_equal(seen[1], curve.onsets) and np.array_equal(seen[2], counted)):
            raise ValueError(
                f"{score.scheme} {score.subject} {score.split}: {seen[0]} and "
                f"{score.configuration} are graded on different trials within "
                f"{seconds[0]:g}–{seconds[1]:g} s, so comparing them isn't fair; check where "
                "calibration ends"
            )


def development_objectives(
    scores: Sequence[ConfigurationScore], seconds: tuple[float, float] = OBJECTIVE_SECONDS
) -> list[Objective]:
    """Return each configuration's development objective, in the order scored.

    Raise ``ValueError`` when configurations are graded on different trials
    (``check_same_trials``), when a configuration lacks a subject's split that another
    configuration of its scheme has (they would be compared on different data), when one is
    scored twice on a split, when a model is named ``OVERALL``, or when an objective is NaN.
    """
    check_same_trials(scores, seconds)
    return objectives_of(
        [
            ScoredObjective(
                score.subject,
                score.split,
                score.scheme,
                score.model,
                score.configuration,
                selection_objective(score.curves[ALL_TRIALS], seconds),
            )
            for score in scores
        ],
        seconds,
    )


def objectives_of(
    scored: Sequence[ScoredObjective], seconds: tuple[float, float] = OBJECTIVE_SECONDS
) -> list[Objective]:
    """Return each configuration's development objective from its splits' objectives, in the order
    given; ``seconds`` is what they were computed over, for the messages. A record's
    ``objectives.csv`` gives the same objectives as the scores it was written from.

    Raise ``ValueError`` as ``development_objectives`` does, but for the trials it can't check.
    """
    objectives = []
    for scheme in dict.fromkeys(item.scheme for item in scored):
        members = [item for item in scored if item.scheme == scheme]
        if OVERALL in {item.model for item in members}:
            raise ValueError(f"{scheme}: no model can be named {OVERALL!r}; it means all of them")
        pairs = list(dict.fromkeys((item.subject, item.split) for item in members))
        values: dict[tuple[str, str, str, str], float] = {}
        for item in members:
            key = (item.model, item.configuration, item.subject, item.split)
            if key in values:
                raise ValueError(f"{scheme} {' '.join(key)} is scored twice")
            values[key] = item.objective
        configurations = dict.fromkeys((item.model, item.configuration) for item in members)
        for model, configuration in configurations:
            by_subject: dict[str, list[float]] = {}
            for subject, split in pairs:
                value = values.get((model, configuration, subject, split))
                if value is None:
                    raise ValueError(
                        f"{scheme} {model} {configuration} has no score for {subject} {split}"
                    )
                if np.isnan(value):
                    raise ValueError(
                        f"{scheme} {model} {configuration}: {subject} {split} has a time within "
                        f"{seconds[0]:g}–{seconds[1]:g} s without a trial, so no objective"
                    )
                by_subject.setdefault(subject, []).append(value)
            means = {subject: float(np.mean(found)) for subject, found in by_subject.items()}
            mean = float(np.mean(list(means.values())))
            objectives.append(Objective(scheme, model, configuration, mean, means))
    return objectives


def choose(
    objectives: Sequence[Objective],
    delays: Mapping[tuple[str, str, str], float | None] | None = None,
    margin: float = DELAY_MARGIN,
) -> list[Choice]:
    """Return, per label scheme, the chosen configuration of each model in the order given, then
    the chosen one of all of them (``OVERALL``).

    Without ``delays``, the chosen one is the best. With them (each configuration's total delay in
    s by ``(scheme, model, configuration)``; None when it isn't known), the chosen one is the one
    with the smallest total delay among those within ``margin`` of the pool's best objective. One
    whose delay isn't known can't win on delay: it is chosen only when nothing within the margin
    has a known delay. Equal delays go to the better objective. A tie goes to the configuration
    first in order, the grid's first, so the result is the same every time.
    """
    choices = []
    for scheme in dict.fromkeys(objective.scheme for objective in objectives):
        members = [objective for objective in objectives if objective.scheme == scheme]
        pools = [
            (model, [objective for objective in members if objective.model == model])
            for model in dict.fromkeys(objective.model for objective in members)
        ]
        for pool, candidates in [*pools, (OVERALL, members)]:
            best = _chosen(candidates, delays, margin)
            choices.append(Choice(scheme, pool, best.model, best.configuration, best.mean))
    return choices


def total_delay_seconds(group_delay_seconds: float | None, window_seconds: float) -> float | None:
    """Return a configuration's total delay: its filter's group delay plus half its window, which a
    window mean lags by; None when the filter's delay isn't known (a linear detrend)."""
    return None if group_delay_seconds is None else group_delay_seconds + window_seconds / 2


def _chosen(
    candidates: Sequence[Objective],
    delays: Mapping[tuple[str, str, str], float | None] | None,
    margin: float,
) -> Objective:
    best = candidates[int(np.argmax([item.mean for item in candidates]))]
    if delays is None:
        return best
    close = [item for item in candidates if item.mean >= best.mean - margin]

    def key(item: Objective) -> tuple[float, float]:
        delay = delays[item.scheme, item.model, item.configuration]
        return (math.inf if delay is None else delay, -item.mean)

    return min(close, key=key)  # min keeps the first of equals, the grid's first


def with_test_scores(choices: Sequence[Choice], test: Sequence[ConfigurationScore]) -> list[Choice]:
    """Return the choices with their configurations' scores on ``test``; raise ``ValueError`` when
    a chosen configuration has none."""
    found = []
    for choice in choices:
        chosen = (choice.scheme, choice.model, choice.configuration)
        scores = tuple(
            score for score in test if (score.scheme, score.model, score.configuration) == chosen
        )
        if not scores:
            raise ValueError(f"{' '.join(chosen)}, chosen for {choice.pool}, has no test score")
        found.append(replace(choice, test=scores))
    return found


def development_selection(
    development: Sequence[ConfigurationScore],
    test: Sequence[ConfigurationScore] = (),
    seconds: tuple[float, float] = OBJECTIVE_SECONDS,
    delays: Mapping[tuple[str, str, str], float | None] | None = None,
) -> list[Choice]:
    """Return the choices made on ``development`` (``choose``, with ``delays`` for its
    tie-breaker), each with its scores on ``test``.

    ``test`` plays no part in the choice. Raise ``ValueError`` when a subject's split is in both,
    or for anything ``development_objectives`` refuses; the test scores must be graded on the
    same trials too (``check_same_trials``).
    """
    shared = {(score.subject, score.split) for score in development} & {
        (score.subject, score.split) for score in test
    }
    if shared:
        raise ValueError(
            f"Splits {sorted(shared)} are both development and test; choose on other data"
        )
    choices = choose(development_objectives(development, seconds), delays)
    if not test:
        return choices
    check_same_trials(test, seconds)
    return with_test_scores(choices, test)


def nested_selection(
    scores: Sequence[ConfigurationScore], seconds: tuple[float, float] = OBJECTIVE_SECONDS
) -> list[Selection]:
    """Return one selection per label scheme, model and target subject, in the order scored.

    A tie goes to the configuration scored first, so the grid's order decides and the result is
    the same every time. Raise ``ValueError`` with fewer than two subjects or more than one split
    for a subject, when a configuration lacks a subject (each would be compared on different
    subjects), when configurations are graded on different trials (``check_same_trials``), or
    when an objective is NaN.
    """
    check_same_trials(scores, seconds)
    splits: dict[tuple[str, str], set[str]] = {}
    for score in scores:
        splits.setdefault((score.scheme, score.subject), set()).add(score.split)
    for (scheme, subject), names in splits.items():
        if len(names) > 1:
            raise ValueError(
                f"{scheme} {subject} has splits {sorted(names)}; nested selection takes one per "
                "subject"
            )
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
