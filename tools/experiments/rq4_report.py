"""RQ4's sweep record: its tables and the paper's numbers, from the units' committed folders.

    PYTHONUTF8=1 uv run python -m tools.experiments.rq4_sweep numbers

Reads ``reports/experiments/data/rq4-sweep/<unit>/`` (``rq4_sweep collect``), prints the record's
tables as Markdown and writes into the record's folder:

- ``open-subjects.csv``: per open-access pool (each model's choice and the overall one) and
  subject, the development objective (the mean of its two splits; the 16 with three runs only),
  the test objective and curve quantities, the difference from the overall choice on the test and
  the selection optimism (development minus test).
- ``curve.csv``: the overall choice's mean test curve, for all 22 and the six with good signal,
  with its peak over 0–10 s marked.
- ``comparisons.csv``: paired, over subjects: each model's choice minus the overall choice (Holm
  over the models, within each group) and the overall choice's selection optimism.
- ``choices.csv``: every chosen configuration's settings: the open-access choices and each own
  recording's choice per graded run, with its filter's group delay at 0.1 Hz and its window.
- ``nested.csv``: each own recording's nested result, its CI from the bootstrap over trials as
  the own records draw it, and the plain leave-one-run-out spread (descriptive only).
- ``resolution.csv``: the input factorial's pairs that differ only in resolution: per second minus
  whole window (Fig. 4b).
- ``counts.csv``: configurations per unit, scored and failed.
- ``numbers.tex``: the paper's ``\\sweep…`` numbers.

Configuration ids are shared across models, so a configuration is always (model, id).
"""

from __future__ import annotations

import csv
import json
import math
from collections.abc import Mapping, Sequence
from pathlib import Path

import numpy as np

from fnirs_analyses.classify.model import Classes
from fnirs_analyses.classify.scoring import OBJECTIVE_SECONDS
from tools.experiments.own_recording_schemes import (
    DRAWS,
    Pooled,
    bootstrap_curves,
    bootstrap_indices,
    pooled_scores,
)
from tools.experiments.paper_numbers import NamedNumber, read_rows, write_numbers
from tools.experiments.selection import OVERALL
from tools.experiments.subject_statistics import (
    bootstrap_interval,
    holm,
    summarize,
    wilcoxon_test,
)
from tools.experiments.sweep_dataset import DATASETS

REPO_ROOT = Path(__file__).resolve().parents[2]
RECORD = REPO_ROOT / "reports" / "experiments" / "data" / "rq4-sweep"
OPEN_DEVELOP, OPEN_TEST = "open-develop", "open-test"
OWN_BALANCED, OWN_FIXED = "own-balanced", "own-fixed"
OWN_UNITS = (OWN_BALANCED, OWN_FIXED)
UNITS = (OPEN_DEVELOP, OPEN_TEST, *OWN_UNITS)
GOOD_SIGNAL = DATASETS["finger-tapping-2025"].included or ()
SEED = 0  # the bootstraps', as the records' own
ALL, GOOD = "all", "good"
BEFORE_SECONDS = (-5.0, -1.0)  # the level before onset, as the own records
PEAK_SECONDS = (0.0, 10.0)
AT = {"at_0s": 0.0, "at_3s": 3.0, "at_6s": 6.0}
FACTORIAL = "factorial"
PER_SECOND, WHOLE_WINDOW = "second", "window"
PAIRED = ("model", "window_seconds", "features", "kept", "common_average")
SETTINGS = (
    "filter",
    "low_pass_hz",
    "high_pass",
    "order",
    "method",
    "common_average",
    "cbsi",
    "quality",
    "window_seconds",
    "resolution",
    "features",
    "measures",
    "kept",
    "spatial_pca",
    "delay_seconds",
    "training_windows",
    "setting",
)
SUBJECTS_FILE = "open-subjects.csv"
CURVE_FILE = "curve.csv"
COMPARISONS_FILE = "comparisons.csv"
CHOICES_FILE = "choices.csv"
NESTED_FILE = "nested.csv"
RESOLUTION_FILE = "resolution.csv"
COUNTS_FILE = "counts.csv"
NUMBERS_FILE = "numbers.tex"
OPTIMISM = "optimism"
MODEL_WORDS = {
    "lda": "Lda",
    "logistic": "Logistic",
    "svm": "Svm",
    "xgboost": "Xgboost",
    "rbf_svm": "RbfSvm",
}
UNIT_WORDS = {OPEN_TEST: "Open", OWN_BALANCED: "Balanced", OWN_FIXED: "Fixed"}
QUANTITY_WORDS = {
    "objective": "Objective",
    "before_onset": "BeforeOnset",
    "at_0s": "AtZero",
    "at_3s": "AtThree",
    "at_6s": "AtSix",
}


