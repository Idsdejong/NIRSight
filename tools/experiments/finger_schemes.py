"""The finger schemes on finger-tapping-2025, read against their level before onset (step 3).

    uv run python -m tools.experiments.finger_schemes \\
        --out reports/experiments/data/finger-schemes-fixed-order --n-jobs 8

The sweep's chosen configuration (``CHOSEN``) on the test split, train run 1 → score run 2, for
L2b, L3b and L3, with balanced class weights
(``reports/experiments/finger-schemes-fixed-order.md``).
Every run taps the fingers in one order, so these scores are an order-confounded upper bound:
each curve is read as its rise over its own level before onset (t = −5 to −1 s).

- Each scheme's configuration is the chosen grid point built on that scheme's classes
  (``scheme_configuration``); a guard checks that only the classes differ from L1's.
- The sweep's logistic regression has no class weights, so every scheme is fitted with
  ``balanced_logistic_regression``. L1 runs twice: unweighted, which must reproduce the sweep's
  ``selected.csv`` exactly or nothing is written, and balanced, to show what the weights change.

Writes ``settings.json``, ``subjects.csv``, ``curves-schemes.csv``, ``comparisons.csv``,
``recall-L3.csv``, ``confusion-L3b.csv`` and ``numbers.tex`` (through ``paper_numbers``), and
prints the record's tables.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
from joblib import Parallel, delayed

from fnirs_analyses.classify.model import NO_CLASS
from fnirs_analyses.classify.scoring import (
    TRIAL_TIMES_SECONDS,
    TrialScores,
    score_trials,
    selection_objective,
    times_within,
)
from tools.datasets.finger_tapping import L1, L2B, L3, L3B, LabelScheme
from tools.experiments.grid import Grid
from tools.experiments.offline_regimes import (
    SWEEP_TEST,
    configuration_and_splits,
    sweep_curves,
    write_csv,
)
from tools.experiments.paper_numbers import NamedNumber, write_numbers
from tools.experiments.results import tree_state
from tools.experiments.signal_cache import SignalCache
from tools.experiments.splits import ALL_TRIALS, Split
from tools.experiments.subject_statistics import Summary, holm, summarize, wilcoxon_test
from tools.experiments.sweep import Configuration, predict_causal
from tools.experiments.sweep_dataset import DATASETS, grids
from tools.training.training import balanced_logistic_regression, logistic_regression

REPO_ROOT = Path(__file__).resolve().parents[2]

# EDIT THESE CONSTANTS
DATASET = DATASETS["finger-tapping-2025"]
CHOSEN = "047b7c4010"  # the sweep's overall choice, a logistic regression
SEED = 0  # the sweep's
BALANCED, NONE = "balanced", "none"  # class weights
SCHEMES = (L2B, L3B, L3)  # tested, each family Holm-corrected over these
# What is fitted, in order: L1 unweighted must reproduce the sweep; the rest are balanced.
RUNS: tuple[tuple[str, str], ...] = (
    (L1.name, NONE),
    (L1.name, BALANCED),
    (L2B.name, BALANCED),
    (L3B.name, BALANCED),
    (L3.name, BALANCED),
)
SCHEMES_BY_NAME = {scheme.name: scheme for scheme in (L1, *SCHEMES)}
CURVE_TIMES = np.arange(-5.0, 11.0)  # what is reported
OBJECTIVE_SECONDS = (1.0, 10.0)
BEFORE_SECONDS = (-5.0, -1.0)  # the level before onset
PEAK_SECONDS = (0.0, 10.0)  # where the group's mean curve peaks, as in early_rise
AT = {"at_3s": 3.0, "at_6s": 6.0}
RECALL_SCHEME, CONFUSION_SCHEME = L3, L3B
ALL, GOOD = "all", "good"
SUBJECTS_FILE = "subjects.csv"
CURVES_FILE = "curves-schemes.csv"  # curves.csv is git-ignored
COMPARISONS_FILE = "comparisons.csv"
RECALL_FILE = f"recall-{RECALL_SCHEME.name}.csv"
CONFUSION_FILE = f"confusion-{CONFUSION_SCHEME.name}.csv"
# (quantity, test, what it is tested against): None for no test, "chance" or 0.0
QUANTITIES: tuple[tuple[str, str, str | float | None], ...] = (
    ("objective", "a", "chance"),
    ("before_onset", "b", "chance"),
    ("rise", "c", 0.0),
    ("at_3s", "", None),
    ("at_6s", "", None),
)
WEIGHTS_DIFFERENCE = f"{BALANCED} minus {NONE}"


# --- Configurations ---------------------------------------------------------------------------


def scheme_configuration(
    chosen: Configuration, grid: Grid, scheme: LabelScheme, weights: str
) -> Configuration:
    """Return ``chosen``'s grid point built on ``scheme``'s classes, from ``grid`` (L1's), with
    the class weights ``weights``.

    Raise ``ValueError`` unless the result differs from ``chosen`` in its classes and estimator
    alone: its id, parameters and the rest of its setup are the sweep's.
    """
    rest = grid.rest if grid.rest in scheme.classes.names else None
    own = Grid(
        scheme.name,
        replace(grid.setup, classes=scheme.classes),
        grid.axes,
        grid.base,
        grid.models,
        grid.n_pairs,
        rest,
    )
    (model,) = [item for item in own.models if item.name == chosen.model]
    found = own.configuration(model, chosen.values)
    if found.id != chosen.id or found.parameters != chosen.parameters:
        raise ValueError(f"{scheme.name}: the point gives {found.name}, not {chosen.id}")
    if replace(found.setup, classes=chosen.setup.classes) != chosen.setup:
        raise ValueError(f"{scheme.name}: the setup differs from {chosen.name}'s beyond classes")
    if found.factory is not logistic_regression or found.inner_grid:
        raise ValueError(f"{chosen.name} isn't the sweep's plain logistic regression")
    if weights == BALANCED:
        return replace(found, factory=balanced_logistic_regression)
    if weights != NONE:
        raise ValueError(f"Unknown class weights {weights!r}; use {BALANCED} or {NONE}")
    return found


def configurations_and_splits() -> tuple[dict[tuple[str, str], Configuration], list[Split], float]:
    """Return the configuration of each of ``RUNS`` by (scheme, weights), the sweep's test splits
    and its grid's longest window."""
    chosen, splits, longest = configuration_and_splits()
    if chosen.id != CHOSEN or chosen.scheme != L1.name:
        raise ValueError(f"The sweep's choice is {chosen.name}, not {CHOSEN}")
    (grid,) = [item for item in grids(DATASET) if item.scheme == L1.name]
    found = {
        (scheme, weights): scheme_configuration(chosen, grid, SCHEMES_BY_NAME[scheme], weights)
        for scheme, weights in RUNS
    }
    return found, splits, longest


# --- One subject ------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class SubjectResult:
    """One subject's curve per (scheme, weights), on ``TRIAL_TIMES_SECONDS``."""

    subject: str
    curves: Mapping[tuple[str, str], TrialScores]


def score_subject(
    split: Split, configurations: Mapping[tuple[str, str], Configuration]
) -> SubjectResult:
    """Return one subject's curves: each configuration trained on run 1, every window of run 2
    scored, as the sweep does."""
    signals = SignalCache()
    curves = {}
    for key, configuration in configurations.items():
        output = predict_causal(split, configuration, signals, SEED)
        curves[key] = score_trials(
            output.predictions,
            configuration.setup.classes,
            split.test_trials[ALL_TRIALS],
            TRIAL_TIMES_SECONDS,
            within_trial=False,
        )
    return SubjectResult(split.subject, curves)


def check_reproduces(
    results: Sequence[SubjectResult], wanted: Mapping[tuple[str, float], float]
) -> int:
    """Raise ``ValueError`` unless L1 unweighted equals ``wanted``, the sweep's test curve, at
    every subject and t, with none missing; return how many values were compared."""
    found = {
        (result.subject, float(t)): float(value)
        for result in results
        for t, value in zip(
            result.curves[L1.name, NONE].times_seconds,
            result.curves[L1.name, NONE].balanced_accuracy,
            strict=True,
        )
    }
    if set(found) != set(wanted):
        raise ValueError(f"L1 unweighted has {len(found)} values, the sweep {len(wanted)}")
    differ = [
        key
        for key, value in found.items()
        if not (value == wanted[key] or (np.isnan(value) and np.isnan(wanted[key])))
    ]
    if differ:
        raise ValueError(f"{len(differ)} L1 values differ from the sweep's, e.g. {differ[0]}")
    return len(found)


# --- Metrics ----------------------------------------------------------------------------------


def metrics(curve: TrialScores) -> dict[str, float]:
    """Return a curve's metrics: the mean over 1–10 s, the level before onset (the mean over
    −5 to −1 s), the rise (their difference) and the values at 3 and 6 s."""
    objective = selection_objective(curve, OBJECTIVE_SECONDS)
    before = selection_objective(curve, BEFORE_SECONDS)
    found = {"objective": objective, "before_onset": before, "rise": objective - before}
    for name, t in AT.items():
        found[name] = float(curve.balanced_accuracy[_index(curve, t)])
    return found


def recall_over(curve: TrialScores, seconds: tuple[float, float]) -> np.ndarray:
    """Return each class's recall averaged over the curve's times within ``seconds``, ``(c,)``."""
    return curve.recall[times_within(curve, seconds)].mean(axis=0)


def confusion_over(curve: TrialScores, seconds: tuple[float, float]) -> np.ndarray:
    """Return the ``(c, c)`` confusion over the times within ``seconds``, rows true: for each true
    class, the share of its scored (trial, t) cells predicted as each class. Each row sums to 1;
    a class without a scored cell is a row of NaN."""
    n_classes = curve.recall.shape[1]
    predicted = curve.predicted[:, times_within(curve, seconds)]
    found = np.full((n_classes, n_classes), np.nan)
    for true in range(n_classes):
        cells = predicted[curve.expected == true]
        cells = cells[cells != NO_CLASS]
        if cells.size:
            found[true] = np.bincount(cells, minlength=n_classes)[:n_classes] / cells.size
    return found


def _index(curve: TrialScores, t: float) -> int:
    return int(np.flatnonzero(np.isclose(curve.times_seconds, t))[0])


# --- Tables -----------------------------------------------------------------------------------


def _included(subject: str, good: set[str]) -> str:
    return "yes" if subject in good else "no"


def subject_rows(results: Sequence[SubjectResult], good: set[str]) -> list[dict[str, object]]:
    """Return a row per subject and (scheme, weights): its trials, metrics, and the mean over
    1–10 s and the level before onset minus chance."""
    rows = []
    for result in results:
        for scheme, weights in result.curves:
            curve = result.curves[scheme, weights]
            values = metrics(curve)
            rows.append(
                {
                    "subject": result.subject,
                    "included": _included(result.subject, good),
                    "scheme": scheme,
                    "weights": weights,
                    "chance": curve.chance,
                    "trials": len(curve.onsets),
                    **values,
                    "objective_minus_chance": values["objective"] - curve.chance,
                    "before_onset_minus_chance": values["before_onset"] - curve.chance,
                }
            )
    return rows


def curve_rows(results: Sequence[SubjectResult], good: set[str]) -> list[dict[str, object]]:
    """Return a row per subject, (scheme, weights) and reported t."""
    rows = []
    for result in results:
        for (scheme, weights), curve in result.curves.items():
            for t in CURVE_TIMES:
                index = _index(curve, float(t))
                rows.append(
                    {
                        "subject": result.subject,
                        "included": _included(result.subject, good),
                        "scheme": scheme,
                        "weights": weights,
                        "t_seconds": float(t),
                        "balanced_accuracy": float(curve.balanced_accuracy[index]),
                        "trials": int(curve.n_trials[index]),
                    }
                )
    return rows


def recall_rows(results: Sequence[SubjectResult], good: set[str]) -> list[dict[str, object]]:
    """Return a row per subject and class of ``RECALL_SCHEME``: its recall averaged over 1–10 s."""
    names = RECALL_SCHEME.classes.names
    rows = []
    for result in results:
        recall = recall_over(result.curves[RECALL_SCHEME.name, BALANCED], OBJECTIVE_SECONDS)
        for name, value in zip(names, recall, strict=True):
            rows.append(
                {
                    "subject": result.subject,
                    "included": _included(result.subject, good),
                    "class": name,
                    "recall": float(value),
                }
            )
    return rows


def confusion_rows(results: Sequence[SubjectResult], good: set[str]) -> list[dict[str, object]]:
    """Return a row per subject and (true, predicted) class of ``CONFUSION_SCHEME``: the share of
    the true class's cells over 1–10 s predicted as the other."""
    names = CONFUSION_SCHEME.classes.names
    rows = []
    for result in results:
        matrix = confusion_over(result.curves[CONFUSION_SCHEME.name, BALANCED], OBJECTIVE_SECONDS)
        for true, row in zip(names, matrix, strict=True):
            for predicted, value in zip(names, row, strict=True):
                rows.append(
                    {
                        "subject": result.subject,
                        "included": _included(result.subject, good),
                        "true": true,
                        "predicted": predicted,
                        "proportion": float(value),
                    }
                )
    return rows


def group_rows(rows: Sequence[Mapping[str, object]], group: str) -> list[Mapping[str, object]]:
    """Return the rows of a group: every subject, or the included ones."""
    return [row for row in rows if group == ALL or row["included"] == "yes"]


def _of(
    rows: Sequence[Mapping[str, object]], scheme: str, weights: str
) -> list[Mapping[str, object]]:
    return [row for row in rows if row["scheme"] == scheme and row["weights"] == weights]


def peak(
    curves: Sequence[Mapping[str, object]], scheme: str, weights: str
) -> tuple[float, list[float]]:
    """Return the time at which the mean curve of ``curves`` peaks within ``PEAK_SECONDS`` (the
    first, on a tie) and the subjects' values there."""
    picked = _of(curves, scheme, weights)
    times = [t for t in CURVE_TIMES if PEAK_SECONDS[0] <= t <= PEAK_SECONDS[1]]
    at = {
        float(t): [float(r["balanced_accuracy"]) for r in picked if r["t_seconds"] == float(t)]
        for t in times
    }
    best = max(at, key=lambda t: (np.mean(at[t]), -t))
    return best, at[best]


def comparison_rows(
    subjects: Sequence[Mapping[str, object]], curves: Sequence[Mapping[str, object]]
) -> list[dict[str, object]]:
    """Return per group and (scheme, weights) each quantity's summary, with tests (a)–(c) for
    the 22 on ``SCHEMES``, each Holm-corrected over them; the peak of the mean curve; and L1's
    balanced minus unweighted mean over 1–10 s."""
    rows: list[dict[str, object]] = []
    for group in (ALL, GOOD):
        picked = group_rows(subjects, group)
        picked_curves = group_rows(curves, group)
        families: dict[str, dict[str, float]] = {}
        for scheme, weights in RUNS:
            own = _of(picked, scheme, weights)
            chance = SCHEMES_BY_NAME[scheme].chance
            tested = group == ALL and scheme in {item.name for item in SCHEMES}
            for quantity, test, against in QUANTITIES:
                values = np.array([float(r[quantity]) for r in own])
                summary = summarize(values)
                row: dict[str, object] = {
                    "group": group,
                    "scheme": scheme,
                    "weights": weights,
                    "quantity": quantity,
                    "chance": chance,
                    "n": summary.n,
                    "mean": summary.mean,
                    "sd": summary.sd,
                    "ci_low": summary.ci_low,
                    "ci_high": summary.ci_high,
                    "t_seconds": "",
                    "test": "",
                    "against": "",
                    "p": "",
                    "p_holm": "",
                }
                if tested and against is not None:
                    reference = chance if against == "chance" else float(against)
                    p = wilcoxon_test(values - reference).p_value
                    row.update(test=test, against=reference, p=p)
                    families.setdefault(test, {})[scheme] = p
                rows.append(row)
            t, values = peak(picked_curves, scheme, weights)
            summary = summarize(values)
            rows.append(
                {
                    "group": group,
                    "scheme": scheme,
                    "weights": weights,
                    "quantity": "peak",
                    "chance": chance,
                    "n": summary.n,
                    "mean": summary.mean,
                    "sd": summary.sd,
                    "ci_low": summary.ci_low,
                    "ci_high": summary.ci_high,
                    "t_seconds": t,
                    "test": "",
                    "against": "",
                    "p": "",
                    "p_holm": "",
                }
            )
        for test, family in families.items():
            adjusted = holm(family)
            for row in rows:
                if row["group"] == group and row["test"] == test:
                    row["p_holm"] = adjusted[str(row["scheme"])]
        balanced = {
            str(r["subject"]): float(r["objective"]) for r in _of(picked, L1.name, BALANCED)
        }
        unweighted = {str(r["subject"]): float(r["objective"]) for r in _of(picked, L1.name, NONE)}
        differences = np.array([balanced[s] - unweighted[s] for s in balanced])
        summary = summarize(differences)
        rows.append(
            {
                "group": group,
                "scheme": L1.name,
                "weights": WEIGHTS_DIFFERENCE,
                "quantity": "objective",
                "chance": 0.0,
                "n": summary.n,
                "mean": summary.mean,
                "sd": summary.sd,
                "ci_low": summary.ci_low,
                "ci_high": summary.ci_high,
                "t_seconds": "",
                "test": "paired" if group == ALL else "",
                "against": 0.0 if group == ALL else "",
                "p": wilcoxon_test(differences).p_value if group == ALL else "",
                "p_holm": "",
            }
        )
    return rows


# --- Numbers ----------------------------------------------------------------------------------

SCHEME_WORDS = {"L1": "LOne", "L2b": "LTwoB", "L3b": "LThreeB", "L3": "LThree"}
GROUP_WORDS = {ALL: "All", GOOD: "Good"}
QUANTITY_WORDS = {
    "objective": "Objective",
    "before_onset": "BeforeOnset",
    "rise": "Rise",
    "at_3s": "AtThree",
    "at_6s": "AtSix",
    "peak": "Peak",
}
CLASS_WORDS = {
    "rest": "Rest",
    "thumb": "Thumb",
    "index_middle": "IndexMiddle",
    "ring_little": "RingLittle",
}
WEIGHT_WORDS = {BALANCED: "", NONE: "Unweighted", WEIGHTS_DIFFERENCE: "WeightsGain"}


def numbers() -> list[NamedNumber]:
    """Return F2's finger-panel numbers: per scheme and group each quantity's mean and CI, with
    p and Holm's p for the 22's tests, the peak's time, L1 unweighted and the weights' change,
    L3's recall and L3b's confusion."""
    found = []
    tested = {scheme.name for scheme in SCHEMES}
    quantities = [*(quantity for quantity, _, _ in QUANTITIES), "peak"]
    for group, group_word in GROUP_WORDS.items():
        for scheme, weights in RUNS:
            for quantity in quantities:
                stem = (
                    f"fingers{SCHEME_WORDS[scheme]}{WEIGHT_WORDS[weights]}{group_word}"
                    f"{QUANTITY_WORDS[quantity]}"
                )
                where = {"group": group, "scheme": scheme, "weights": weights, "quantity": quantity}
                for column, word in (("mean", "Mean"), ("ci_low", "CiLow"), ("ci_high", "CiHigh")):
                    found.append(NamedNumber(f"{stem}{word}", COMPARISONS_FILE, where, column))
                if quantity == "peak":
                    found.append(
                        NamedNumber(
                            f"{stem}Time", COMPARISONS_FILE, where, "t_seconds", number_format=".0f"
                        )
                    )
                testable = [
                    item for item in QUANTITIES if item[0] == quantity and item[2] is not None
                ]
                if group == ALL and scheme in tested and testable:
                    for column, word in (("p", "P"), ("p_holm", "HolmP")):
                        found.append(NamedNumber(f"{stem}{word}", COMPARISONS_FILE, where, column))
        stem = f"fingersLOneWeightsGain{group_word}Objective"
        where = {
            "group": group,
            "scheme": L1.name,
            "weights": WEIGHTS_DIFFERENCE,
            "quantity": "objective",
        }
        for column, word in (("mean", "Mean"), ("ci_low", "CiLow"), ("ci_high", "CiHigh")):
            found.append(NamedNumber(f"{stem}{word}", COMPARISONS_FILE, where, column))
        if group == ALL:
            found.append(NamedNumber(f"{stem}P", COMPARISONS_FILE, where, "p"))
        subset = {} if group == ALL else {"included": "yes"}
        for name in RECALL_SCHEME.classes.names:
            stem = f"fingersLThreeRecall{CLASS_WORDS[name]}{group_word}"
            for statistic, word in (("mean", "Mean"), ("ci_low", "CiLow"), ("ci_high", "CiHigh")):
                found.append(
                    NamedNumber(
                        f"{stem}{word}", RECALL_FILE, {**subset, "class": name}, "recall", statistic
                    )
                )
        for true in CONFUSION_SCHEME.classes.names:
            for predicted in CONFUSION_SCHEME.classes.names:
                found.append(
                    NamedNumber(
                        f"fingersLThreeBConfusion{CLASS_WORDS[true]}As{CLASS_WORDS[predicted]}"
                        f"{group_word}",
                        CONFUSION_FILE,
                        {**subset, "true": true, "predicted": predicted},
                        "proportion",
                    )
                )
    return found


# --- The record's tables ----------------------------------------------------------------------


def report(
    comparisons: Sequence[Mapping[str, object]],
    curves: Sequence[Mapping[str, object]],
    recall: Sequence[Mapping[str, object]],
    confusion: Sequence[Mapping[str, object]],
) -> str:
    """Return the record's tables as Markdown."""
    by_key = {(r["group"], r["scheme"], r["weights"], r["quantity"]): r for r in comparisons}
    lines = []
    columns = ("before_onset", "objective", "rise", "at_3s", "at_6s")
    for group in (ALL, GOOD):
        lines += [
            f"Mean (t-based 95 % CI), {group}:",
            "",
            "| Scheme | Weights | Chance | Before onset (−5 to −1 s) | Mean over 1–10 s | Rise | "
            "t = 3 s | t = 6 s | Peak (time) |",
            "|---|---|---:|---|---|---|---|---|---|",
        ]
        for scheme, weights in RUNS:
            cells = [_ci(by_key[group, scheme, weights, name]) for name in columns]
            top = by_key[group, scheme, weights, "peak"]
            lines.append(
                f"| {scheme} | {weights} | {SCHEMES_BY_NAME[scheme].chance:.3f} | "
                + " | ".join(cells)
                + f" | {_ci(top)} ({float(top['t_seconds']):g} s) |"
            )
        lines.append("")
    lines += [
        "Tests, the 22: two-sided Wilcoxon signed-rank, each test Holm-corrected over L2b, L3b "
        "and L3:",
        "",
        "| Scheme | (a) mean over 1–10 s vs chance | (b) before onset vs chance | (c) rise vs 0 |",
        "|---|---|---|---|",
    ]
    for scheme in SCHEMES:
        cells = []
        for quantity, _, _ in QUANTITIES[:3]:
            row = by_key[ALL, scheme.name, BALANCED, quantity]
            cells.append(f"p = {float(row['p']):.2g}, Holm {float(row['p_holm']):.2g}")
        lines.append(f"| {scheme.name} | " + " | ".join(cells) + " |")
    weights_row = by_key[ALL, L1.name, WEIGHTS_DIFFERENCE, "objective"]
    lines += [
        "",
        f"L1 balanced minus unweighted, mean over 1–10 s, the 22: {_ci(weights_row, signed=True)}, "
        f"Wilcoxon p = {float(weights_row['p']):.2g}",
        "",
    ]
    shown = (-5.0, -3.0, -1.0, 0.0, 1.0, 3.0, 5.0, 7.0, 10.0)
    for group in (ALL, GOOD):
        picked = group_rows(curves, group)
        lines += [
            f"Mean balanced accuracy, {group}:",
            "",
            "| Scheme | Weights | " + " | ".join(f"{t:g} s" for t in shown) + " |",
            "|---|---|" + "---:|" * len(shown),
        ]
        for scheme, weights in RUNS:
            own = _of(picked, scheme, weights)
            means = [
                np.mean([float(r["balanced_accuracy"]) for r in own if r["t_seconds"] == t])
                for t in shown
            ]
            lines.append(
                f"| {scheme} | {weights} | " + " | ".join(f"{m:.3f}" for m in means) + " |"
            )
        lines.append("")
    names = RECALL_SCHEME.classes.names
    lines += [
        f"{RECALL_SCHEME.name} recall per class, averaged over 1–10 s, mean (t-based 95 % CI):",
        "",
        "| Group | " + " | ".join(names) + " |",
        "|---|" + "---|" * len(names),
    ]
    for group in (ALL, GOOD):
        picked = group_rows(recall, group)
        cells = [
            _ci_of(summarize([float(r["recall"]) for r in picked if r["class"] == name]))
            for name in names
        ]
        lines.append(f"| {group} | " + " | ".join(cells) + " |")
    names = CONFUSION_SCHEME.classes.names
    for group in (ALL, GOOD):
        picked = group_rows(confusion, group)
        lines += [
            "",
            f"{CONFUSION_SCHEME.name} confusion over 1–10 s, rows true, mean share over subjects, "
            f"{group}:",
            "",
            "| True \\ predicted | " + " | ".join(names) + " |",
            "|---|" + "---:|" * len(names),
        ]
        for true in names:
            cells = [
                np.mean(
                    [
                        float(r["proportion"])
                        for r in picked
                        if r["true"] == true and r["predicted"] == predicted
                    ]
                )
                for predicted in names
            ]
            lines.append(f"| {true} | " + " | ".join(f"{c:.3f}" for c in cells) + " |")
    return "\n".join(lines)


def _ci(row: Mapping[str, object], *, signed: bool = False) -> str:
    sign = "+" if signed else ""
    return (
        f"{float(row['mean']):{sign}.3f} ({float(row['ci_low']):{sign}.3f} to "
        f"{float(row['ci_high']):{sign}.3f})"
    )


def _ci_of(summary: Summary) -> str:
    return f"{summary.mean:.3f} ({summary.ci_low:.3f} to {summary.ci_high:.3f})"


# --- Main -------------------------------------------------------------------------------------


def main(arguments: Sequence[str] | None = None) -> int:
    """Score the schemes; write the record's files if L1 unweighted reproduces the sweep."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--n-jobs", type=int, default=4)
    options = parser.parse_args(arguments)
    out = options.out
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"{out} isn't empty; a record is never overwritten")
    state = tree_state(REPO_ROOT)  # before the run: what it writes must not count
    configurations, splits, longest = configurations_and_splits()
    print(f"{DATASET.name}: {len(configurations)} fits, {len(splits)} subjects", flush=True)
    results = Parallel(n_jobs=options.n_jobs, verbose=5)(
        delayed(score_subject)(split, configurations) for split in splits
    )
    compared = check_reproduces(
        results, sweep_curves(SWEEP_TEST / "selected.csv", configurations[L1.name, NONE])
    )
    print(f"L1 unweighted equals the sweep's selected.csv: {compared} values", flush=True)
    good = set(DATASET.included or ())
    subjects = subject_rows(results, good)
    curves = curve_rows(results, good)
    recall = recall_rows(results, good)
    confusion = confusion_rows(results, good)
    comparisons = comparison_rows(subjects, curves)
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / SUBJECTS_FILE, subjects)
    write_csv(out / CURVES_FILE, curves)
    write_csv(out / COMPARISONS_FILE, comparisons)
    write_csv(out / RECALL_FILE, recall)
    write_csv(out / CONFUSION_FILE, confusion)
    settings = {
        "dataset": DATASET.name,
        "configuration": CHOSEN,
        "values": dict(configurations[L1.name, NONE].values),
        "runs": [
            {
                "scheme": scheme,
                "weights": weights,
                "name": configuration.name,
                "classes": list(configuration.setup.classes.names),
                "estimator": configuration.factory.__name__,
            }
            for (scheme, weights), configuration in configurations.items()
        ],
        "split": "train run 1, score run 2 (the sweep's test)",
        "scoring": "every window (within_trial=False), t = -5 to 10 s in 1 s steps",
        "objective_seconds": list(OBJECTIVE_SECONDS),
        "before_onset_seconds": list(BEFORE_SECONDS),
        "peak_seconds": list(PEAK_SECONDS),
        "first_trial_offset_seconds": longest - 0.5,
        "seed": SEED,
        "subjects": [split.subject for split in splits],
        "good": sorted(good),
        "trials": {
            r.subject: {f"{s} {w}": len(c.onsets) for (s, w), c in r.curves.items()}
            for r in results
        },
        "l1_unweighted_equals_sweep_values": compared,
        "sweep_record": SWEEP_TEST.relative_to(REPO_ROOT).as_posix(),
        "commit": state.commit,
        "dirty": state.dirty,
    }
    (out / "settings.json").write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    write_numbers(out / "numbers.tex", out, numbers())
    print(report(comparisons, curves, recall, confusion))
    print(f"Written to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
