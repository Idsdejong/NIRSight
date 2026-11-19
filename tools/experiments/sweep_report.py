"""The sweep record's tables and numbers, from its development and test folders.

    uv run python -m tools.experiments.sweep_report \\
        --record reports/experiments/data/rq4-sweep-finger-tapping

Reads ``<record>/develop`` and, once it exists, ``<record>/test`` (the launcher's folders), prints
the record's tables as Markdown, and writes into ``<record>``:

- ``axes.csv``: development, each model's one-factor-at-a-time points: the axis, its value and
  the mean development objective. Which axes moved the objective is read from here.
- With the test: ``summary.csv`` (each chosen configuration and the default, for all subjects and
  the included ones: the objective and the values at 3 and 6 s), ``comparisons.csv`` (paired:
  the overall choice minus the default; each model's choice minus the overall choice, Holm within
  each group), ``curve.csv`` (the mean curve of the overall choice and the default) and
  ``specification.csv`` (every configuration's mean test and development objective and its total
  delay, F3a), and ``numbers.tex`` for the paper.
- Post hoc, with the test: ``selection-optimism.csv`` (per development subject and pool, each
  chosen configuration and its default on development and on the test, the gains and the
  optimism, the development gain minus the test gain) and ``signal-quality.csv`` (the test
  objective of the overall choice and the default, per subject, in the included group or the
  other). For the overall pool the default is the program's, for each model's pool that model's
  first configuration. The values at 3 and 6 s are the overall pool's only and need the
  development curves of ``sweep_develop_curves`` (``develop-curves-two``) and ``curves.csv``.

The default is the program's: the first configuration of the first model (LDA). Its test
objective comes from ``objectives.csv``; its values at 3 and 6 s and its curve need ``curves.csv``,
which git doesn't keep, so they are left out when it is missing.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path

import numpy as np

from tools.experiments.grid import AXES, SETTING
from tools.experiments.paper_numbers import NamedNumber, read_rows, write_numbers
from tools.experiments.results import (
    CURVES_FILE,
    SELECTED_FILE,
    SETTINGS_FILE,
    read_chosen,
    read_objectives,
)
from tools.experiments.subject_statistics import (
    bootstrap_interval,
    holm,
    mann_whitney_test,
    paired_comparison,
    summarize,
    wilcoxon_test,
)
from tools.experiments.sweep_dataset import DATASETS, grids
from tools.experiments.sweep_develop_curves import CURVES_TWO_FILE, OUT_FOLDER

DEVELOP_FOLDER = "develop"
TEST_FOLDER = "test"
OVERALL = "overall"
DEFAULT = "default"
ALL = "all"
INCLUDED = "included"
OTHER = "other"
SELECTION_FILE = "selection-optimism.csv"
QUALITY_FILE = "signal-quality.csv"
QUANTITIES = {
    "chosen_dev": "Chosen, development",
    "default_dev": "Default, development",
    "dev_gain": "Development gain",
    "chosen_test": "Chosen, test",
    "default_test": "Default, test",
    "test_gain": "Test gain",
    "optimism": "Optimism",
}
METRICS = {"objective": None, "t3": 3.0, "t6": 6.0}
METRIC_WORDS = {"objective": "Objective", "t3": "AtThree", "t6": "AtSix"}  # LaTeX: letters only
CURVE_SECONDS = np.arange(-5.0, 11.0)
SEED = 0
ROUND = "all"
SHOWN = (*AXES, SETTING)


def main(arguments: Sequence[str] | None = None) -> int:
    """Print the record's tables and write its derived files."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--record", type=Path, required=True)
    parsed = parser.parse_args(arguments)
    record = parsed.record
    develop = record / DEVELOP_FOLDER
    settings = json.loads((develop / SETTINGS_FILE).read_text(encoding="utf-8"))
    configurations = {(item["model"], item["id"]): item for item in settings["configurations"]}
    models = list(dict.fromkeys(model for model, _ in configurations))
    defaults = {model: next(i for m, i in configurations if m == model) for model in models}
    default = (models[0], defaults[models[0]])
    dev = per_configuration(develop)
    chosen = read_chosen(develop)

    print("## Development\n")
    print(chosen_table(chosen, configurations, dev, defaults))
    print()
    print(spread_table(models, dev, defaults))
    print()
    axes = axis_rows(settings["dataset"], configurations, dev)
    write_csv(record / "axes.csv", axes)
    print(axes_table(axes, models))

    test = record / TEST_FOLDER
    if not (test / SETTINGS_FILE).exists():
        return 0
    test_settings = json.loads((test / SETTINGS_FILE).read_text(encoding="utf-8"))
    included = list(test_settings["constants"]["inclusion"]["included"])
    tested = per_configuration(test)
    subjects = sorted({subject for values in tested.values() for subject in values})
    groups = {ALL: subjects, INCLUDED: included}
    curves = selected_curves(test / SELECTED_FILE)
    default_curves = configuration_curves(test / CURVES_FILE, *default)
    pools = {item.pool: (item.model, item.configuration) for item in chosen}

    summary = summary_rows(pools, default, tested, curves, default_curves, groups)
    comparisons = comparison_rows(pools, default, tested, groups)
    curve = curve_rows(curves[OVERALL], default_curves, groups)
    specification = specification_rows(configurations, dev, tested, groups)
    write_csv(record / "summary.csv", summary)
    write_csv(record / "comparisons.csv", comparisons)
    write_csv(record / "curve.csv", curve)
    write_csv(record / "specification.csv", specification)
    dev_curves = develop_curves(record / OUT_FOLDER / CURVES_TWO_FILE, dev)
    selection = selection_rows(
        pools, default, defaults, dev, tested, settings["subjects"], dev_curves, curves,
        default_curves,
    )  # fmt: skip
    quality = quality_rows(pools[OVERALL], default, tested, subjects, included)
    write_csv(record / SELECTION_FILE, selection)
    write_csv(record / QUALITY_FILE, quality)
    write_numbers(
        record / "numbers.tex", record, numbers(comparisons) + post_hoc_numbers(selection)
    )

    print("\n## Test\n")
    print(summary_table(summary))
    print()
    print(comparison_table(comparisons))
    print()
    print(curve_table(curve))
    print()
    print(specification_text(specification))

    print("\n## Post hoc\n")
    print(selection_table(selection))
    print()
    print(optimism_text(selection))
    print()
    print(model_optimism_table(selection))
    print()
    print(quality_table(quality))
    return 0