# --- Reading ----------------------------------------------------------------------------------


def time_columns(row: Mapping[str, str]) -> dict[str, float]:
    """Return a row's curve columns (``t-5`` … ``t+10``) by name, with their times."""
    return {name: float(name[1:]) for name in row if name[:1] == "t" and name[1:2] in ("+", "-")}


def curve_of(row: Mapping[str, str]) -> tuple[np.ndarray, np.ndarray]:
    """Return a row's times and balanced accuracies."""
    columns = time_columns(row)
    return np.array(list(columns.values())), np.array([float(row[name]) for name in columns])


def within(times: np.ndarray, seconds: tuple[float, float]) -> np.ndarray:
    return (times >= seconds[0]) & (times <= seconds[1])


def curve_quantities(times: np.ndarray, values: np.ndarray) -> dict[str, float]:
    """Return the objective (mean over 1–10 s), the level before onset (−5 to −1 s) and the values
    at 0, 3 and 6 s of a curve."""
    found = {
        "objective": float(values[within(times, OBJECTIVE_SECONDS)].mean()),
        "before_onset": float(values[within(times, BEFORE_SECONDS)].mean()),
    }
    for name, t in AT.items():
        found[name] = float(values[np.isclose(times, t)][0])
    return found


def number(text: str) -> float:
    """Return a CSV cell as a number; NaN when empty."""
    return float(text) if text not in ("", "nan") else math.nan


def configuration_values(folder: Path) -> dict[tuple[str, str], dict[str, str]]:
    """Return a unit's ``configurations.csv`` rows by (model, id)."""
    return {
        (row["model"], row["configuration"]): row
        for row in read_rows(folder / "configurations.csv")
    }


def group_delays(folder: Path) -> dict[tuple[str, str], float | None]:
    """Return each configuration's filter group delay at 0.1 Hz by (model, id), from the unit's
    ``settings.json``; None when it isn't known (a linear detrend)."""
    settings = json.loads((folder / "settings.json").read_text(encoding="utf-8"))
    return {
        (item["model"], item["id"]): item["group_delay_seconds"]
        for item in settings["configurations"]
    }


# --- Open access ------------------------------------------------------------------------------


def development_objectives(
    rows: Sequence[Mapping[str, str]],
) -> dict[tuple[str, str], dict[str, float]]:
    """Return each configuration's development objective per subject, the mean of its splits, from
    ``objectives.csv``'s rows: {(model, id): {subject: objective}}."""
    found: dict[tuple[str, str], dict[str, list[float]]] = {}
    for row in rows:
        key = (row["model"], row["configuration"])
        found.setdefault(key, {}).setdefault(row["subject"], []).append(number(row["objective"]))
    return {
        key: {subject: float(np.mean(values)) for subject, values in subjects.items()}
        for key, subjects in found.items()
    }


def subject_rows(
    selected: Sequence[Mapping[str, str]],
    development: Mapping[tuple[str, str], Mapping[str, float]],
    good: Sequence[str],
) -> list[dict[str, object]]:
    """Return a row per pool and subject of the test (``selected.csv``): its development and test
    objectives, the test curve's quantities, the difference from the overall choice and the
    optimism. Raise ``ValueError`` when a pool's development objective isn't its subjects' mean."""
    overall = {
        row["subject"]: float(row["objective"]) for row in selected if row["pool"] == OVERALL
    }
    found = []
    for row in selected:
        key = (row["model"], row["configuration"])
        dev = development[key]
        if not math.isclose(float(np.mean(list(dev.values()))), float(row["objective_on_dev"])):
            raise ValueError(f"{key}: the development objectives don't give the committed choice's")
        test = float(row["objective"])
        times, values = curve_of(row)
        if not math.isclose(curve_quantities(times, values)["objective"], test):
            raise ValueError(f"{key} {row['subject']}: the curve doesn't give the objective")
        subject = row["subject"]
        on_dev = dev.get(subject)
        found.append(
            {
                "pool": row["pool"],
                "model": row["model"],
                "configuration": row["configuration"],
                "subject": subject,
                "good": "yes" if subject in good else "no",
                "develop": "yes" if on_dev is not None else "no",
                "dev_objective": on_dev if on_dev is not None else "",
                **{
                    f"test_{name}": value for name, value in curve_quantities(times, values).items()
                },
                "minus_overall": test - overall[subject],
                OPTIMISM: on_dev - test if on_dev is not None else "",
            }
        )
    return found


def curve_rows(
    selected: Sequence[Mapping[str, str]], good: Sequence[str]
) -> list[dict[str, object]]:
    """Return the overall choice's mean test curve per group, each time's mean and t-based CI over
    subjects, its peak over 0–10 s marked (the first on a tie)."""
    rows = [row for row in selected if row["pool"] == OVERALL]
    found = []
    for group, members in ((ALL, rows), (GOOD, [row for row in rows if row["subject"] in good])):
        times = curve_of(members[0])[0]
        curves = np.array([curve_of(row)[1] for row in members])
        means = curves.mean(axis=0)
        inside = np.flatnonzero(within(times, PEAK_SECONDS))
        peak = inside[int(np.argmax(means[inside]))]
        for index, t in enumerate(times):
            summary = summarize(curves[:, index])
            found.append(
                {
                    "group": group,
                    "n": len(members),
                    "t_seconds": float(t),
                    "mean": summary.mean,
                    "ci_low": summary.ci_low,
                    "ci_high": summary.ci_high,
                    "peak": "yes" if index == peak else "no",
                }
            )
    return found


def paired_row(comparison: str, group: str, differences: np.ndarray) -> dict[str, object]:
    summary = summarize(differences)
    interval = bootstrap_interval(differences, SEED)
    return {
        "comparison": comparison,
        "group": group,
        "n": len(differences),
        "mean": summary.mean,
        "ci_low": summary.ci_low,
        "ci_high": summary.ci_high,
        "bootstrap_low": interval.low,
        "bootstrap_high": interval.high,
        "p": wilcoxon_test(differences).p_value,
        "positive": int((differences > 0).sum()),
    }


def comparison_rows(subjects: Sequence[Mapping[str, object]]) -> list[dict[str, object]]:
    """Return the paired comparisons: per group, each model's choice minus the overall choice on
    the test (Holm over the models, the overall choice's own model left out), and the overall
    choice's selection optimism over the development subjects (one test, no correction)."""
    overall_model = next(row["model"] for row in subjects if row["pool"] == OVERALL)
    pools = [
        p
        for p in dict.fromkeys(row["pool"] for row in subjects)
        if p not in (OVERALL, overall_model)
    ]
    found = []
    for group in (ALL, GOOD):
        members = [row for row in subjects if group == ALL or row["good"] == "yes"]
        family = []
        for pool in pools:
            differences = np.array(
                [float(row["minus_overall"]) for row in members if row["pool"] == pool]
            )
            family.append(paired_row(f"{pool} minus {OVERALL}", group, differences))
        adjusted = holm({row["comparison"]: row["p"] for row in family})
        for row in family:
            row["p_holm"] = adjusted[row["comparison"]]
        found += family
    optimism = np.array(
        [
            float(row[OPTIMISM])
            for row in subjects
            if row["pool"] == OVERALL and row["develop"] == "yes"
        ]
    )
    found.append({**paired_row(OPTIMISM, ALL, optimism), "p_holm": ""})
    return found


# --- Choices ----------------------------------------------------------------------------------


def choice_row(
    unit: str,
    graded_run: str,
    pool: str,
    key: tuple[str, str],
    values: Mapping[tuple[str, str], Mapping[str, str]],
    delays: Mapping[tuple[str, str], float | None],
    chosen_on: float,
    graded: float,
) -> dict[str, object]:
    configuration = values[key]
    delay = delays[key]
    return {
        "unit": unit,
        "graded_run": graded_run,
        "pool": pool,
        "model": key[0],
        "configuration": key[1],
        **{axis: configuration[axis] for axis in SETTINGS},
        "group_delay_seconds": "" if delay is None else delay,
        "objective_chosen_on": chosen_on,
        "objective_graded": graded,
    }