def per_configuration(folder: Path) -> dict[tuple[str, str], dict[str, float]]:
    """Return each configuration's objective per subject, averaged over the subject's splits."""
    found: dict[tuple[str, str], dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for row in read_objectives(folder):
        found[row.model, row.configuration][row.subject].append(row.objective)
    return {
        key: {subject: float(np.mean(values)) for subject, values in subjects.items()}
        for key, subjects in found.items()
    }


def mean_of(values: Mapping[str, float], subjects: Sequence[str] | None = None) -> float:
    """Return the mean over ``subjects`` (all of them when None)."""
    chosen = values if subjects is None else {s: values[s] for s in subjects}
    return float(np.mean(list(chosen.values())))


def describe(item: Mapping[str, object]) -> str:
    """Return a configuration's values as one line."""
    values = item["values"]
    return ", ".join(f"{axis} {values.get(axis)}" for axis in SHOWN)


def total_delay(item: Mapping[str, object]) -> tuple[float, bool]:
    """Return the filter's group delay at 0.1 Hz plus half the window, and whether the group delay
    is known (a linear detrend's isn't, and then only W/2 is counted)."""
    group = item["group_delay_seconds"]
    half = float(item["values"]["window_seconds"]) / 2
    return (half if group is None else float(group) + half), group is not None


def chosen_table(chosen, configurations, dev, defaults) -> str:
    lines = [
        "| Pool | Model | Configuration | Dev objective | Model's default | Total delay (s) | Values |",
        "|---|---|---|---:|---:|---:|---|",
    ]
    for item in chosen:
        record = configurations[item.model, item.configuration]
        delay, known = total_delay(record)
        default = mean_of(dev[item.model, defaults[item.model]])
        lines.append(
            f"| {item.pool} | {item.model} | `{item.configuration}` | {item.objective_on_dev:.3f} | "
            f"{default:.3f} | {delay:.1f}{'' if known else ' (W/2 only)'} | {describe(record)} |"
        )
    return "\n".join(lines)


def spread_table(models, dev, defaults) -> str:
    lines = [
        "| Model | Configurations | Min | Median | Max | Default | Default's rank |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for model in models:
        means = {key: mean_of(values) for key, values in dev.items() if key[0] == model}
        ordered = sorted(means.values(), reverse=True)
        default = means[model, defaults[model]]
        lines.append(
            f"| {model} | {len(means)} | {min(ordered):.3f} | {np.median(ordered):.3f} | "
            f"{max(ordered):.3f} | {default:.3f} | {ordered.index(default) + 1} |"
        )
    return "\n".join(lines)


def axis_rows(dataset, configurations, dev) -> list[dict[str, object]]:
    """Return each model's one-factor-at-a-time points with their development objective."""
    (grid,) = grids(DATASETS[dataset])
    rows = []
    for model in grid.models:
        base = grid.normalise(model, grid.base_of(model))
        base_id = grid.configuration(model, base).id
        for axis in SHOWN:
            values = (
                list(model.settings) if axis == SETTING else list(grid.axes[axis])
            )
            for value in values:
                point = grid.normalise(model, {**base, axis: value})
                if point is None:
                    continue
                identifier = grid.configuration(model, point).id
                if (model.name, identifier) not in configurations:
                    raise ValueError(f"{model.name} {identifier} isn't in the record's grid")
                rows.append(
                    {
                        "model": model.name,
                        "axis": axis,
                        "value": value,
                        "configuration": identifier,
                        "is_default": identifier == base_id,
                        "dev_objective": mean_of(dev[model.name, identifier]),
                    }
                )
    return rows


def axes_table(rows, models) -> str:
    """Return, per axis and model, the range of the objective over the axis's values and the best
    value."""
    found: dict[tuple[str, str], list[dict[str, object]]] = defaultdict(list)
    for row in rows:
        found[row["axis"], row["model"]].append(row)
    lines = [
        "Range of the development objective over each axis's values, the others at the model's "
        "default (best value):\n",
        "| Axis | " + " | ".join(models) + " |",
        "|---|" + "---:|" * len(models),
    ]
    for axis in SHOWN:
        cells = []
        for model in models:
            items = found.get((axis, model), [])
            if len(items) < 2:
                cells.append("–")
                continue
            best = max(items, key=lambda row: row["dev_objective"])
            spread = best["dev_objective"] - min(row["dev_objective"] for row in items)
            cells.append(f"{spread:.3f} ({best['value']})")
        lines.append(f"| {axis} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def selected_curves(path: Path) -> dict[str, dict[str, dict[float, float]]]:
    """Return each pool's curve per subject from ``selected.csv``: {pool: {subject: {t: BA}}}."""
    found: dict[str, dict[str, dict[float, float]]] = defaultdict(lambda: defaultdict(dict))
    for row in read_rows(path):
        if row["round"] == ROUND:
            found[row["pool"]][row["subject"]][float(row["t_seconds"])] = float(
                row["balanced_accuracy"]
            )
    return found


def configuration_curves(path: Path, model: str, configuration: str):
    """Return one configuration's curve per subject from ``curves.csv``; None without the file."""
    if not path.is_file():
        return None
    found: dict[str, dict[float, float]] = defaultdict(dict)
    with open(path, newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            if (
                row["model"] == model
                and row["configuration"] == configuration
                and row["round"] == ROUND
            ):
                found[row["subject"]][float(row["t_seconds"])] = float(row["balanced_accuracy"])
    return found


def summary_rows(pools, default, tested, curves, default_curves, groups):
    rows = []
    entries = [(pool, *pools[pool], curves[pool]) for pool in pools]
    entries.append((DEFAULT, *default, default_curves))
    for pool, model, configuration, curve in entries:
        objective = tested[model, configuration]
        if curve is not None:
            for subject, value in objective.items():  # the two files must agree
                mean = np.mean([curve[subject][t] for t in np.arange(1.0, 11.0)])
                if not np.isclose(mean, value, atol=1e-12):
                    raise ValueError(f"{pool} {subject}: curve and objective differ")
        for group, subjects in groups.items():
            for metric, seconds in METRICS.items():
                if seconds is None:
                    values = [objective[s] for s in subjects]
                elif curve is None:
                    continue
                else:
                    values = [curve[s][seconds] for s in subjects]
                found = summarize(values)
                rows.append(
                    {
                        "group": group,
                        "pool": pool,
                        "model": model,
                        "configuration": configuration,
                        "metric": metric,
                        "n": found.n,
                        "mean": found.mean,
                        "sd": found.sd,
                        "ci_low": found.ci_low,
                        "ci_high": found.ci_high,
                    }
                )
    return rows


def comparison_rows(pools, default, tested, groups):
    """Return the paired comparisons on the objective: the overall choice minus the default, then
    each other model's choice minus the overall choice, Holm-corrected within each group."""
    overall = pools[OVERALL]
    pairs = [("overall minus default", overall, default)]
    pairs += [
        (f"{pool} minus overall", pools[pool], overall)
        for pool in pools
        if pool != OVERALL and pools[pool] != overall
    ]
    rows = []
    for group, subjects in groups.items():
        found = []
        for name, first, second in pairs:
            comparison = paired_comparison(
                {s: tested[first][s] for s in subjects},
                {s: tested[second][s] for s in subjects},
                SEED,
            )
            found.append((name, comparison))
        family = {name: item.wilcoxon.p_value for name, item in found[1:]}
        adjusted = holm(family) if family else {}
        for name, item in found:
            rows.append(
                {
                    "group": group,
                    "comparison": name,
                    "n": item.summary.n,
                    "mean": item.summary.mean,
                    "sd": item.summary.sd,
                    "ci_low": item.summary.ci_low,
                    "ci_high": item.summary.ci_high,
                    "bootstrap_low": item.bootstrap.low,
                    "bootstrap_high": item.bootstrap.high,
                    "wilcoxon_statistic": item.wilcoxon.statistic,
                    "p": item.wilcoxon.p_value,
                    "p_holm": adjusted.get(name, item.wilcoxon.p_value),
                }
            )
    return rows


def curve_rows(overall, default_curves, groups):
    rows = []
    for t in CURVE_SECONDS:
        row: dict[str, object] = {"t_seconds": float(t)}
        for group, subjects in groups.items():
            row[f"overall_{group}"] = float(np.mean([overall[s][t] for s in subjects]))
            if default_curves is not None:
                row[f"default_{group}"] = float(np.mean([default_curves[s][t] for s in subjects]))
        rows.append(row)
    return rows


def specification_rows(configurations, dev, tested, groups):
    rows = []
    for (model, identifier), item in configurations.items():
        delay, known = total_delay(item)
        rows.append(
            {
                "model": model,
                "configuration": identifier,
                "dev_objective": mean_of(dev[model, identifier]),
                **{
                    f"test_objective_{group}": mean_of(tested[model, identifier], subjects)
                    for group, subjects in groups.items()
                },
                "window_seconds": item["values"]["window_seconds"],
                "group_delay_seconds": item["group_delay_seconds"],
                "total_delay_seconds": delay,
                "group_delay_known": known,
            }
        )
    return rows


def summary_table(rows) -> str:
    found = {(row["group"], row["pool"], row["metric"]): row for row in rows}
    pools = list(dict.fromkeys(row["pool"] for row in rows))
    lines = [
        "| Pool | Group | n | Mean over 1–10 s (95 % CI) | t = 3 s | t = 6 s |",
        "|---|---|---:|---|---|---|",
    ]
    for pool in pools:
        for group in (ALL, INCLUDED):
            cells = []
            for metric in METRICS:
                row = found.get((group, pool, metric))
                cells.append(
                    "–"
                    if row is None
                    else f"{row['mean']:.3f} ({row['ci_low']:.3f}–{row['ci_high']:.3f})"
                )
            n = found[group, pool, "objective"]["n"]
            lines.append(f"| {pool} | {group} | {n} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def comparison_table(rows) -> str:
    lines = [
        "Paired, on the mean over t = 1–10 s; Wilcoxon two-sided, Holm over the model comparisons "
        "within each group:\n",
        "| Comparison | Group | n | Mean difference | t 95 % CI | Bootstrap 95 % CI | p | p (Holm) |",
        "|---|---|---:|---:|---|---|---:|---:|",
    ]
    for row in rows:
        lines.append(
            f"| {row['comparison']} | {row['group']} | {row['n']} | {row['mean']:+.3f} | "
            f"{row['ci_low']:+.3f} to {row['ci_high']:+.3f} | "
            f"{row['bootstrap_low']:+.3f} to {row['bootstrap_high']:+.3f} | {row['p']:.3f} | "
            f"{row['p_holm']:.3f} |"
        )
    return "\n".join(lines)


def curve_table(rows) -> str:
    columns = [key for key in rows[0] if key != "t_seconds"]
    lines = [
        "Mean balanced accuracy against time since onset:\n",
        "| t (s) | " + " | ".join(columns) + " |",
        "|---:|" + "---:|" * len(columns),
    ]
    for row in rows:
        lines.append(
            f"| {row['t_seconds']:.0f} | " + " | ".join(f"{row[c]:.3f}" for c in columns) + " |"
        )
    return "\n".join(lines)


def specification_text(rows) -> str:
    test = np.array([row[f"test_objective_{ALL}"] for row in rows])
    dev = np.array([row["dev_objective"] for row in rows])
    correlation = float(np.corrcoef(dev, test)[0, 1])
    return (
        f"Specification curve, {len(rows)} configurations, mean test objective over all subjects: "
        f"min {test.min():.3f}, median {np.median(test):.3f}, max {test.max():.3f}; "
        f"Pearson r between development and test means {correlation:.2f}."
    )


def numbers(comparisons) -> list[NamedNumber]:
    """Return the paper's numbers: each pool's objective and its values at 3 and 6 s, and the
    paired comparisons, for all subjects and the included ones."""
    found = []
    words = {ALL: "All", INCLUDED: "Good"}
    pool_words = {
        OVERALL: "Chosen",
        DEFAULT: "Default",
    }
    for group, word in words.items():
        for pool, pool_word in pool_words.items():
            for metric in METRICS:
                for column in ("mean", "ci_low", "ci_high"):
                    found.append(
                        NamedNumber(
                            f"sweep{pool_word}{word}{METRIC_WORDS[metric]}{_letters(column)}",
                            "summary.csv",
                            {"group": group, "pool": pool, "metric": metric},
                            column,
                        )
                    )
        for column in ("mean", "ci_low", "ci_high", "p"):
            found.append(
                NamedNumber(
                    f"sweepChosenMinusDefault{word}{_letters(column)}",
                    "comparisons.csv",
                    {"group": group, "comparison": "overall minus default"},
                    column,
                )
            )
    names = {row["comparison"] for row in comparisons}
    return [
        number
        for number in found
        if number.file != "comparisons.csv" or number.where["comparison"] in names
    ]


def develop_curves(path: Path, dev) -> dict[tuple[str, str], dict[str, dict[float, float]]] | None:
    """Return each configuration's development curve per subject, the mean over its splits, from
    ``sweep_develop_curves``'s file: {(model, id): {subject: {t: BA}}}; None without the file.

    Raise ``ValueError`` when a subject's curve doesn't give its objective in ``dev``.
    """
    if not path.is_file():
        return None
    found: dict[tuple[str, str], dict[str, dict[str, dict[float, float]]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(dict))
    )
    for row in read_rows(path):
        if row["round"] == ROUND:
            key = (row["model"], row["configuration"])
            found[key][row["subject"]][row["split"]][float(row["t_seconds"])] = float(
                row["balanced_accuracy"]
            )
    curves = {}
    for key, subjects in found.items():
        curves[key] = {}
        for subject, splits in subjects.items():
            times = sorted(next(iter(splits.values())))
            curves[key][subject] = {
                t: float(np.mean([c[t] for c in splits.values()])) for t in times
            }
            objective = np.mean([curves[key][subject][t] for t in np.arange(1.0, 11.0)])
            if not np.isclose(objective, dev[key][subject], atol=1e-12):
                raise ValueError(f"{key} {subject}: development curve and objective differ")
    return curves


def selection_rows(
    pools, default, defaults, dev, tested, subjects, dev_curves, curves, default_curves
):
    """Return, per pool and development subject, the chosen configuration and its default on
    development (the mean of the subject's splits) and on the test, the gains (chosen minus
    default) and the optimism (development gain minus test gain), on the objective; the overall
    pool also at 3 and 6 s when both curves are there."""
    rows = []
    for pool, chosen in pools.items():
        reference = default if pool == OVERALL else (chosen[0], defaults[chosen[0]])
        values = {"objective": (dev[chosen], dev[reference], tested[chosen], tested[reference])}
        if pool == OVERALL and dev_curves is not None and default_curves is not None:
            for metric, t in METRICS.items():
                if t is not None:
                    values[metric] = tuple(
                        {s: curve[s][t] for s in subjects}
                        for curve in (
                            dev_curves[chosen], dev_curves[reference], curves[pool], default_curves
                        )
                    )  # fmt: skip
        for metric, (chosen_dev, default_dev, chosen_test, default_test) in values.items():
            for subject in subjects:
                dev_gain = chosen_dev[subject] - default_dev[subject]
                test_gain = chosen_test[subject] - default_test[subject]
                rows.append(
                    {
                        "pool": pool,
                        "model": chosen[0],
                        "configuration": chosen[1],
                        "default_model": reference[0],
                        "default_configuration": reference[1],
                        "metric": metric,
                        "subject": subject,
                        "chosen_dev": chosen_dev[subject],
                        "default_dev": default_dev[subject],
                        "dev_gain": dev_gain,
                        "chosen_test": chosen_test[subject],
                        "default_test": default_test[subject],
                        "test_gain": test_gain,
                        "optimism": dev_gain - test_gain,
                    }
                )
    return rows


def quality_rows(overall, default, tested, subjects, included):
    """Return the test objective of the overall choice and of the default per subject, with the
    subject's group: the included ones (good signal) or the other."""
    return [
        {
            "pool": pool,
            "model": key[0],
            "configuration": key[1],
            "subject": subject,
            "group": INCLUDED if subject in included else OTHER,
            "objective": tested[key][subject],
        }
        for pool, key in ((OVERALL, overall), (DEFAULT, default))
        for subject in subjects
    ]


def _column(rows, column, **where) -> np.ndarray:
    return np.array(
        [row[column] for row in rows if all(row[key] == value for key, value in where.items())]
    )


def _mean_ci(values: np.ndarray, signed: bool = False) -> str:
    found = summarize(values)
    sign = "+" if signed else ""
    return f"{found.mean:{sign}.3f} ({found.ci_low:{sign}.3f} to {found.ci_high:{sign}.3f})"


def selection_table(rows) -> str:
    metrics = [m for m in METRICS if any(r["pool"] == OVERALL and r["metric"] == m for r in rows)]
    names = {"objective": "Mean over 1–10 s", "t3": "t = 3 s", "t6": "t = 6 s"}
    n = len(_column(rows, "optimism", pool=OVERALL, metric="objective"))
    lines = [
        f"The overall choice against the program's default, the {n} development subjects; mean "
        "(t-based 95 % CI). Gains are chosen minus default; the optimism is the development gain "
        "minus the test gain:\n",
        "| | " + " | ".join(names[m] for m in metrics) + " |",
        "|---|" + "---|" * len(metrics),
    ]
    for quantity, label in QUANTITIES.items():
        signed = quantity.endswith("gain") or quantity == "optimism"
        cells = [_mean_ci(_column(rows, quantity, pool=OVERALL, metric=m), signed) for m in metrics]
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def optimism_text(rows) -> str:
    values = _column(rows, "optimism", pool=OVERALL, metric="objective")
    found = summarize(values)
    interval = bootstrap_interval(values, SEED)
    return (
        f"Optimism of the overall choice, mean over t = 1–10 s, n = {found.n}: {found.mean:+.3f}, "
        f"t 95 % CI {found.ci_low:+.3f} to {found.ci_high:+.3f}, bootstrap 95 % CI "
        f"{interval.low:+.3f} to {interval.high:+.3f}, Wilcoxon two-sided "
        f"p = {wilcoxon_test(values).p_value:.3f}."
    )


def model_optimism_table(rows) -> str:
    lines = [
        "Each model's chosen configuration against that model's default, the development "
        "subjects, mean over t = 1–10 s; mean (t-based 95 % CI):\n",
        "| Pool | Chosen | Default | Development gain | Test gain | Optimism |",
        "|---|---|---|---|---|---|",
    ]
    pools = [p for p in dict.fromkeys(r["pool"] for r in rows) if p != OVERALL]
    for pool in pools:
        found = [r for r in rows if r["pool"] == pool and r["metric"] == "objective"]
        cells = [
            _mean_ci(_column(found, q), signed=True) for q in ("dev_gain", "test_gain", "optimism")
        ]
        lines.append(
            f"| {pool} | `{found[0]['configuration']}` | `{found[0]['default_configuration']}` | "
            + " | ".join(cells)
            + " |"
        )
    return "\n".join(lines)


def quality_table(rows) -> str:
    lines = [
        "Test objective (mean over t = 1–10 s) of the included subjects against the other ones; "
        "mean (t-based 95 % CI), Mann–Whitney two-sided:\n",
        "| Pool | Included | Other | Difference | p |",
        "|---|---|---|---:|---:|",
    ]
    for pool in dict.fromkeys(r["pool"] for r in rows):
        good = _column(rows, "objective", pool=pool, group=INCLUDED)
        other = _column(rows, "objective", pool=pool, group=OTHER)
        lines.append(
            f"| {pool} | n = {len(good)}: {_mean_ci(good)} | n = {len(other)}: {_mean_ci(other)} | "
            f"{good.mean() - other.mean():+.3f} | {mann_whitney_test(good, other).p_value:.3f} |"
        )
    return "\n".join(lines)


def post_hoc_numbers(selection) -> list[NamedNumber]:
    """Return the post hoc numbers: the overall choice's selection optimism on each metric there
    is, with the tests on the objective, and the included subjects against the other ones."""
    found = []
    metrics = dict.fromkeys(r["metric"] for r in selection if r["pool"] == OVERALL)
    for metric in metrics:
        where = {"pool": OVERALL, "metric": metric}
        for quantity in QUANTITIES:
            for column in ("mean", "ci_low", "ci_high"):
                found.append(
                    NamedNumber(
                        f"sweepSelection{_letters(quantity)}{METRIC_WORDS[metric]}"
                        f"{_letters(column)}",
                        SELECTION_FILE,
                        where,
                        quantity,
                        column,
                    )
                )
    for statistic, word in (
        ("bootstrap_low", "BootstrapLow"),
        ("bootstrap_high", "BootstrapHigh"),
        ("wilcoxon_p", "P"),
    ):
        found.append(
            NamedNumber(
                f"sweepSelectionOptimismObjective{word}",
                SELECTION_FILE,
                {"pool": OVERALL, "metric": "objective"},
                "optimism",
                statistic,
            )
        )
    for pool, pool_word in ((OVERALL, "Chosen"), (DEFAULT, "Default")):
        for group, group_word in ((INCLUDED, "Good"), (OTHER, "Other")):
            for column in ("mean", "ci_low", "ci_high"):
                found.append(
                    NamedNumber(
                        f"sweepQuality{pool_word}{group_word}{_letters(column)}",
                        QUALITY_FILE,
                        {"pool": pool, "group": group},
                        "objective",
                        column,
                    )
                )
        for statistic, word in (("difference", "Difference"), ("mann_whitney_p", "P")):
            found.append(
                NamedNumber(
                    f"sweepQuality{pool_word}{word}",
                    QUALITY_FILE,
                    {"pool": pool, "group": INCLUDED},
                    "objective",
                    statistic,
                    versus={"pool": pool, "group": OTHER},
                )
            )
    return found


def _letters(column: str) -> str:
    return "".join(part.capitalize() for part in column.split("_"))


def write_csv(path: Path, rows: Sequence[Mapping[str, object]]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    raise SystemExit(main())