def choices_rows(record: Path, subjects: Sequence[Mapping[str, object]]) -> list[dict[str, object]]:
    """Return every choice's settings: the open-access pools (chosen on development, graded on the
    test's 22) and each own recording's overall choice per graded run (chosen on the inner folds,
    graded on that run)."""
    found = []
    develop = record / OPEN_DEVELOP
    values, delays = configuration_values(develop), group_delays(develop)
    for row in read_rows(develop / "chosen.csv"):
        test = [float(item["test_objective"]) for item in subjects if item["pool"] == row["pool"]]
        key = (row["model"], row["configuration"])
        found.append(
            choice_row(
                OPEN_DEVELOP,
                "",
                row["pool"],
                key,
                values,
                delays,
                float(row["objective_on_dev"]),
                float(np.mean(test)),
            )
        )
    for unit in OWN_UNITS:
        folder = record / unit
        values, delays = configuration_values(folder), group_delays(folder)
        for row in read_rows(folder / "nested-choices.csv"):
            if row["pool"] != OVERALL:
                continue
            key = (row["model"], row["configuration"])
            found.append(
                choice_row(
                    unit,
                    row["graded_run"],
                    OVERALL,
                    key,
                    values,
                    delays,
                    float(row["inner_objective"]),
                    float(row["graded_run_objective"]),
                )
            )
    return found


# --- Own recordings ---------------------------------------------------------------------------


def nested_row(unit: str, folder: Path) -> dict[str, object]:
    """Return the own recording's nested result: its objective and level before onset with the
    bootstrap over trials (each class's trials resampled, ``DRAWS`` draws, seed 0, as the own
    records), its folds and trials, and the plain leave-one-run-out spread (descriptive).

    Raise ``ValueError`` when the trials don't give the collected nested objective.
    """
    settings = json.loads((folder / "settings.json").read_text(encoding="utf-8"))
    classes = Classes(
        tuple(
            (item["name"], tuple(item["labels"]))
            for item in settings["configurations"][0]["classes"]
        )
    )
    trials = read_rows(folder / "nested-trials.csv")
    columns = time_columns(trials[0])
    times = np.array(list(columns.values()))
    predicted = np.array([[int(row[name]) for name in columns] for row in trials], dtype=np.int64)
    expected = np.array([int(row["expected"]) for row in trials], dtype=np.int64)
    runs = np.array([int(row["graded_run"]) for row in trials])
    onsets = np.array([float(row["onset"]) for row in trials])
    pooled = Pooled(
        classes, predicted, expected, runs, onsets, ("",) * len(trials), ("",) * len(trials)
    )
    curve = pooled_scores(predicted, expected, onsets, len(classes)).balanced_accuracy
    observed = curve_quantities(times, curve)
    if not math.isclose(observed["objective"], settings["nested"]["objective"]):
        raise ValueError(f"{unit}: the nested trials don't give the collected objective")
    draws = bootstrap_curves(pooled, bootstrap_indices(expected, len(classes), SEED))
    objective = draws[:, within(times, OBJECTIVE_SECONDS)].mean(axis=1)
    before = draws[:, within(times, BEFORE_SECONDS)].mean(axis=1)
    plain = np.array([number(row["objective"]) for row in read_rows(folder / "configurations.csv")])
    plain = plain[np.isfinite(plain)]
    return {
        "unit": unit,
        "folds": len(set(runs.tolist())),
        "trials": len(trials),
        "objective": observed["objective"],
        "objective_ci_low": float(np.nanpercentile(objective, 2.5)),
        "objective_ci_high": float(np.nanpercentile(objective, 97.5)),
        "before_onset": observed["before_onset"],
        "before_onset_ci_low": float(np.nanpercentile(before, 2.5)),
        "before_onset_ci_high": float(np.nanpercentile(before, 97.5)),
        "draws": DRAWS,
        "folds_with_unknown_filter_delay": settings["nested"]["folds_with_window_delay_only"],
        "plain_configurations": len(plain),
        "plain_min": float(plain.min()),
        "plain_median": float(np.median(plain)),
        "plain_max": float(plain.max()),
    }


# --- Input factorial and counts ---------------------------------------------------------------


def resolution_rows(unit: str, rows: Sequence[Mapping[str, str]]) -> list[dict[str, object]]:
    """Return the input factorial's pairs that differ only in resolution, per second minus whole
    window; pairs with a failed side are left out. A 1 s window has one resolution, no pair."""
    pairs: dict[tuple[str, ...], dict[str, float]] = {}
    for row in rows:
        objective = number(row["objective"])
        if row["block"] != FACTORIAL or math.isnan(objective):
            continue
        pairs.setdefault(tuple(row[axis] for axis in PAIRED), {})[row["resolution"]] = objective
    found = []
    for key, objectives in pairs.items():
        if PER_SECOND in objectives and WHOLE_WINDOW in objectives:
            difference = objectives[PER_SECOND] - objectives[WHOLE_WINDOW]
            found.append(
                {
                    "unit": unit,
                    **dict(zip(PAIRED, key, strict=True)),
                    PER_SECOND: objectives[PER_SECOND],
                    WHOLE_WINDOW: objectives[WHOLE_WINDOW],
                    "difference": difference,
                    "positive": int(difference > 0),
                }
            )
    return found


def count_row(unit: str, folder: Path) -> dict[str, object]:
    """Return the unit's configurations, how many per model, how many failed and how many have an
    objective."""
    rows = read_rows(folder / "configurations.csv")
    failed = {row["configuration"] for row in read_rows(folder / "failures.csv")}
    models = {row["model"] for row in rows}
    scored = sum(1 for row in rows if not math.isnan(number(row["objective"])))
    if scored != len(rows) - len(failed):
        raise ValueError(f"{unit}: {len(failed)} failed but {len(rows) - scored} have no objective")
    return {
        "unit": unit,
        "configurations": len(rows),
        "models": len(models),
        "per_model": len(rows) // len(models),
        "factorial": sum(1 for row in rows if row["block"] == FACTORIAL),
        "failed": len(failed),
        "scored": scored,
    }


# --- The record -------------------------------------------------------------------------------


def write_record(
    record: Path = RECORD, out: Path | None = None
) -> dict[str, list[dict[str, object]]]:
    """Write the record's derived files and ``numbers.tex`` into ``out`` (the record's folder by
    default); return the tables by file name."""
    out = record if out is None else out
    selected = read_rows(record / OPEN_TEST / "selected.csv")
    development = development_objectives(read_rows(record / OPEN_DEVELOP / "objectives.csv"))
    subjects = subject_rows(selected, development, GOOD_SIGNAL)
    tables: dict[str, list[dict[str, object]]] = {
        SUBJECTS_FILE: subjects,
        CURVE_FILE: curve_rows(selected, GOOD_SIGNAL),
        COMPARISONS_FILE: comparison_rows(subjects),
        CHOICES_FILE: choices_rows(record, subjects),
        NESTED_FILE: [nested_row(unit, record / unit) for unit in OWN_UNITS],
        RESOLUTION_FILE: [
            row
            for unit in UNIT_WORDS
            for row in resolution_rows(unit, read_rows(record / unit / "configurations.csv"))
        ],
        COUNTS_FILE: [count_row(unit, record / unit) for unit in UNITS],
    }
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in tables.items():
        write_csv(out / name, rows)
    write_numbers(out / NUMBERS_FILE, out, numbers(tables))
    return tables


def numbers(tables: Mapping[str, Sequence[Mapping[str, object]]]) -> list[NamedNumber]:
    """Return the paper's numbers, prefix ``sweep``."""
    found = [
        NamedNumber(
            f"sweepConfigurations{word}",
            COUNTS_FILE,
            {"unit": OPEN_TEST},
            column,
            number_format=".0f",
        )
        for word, column in (
            ("", "configurations"),
            ("PerModel", "per_model"),
            ("Failed", "failed"),
            ("Scored", "scored"),
        )
    ]
    found += open_numbers(tables)
    found += choice_numbers()
    found += nested_numbers()
    found += resolution_numbers()
    return found


def _stats(
    name: str, file: str, where: Mapping[str, str], column: str, number_format: str = ".3f"
) -> list[NamedNumber]:
    """Return the mean and t-based CI of ``column`` over the rows ``where``."""
    return [
        NamedNumber(f"{name}{word}", file, where, column, statistic, number_format)
        for word, statistic in (("Mean", "mean"), ("CiLow", "ci_low"), ("CiHigh", "ci_high"))
    ]


def open_numbers(tables: Mapping[str, Sequence[Mapping[str, object]]]) -> list[NamedNumber]:
    found = []
    groups = {"All": {}, "Good": {"good": "yes"}}
    for group_word, where in groups.items():
        chosen = {"pool": OVERALL, **where}
        for quantity, word in QUANTITY_WORDS.items():
            found += _stats(
                f"sweepChosen{group_word}{word}", SUBJECTS_FILE, chosen, f"test_{quantity}"
            )
        found.append(
            NamedNumber(
                f"sweepChosen{group_word}Subjects",
                SUBJECTS_FILE,
                chosen,
                "test_objective",
                "count",
                ".0f",
            )
        )
        peak = {"group": group_word.lower(), "peak": "yes"}
        found += [
            NamedNumber(f"sweepChosen{group_word}PeakMean", CURVE_FILE, peak, "mean"),
            NamedNumber(f"sweepChosen{group_word}PeakCiLow", CURVE_FILE, peak, "ci_low"),
            NamedNumber(f"sweepChosen{group_word}PeakCiHigh", CURVE_FILE, peak, "ci_high"),
            NamedNumber(
                f"sweepChosen{group_word}PeakTime",
                CURVE_FILE,
                peak,
                "t_seconds",
                number_format=".0f",
            ),
        ]
    found += _stats(
        "sweepChosenDevObjective",
        SUBJECTS_FILE,
        {"pool": OVERALL, "develop": "yes"},
        "dev_objective",
    )
    comparisons = {row["comparison"] for row in tables[COMPARISONS_FILE]}
    for model, word in MODEL_WORDS.items():
        found.append(
            NamedNumber(
                f"sweepModel{word}DevObjectiveMean",
                SUBJECTS_FILE,
                {"pool": model, "develop": "yes"},
                "dev_objective",
            )
        )
        for group_word, where in groups.items():
            found += _stats(
                f"sweepModel{word}{group_word}Objective",
                SUBJECTS_FILE,
                {"pool": model, **where},
                "test_objective",
            )
            comparison = f"{model} minus {OVERALL}"
            if comparison not in comparisons:
                continue
            where_ = {"comparison": comparison, "group": group_word.lower()}
            for column, column_word, number_format in (
                ("mean", "Mean", ".4f"),
                ("ci_low", "CiLow", ".4f"),
                ("ci_high", "CiHigh", ".4f"),
                ("p", "P", ".3f"),
                ("p_holm", "HolmP", ".3f"),
            ):
                found.append(
                    NamedNumber(
                        f"sweepModel{word}MinusChosen{group_word}{column_word}",
                        COMPARISONS_FILE,
                        where_,
                        column,
                        number_format=number_format,
                    )
                )
    optimism = {"comparison": OPTIMISM}
    for column, word, number_format in (
        ("mean", "Mean", ".4f"),
        ("ci_low", "CiLow", ".4f"),
        ("ci_high", "CiHigh", ".4f"),
        ("bootstrap_low", "BootstrapLow", ".4f"),
        ("bootstrap_high", "BootstrapHigh", ".4f"),
        ("p", "P", ".3f"),
        ("n", "Subjects", ".0f"),
        ("positive", "Positive", ".0f"),
    ):
        found.append(
            NamedNumber(
                f"sweepSelectionOptimismObjective{word}",
                COMPARISONS_FILE,
                optimism,
                column,
                number_format=number_format,
            )
        )
    on_both = {"pool": OVERALL, "develop": "yes"}
    found.append(
        NamedNumber("sweepSelectionDevObjectiveMean", SUBJECTS_FILE, on_both, "dev_objective")
    )
    found.append(
        NamedNumber("sweepSelectionTestObjectiveMean", SUBJECTS_FILE, on_both, "test_objective")
    )
    return found


def choice_numbers() -> list[NamedNumber]:
    """Return the overall open-access choice's settings: its band, order, window (one feature
    value per second of it) and its filter's group delay at 0.1 Hz."""
    where = {"unit": OPEN_DEVELOP, "pool": OVERALL}
    return [
        NamedNumber(f"sweepChosen{word}", CHOICES_FILE, where, column, number_format=number_format)
        for word, column, number_format in (
            ("HighPass", "high_pass", ".2f"),
            ("LowPass", "low_pass_hz", ".1f"),
            ("Order", "order", ".0f"),
            ("Window", "window_seconds", ".0f"),
            ("FilterDelay", "group_delay_seconds", ".1f"),
        )
    ]


def nested_numbers() -> list[NamedNumber]:
    found = []
    for unit in OWN_UNITS:
        word = UNIT_WORDS[unit]
        where = {"unit": unit}
        for quantity, quantity_word in (
            ("objective", "Objective"),
            ("before_onset", "BeforeOnset"),
        ):
            for suffix, column_word in (("", "Mean"), ("_ci_low", "CiLow"), ("_ci_high", "CiHigh")):
                found.append(
                    NamedNumber(
                        f"sweep{word}Nested{quantity_word}{column_word}",
                        NESTED_FILE,
                        where,
                        f"{quantity}{suffix}",
                    )
                )
        for column, column_word, number_format in (
            ("folds", "Folds", ".0f"),
            ("trials", "Trials", ".0f"),
            ("folds_with_unknown_filter_delay", "FoldsUnknownDelay", ".0f"),
            ("plain_median", "PlainMedian", ".3f"),
            ("plain_max", "PlainMax", ".3f"),
        ):
            found.append(
                NamedNumber(
                    f"sweep{word}{column_word}",
                    NESTED_FILE,
                    where,
                    column,
                    number_format=number_format,
                )
            )
    return found


def resolution_numbers() -> list[NamedNumber]:
    """Return per dataset the mean of per second minus whole window over the factorial's pairs,
    its share of pairs above 0 and its mean at the shortest and longest windows that have both."""
    found = []
    for unit, word in UNIT_WORDS.items():
        where = {"unit": unit}
        found += [
            NamedNumber(
                f"sweepResolution{word}Mean",
                RESOLUTION_FILE,
                where,
                "difference",
                number_format=".4f",
            ),
            NamedNumber(
                f"sweepResolution{word}Positive",
                RESOLUTION_FILE,
                where,
                "positive",
                number_format=".2f",
            ),
            NamedNumber(
                f"sweepResolution{word}AtTwo",
                RESOLUTION_FILE,
                {**where, "window_seconds": "2.0"},
                "difference",
                number_format=".4f",
            ),
            NamedNumber(
                f"sweepResolution{word}AtTen",
                RESOLUTION_FILE,
                {**where, "window_seconds": "10.0"},
                "difference",
                number_format=".4f",
            ),
        ]
    return found


def write_csv(path: Path, rows: Sequence[Mapping[str, object]]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


# --- Tables for the record --------------------------------------------------------------------


def _mean_ci(values: Sequence[float]) -> str:
    summary = summarize(values)
    return f"{summary.mean:.3f} ({summary.ci_low:.3f}–{summary.ci_high:.3f})"


def _signed(value: float) -> str:
    return f"{value:+.3f}".replace("-", "−")


def markdown(tables: Mapping[str, Sequence[Mapping[str, object]]]) -> str:
    """Return the record's tables as Markdown."""
    subjects = tables[SUBJECTS_FILE]
    lines = [
        "Open access, each pool's choice: development (the 16) and test (the 22, the six); mean "
        "over 1–10 s (t-based 95 % CI):\n",
        "| Pool | Model | Configuration | Dev, 16 | Test, 22 | Test, 6 |",
        "|---|---|---|---|---|---|",
    ]
    for pool in dict.fromkeys(row["pool"] for row in subjects):
        rows = [row for row in subjects if row["pool"] == pool]
        dev = [float(row["dev_objective"]) for row in rows if row["develop"] == "yes"]
        test = [float(row["test_objective"]) for row in rows]
        good = [float(row["test_objective"]) for row in rows if row["good"] == "yes"]
        lines.append(
            f"| {pool} | {rows[0]['model']} | `{rows[0]['configuration']}` | {_mean_ci(dev)} | "
            f"{_mean_ci(test)} | {_mean_ci(good)} |"
        )
    lines += [
        "",
        "Paired, on the test's mean over 1–10 s; Wilcoxon two-sided, Holm over the four models "
        "within each group; the optimism is development minus test for the 16, one test:\n",
        "| Comparison | Group | n | Mean | t 95 % CI | Bootstrap 95 % CI | p | p (Holm) |",
        "|---|---|---:|---:|---|---|---:|---:|",
    ]
    for row in tables[COMPARISONS_FILE]:
        holm_p = f"{row['p_holm']:.3f}" if row["p_holm"] != "" else "–"
        lines.append(
            f"| {row['comparison']} | {row['group']} | {row['n']} | {_signed(row['mean'])} | "
            f"{_signed(row['ci_low'])} to {_signed(row['ci_high'])} | "
            f"{_signed(row['bootstrap_low'])} to {_signed(row['bootstrap_high'])} | "
            f"{row['p']:.3f} | {holm_p} |"
        )
    curve = tables[CURVE_FILE]
    lines += [
        "",
        "The overall choice's mean test curve (t-based 95 % CI); peak over 0–10 s in bold:\n",
        "| t (s) | All 22 | Good 6 |",
        "|---:|---|---|",
    ]
    for t in dict.fromkeys(row["t_seconds"] for row in curve):
        cells = []
        for group in (ALL, GOOD):
            (row,) = [r for r in curve if r["group"] == group and r["t_seconds"] == t]
            text = f"{row['mean']:.3f} ({row['ci_low']:.3f}–{row['ci_high']:.3f})"
            cells.append(f"**{text}**" if row["peak"] == "yes" else text)
        lines.append(f"| {t:g} | {cells[0]} | {cells[1]} |")
    lines += [
        "",
        "Every choice's settings; the filter's group delay at 0.1 Hz (none known for a detrend); "
        "chosen on: development (open access) or the inner folds (own); graded: the test's 22 or "
        "the graded run:\n",
        "| Unit | Run | Pool | Model | Configuration | Filter | Band (Hz) | Order | CAR | CBSI | "
        "Quality | W (s) | Resolution | Features | Measures | Kept | PCA | D (s) | Training "
        "windows | Setting | Filter delay (s) | Chosen on | Graded |",
        "|---|---:|---|---|---|---|---|---:|---|---|---|---:|---|---|---|---|---:|---:|---|---|---:|---:|---:|",
    ]
    for row in tables[CHOICES_FILE]:
        band = (
            f"{row['high_pass']}–{row['low_pass_hz']}"
            if row["high_pass"] and row["low_pass_hz"]
            else "–"
        )
        delay = row["group_delay_seconds"]
        lines.append(
            f"| {row['unit']} | {row['graded_run'] or '–'} | {row['pool']} | {row['model']} | "
            f"`{row['configuration']}` | {row['filter']} | {band} | {row['order'] or '–'} | "
            f"{row['common_average']} | {row['cbsi']} | {row['quality']} | "
            f"{float(row['window_seconds']):.0f} | {row['resolution']} | {row['features']} | "
            f"{row['measures']} | {row['kept']} | {row['spatial_pca']} | "
            f"{float(row['delay_seconds']):.0f} | {row['training_windows']} | {row['setting']} | "
            f"{'unknown' if delay == '' else f'{delay:.2f}'} | {row['objective_chosen_on']:.3f} | "
            f"{row['objective_graded']:.3f} |"
        )
    lines += [
        "",
        "Own recordings, nested leave-one-run-out: the graded runs pooled; 95 % CIs from the "
        "bootstrap over trials. The plain leave-one-run-out spread is descriptive only:\n",
        "| Unit | Folds | Trials | Objective (CI) | Before onset (CI) | Plain min, median, max |",
        "|---|---:|---:|---|---|---|",
    ]
    for row in tables[NESTED_FILE]:
        lines.append(
            f"| {row['unit']} | {row['folds']} | {row['trials']} | {row['objective']:.3f} "
            f"({row['objective_ci_low']:.3f}–{row['objective_ci_high']:.3f}) | "
            f"{row['before_onset']:.3f} ({row['before_onset_ci_low']:.3f}–"
            f"{row['before_onset_ci_high']:.3f}) | {row['plain_min']:.3f}, "
            f"{row['plain_median']:.3f}, {row['plain_max']:.3f} |"
        )
    resolution = tables[RESOLUTION_FILE]
    windows = sorted({float(row["window_seconds"]) for row in resolution})
    lines += [
        "",
        "Input factorial: per second minus whole window, mean over the pairs that differ only in "
        "resolution (5 models × 6 feature sets × 3 counts kept × 2 references = 180 per window); "
        "share of pairs above 0 in brackets:\n",
        "| W (s) | " + " | ".join(UNIT_WORDS) + " |",
        "|---:|" + "---|" * len(UNIT_WORDS),
    ]
    for window in [*windows, None]:
        cells = []
        for unit in UNIT_WORDS:
            rows = [
                row
                for row in resolution
                if row["unit"] == unit
                and (window is None or float(row["window_seconds"]) == window)
            ]
            difference = np.mean([row["difference"] for row in rows])
            share = np.mean([row["positive"] for row in rows])
            cells.append(f"{_signed(difference)} ({share:.2f})")
        label = "all" if window is None else f"{window:.0f}"
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    lines += [
        "",
        "| Unit | Configurations | Per model | Factorial | Failed | Scored |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for row in tables[COUNTS_FILE]:
        lines.append(
            f"| {row['unit']} | {row['configurations']} | {row['per_model']} | "
            f"{row['factorial']} | {row['failed']} | {row['scored']} |"
        )
    return "\n".join(lines)
