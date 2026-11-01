"""The batch summary: ``summary.md`` from the results rows and the settings record.

Seeds are averaged per group first. Per task, each candidate gets the mean ± SD over groups of
every metric, with chance beside it. Paired differences per group against the reference candidate
follow: mean ± SD, how many groups are better, equal or worse, and a two-sided Wilcoxon
signed-rank p (exploratory and uncorrected; only from ``MIN_GROUPS_FOR_P`` groups on). Failed
results are listed, not scored.

Extension point: ``METRICS``. A metric is one entry: its label, how to read it from a results
row, whether higher is better (None: neither), its digits and unit, and whether it is compared in
pairs. A candidate scored per block only (TS's per-trial predictions, M11.2) leaves the
per-second columns empty; empty values are left out of every mean.
"""

from __future__ import annotations

import csv
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from scipy.stats import wilcoxon

from fnirs_analyses.core.json_files import read_json

MIN_GROUPS_FOR_P = 6

ResultRow = Mapping[str, str]


@dataclass(frozen=True, slots=True)
class Metric:
    """A number per result: ``label`` as the summary names it, ``value`` reads it from a row
    (NaN when missing)."""

    label: str
    value: Callable[[ResultRow], float]
    higher_is_better: bool | None
    digits: int
    unit: str = ""
    paired: bool = False


def _column(name: str) -> Callable[[ResultRow], float]:
    return lambda row: _number(row.get(name, ""))


def _blocks_share(row: ResultRow) -> float:
    completed = _number(row.get("blocks_completed", ""))
    if not completed:
        return math.nan
    return _number(row.get("blocks_right", "")) / completed


METRICS: tuple[Metric, ...] = (
    Metric("Balanced accuracy", _column("balanced_accuracy"), True, 3, paired=True),
    Metric("Accuracy", _column("accuracy"), True, 3),
    Metric("Share of blocks right", _blocks_share, True, 2, paired=True),
    Metric("Median switch delay", _column("median_switch_seconds"), False, 1, " s"),
    Metric("Switches per minute", _column("switches_per_minute"), None, 1),
    Metric("Scored seconds", _column("n_scored"), None, 0),
)


def summarize(folder: str | Path) -> Path:
    """Write ``summary.md`` from the folder's results.csv and settings.json; return its path."""
    folder = Path(folder)
    with (folder / "results.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    path = folder / "summary.md"
    path.write_text(summary_markdown(rows, read_json(folder / "settings.json")), encoding="utf-8")
    return path


def summary_markdown(rows: Sequence[ResultRow], record: Mapping[str, object]) -> str:
    """Return the summary of results ``rows`` (as results.csv holds them) for the batch described
    by ``record`` (settings.json's content)."""
    candidates = [str(item["name"]) for item in _list(record, "candidates")]
    reference = record.get("reference")
    lines = [f"# Batch {record.get('name', '')}: summary", "", *_header(rows, record), ""]
    for task in [str(item["name"]) for item in _list(record, "tasks")]:
        task_rows = [row for row in rows if row["task"] == task and not row.get("error")]
        values = _per_group(task_rows, candidates)
        lines += _task_section(task, task_rows, values, candidates, reference)
    lines += _errors(rows, len(_list(record, "seeds")) > 1)
    return "\n".join(lines).rstrip() + "\n"


def _header(rows: Sequence[ResultRow], record: Mapping[str, object]) -> list[str]:
    seeds = ", ".join(str(seed) for seed in _list(record, "seeds"))
    commit = record.get("git_commit")
    git = "git unknown" if not commit else f"git {str(commit)[:7]}"
    if commit and record.get("git_dirty"):
        git += " (with uncommitted changes)"
    groups = sorted({row["group"] for row in rows})
    lines = [
        f"Evaluation {record.get('evaluation', '')} · {len(groups)} groups with a fold · "
        f"seeds {seeds} (averaged per group) · {git} · started {record.get('started', '')}"
    ]
    missing = _list(record, "groups_without_a_fold")
    if missing:
        named = "; ".join(f"{item['group']}: {item['reason']}" for item in missing)
        lines.append(f"Groups without a fold: {named}.")
    return lines


def _per_group(
    rows: Sequence[ResultRow], candidates: Sequence[str]
) -> dict[str, dict[str, dict[str, float]]]:
    """Return metric label → candidate → group → value, averaged over seeds."""
    found: dict[str, dict[str, dict[str, list[float]]]] = {}
    for row in rows:
        for metric in METRICS:
            by_group = found.setdefault(metric.label, {}).setdefault(row["candidate"], {})
            by_group.setdefault(row["group"], []).append(metric.value(row))
    return {
        label: {
            candidate: {
                group: _mean(values) for group, values in by_candidate.get(candidate, {}).items()
            }
            for candidate in candidates
        }
        for label, by_candidate in found.items()
    }


def _task_section(
    task: str,
    rows: Sequence[ResultRow],
    values: Mapping[str, Mapping[str, Mapping[str, float]]],
    candidates: Sequence[str],
    reference: object,
) -> list[str]:
    chances = {_number(row["chance"]) for row in rows if row.get("chance")}
    chance = f" (chance {chances.pop():.2f})" if len(chances) == 1 else ""
    lines = [f"## {task}{chance}", ""]
    if not rows:
        return [*lines, "No results.", ""]
    lines += _means_table(values, candidates)
    if isinstance(reference, str) and reference in candidates:
        for metric in METRICS:
            if metric.paired:
                lines += _paired_section(metric, values[metric.label], candidates, reference)
    return lines


def _means_table(
    values: Mapping[str, Mapping[str, Mapping[str, float]]], candidates: Sequence[str]
) -> list[str]:
    head = ["Candidate", "Groups", *(metric.label for metric in METRICS)]
    lines = [_row(head), _row(["---"] * len(head))]
    for candidate in candidates:
        groups = values[METRICS[0].label].get(candidate, {})
        cells = [candidate, str(len(groups))]
        for metric in METRICS:
            numbers = list(values[metric.label].get(candidate, {}).values())
            cells.append(_mean_sd(numbers, metric))
        lines.append(_row(cells))
    return [*lines, "", "Mean ± SD over groups; empty values are left out.", ""]


def _paired_section(
    metric: Metric,
    values: Mapping[str, Mapping[str, float]],
    candidates: Sequence[str],
    reference: str,
) -> list[str]:
    others = [candidate for candidate in candidates if candidate != reference]
    lines = [
        f"### {metric.label}: paired against {reference}",
        "",
        _row(["Candidate", "Groups", "Difference", "Better / equal / worse", "Wilcoxon p"]),
        _row(["---"] * 5),
    ]
    for candidate in others:
        differences = _differences(values.get(candidate, {}), values.get(reference, {}))
        lines.append(_row(_paired_cells(candidate, differences, metric)))
    groups = sorted({group for by_group in values.values() for group in by_group})
    lines += [
        "",
        f"Difference: {metric.label.lower()} minus {reference}'s, mean ± SD over the groups "
        f"both have. Wilcoxon signed-rank, two-sided, exploratory and not corrected for multiple "
        f"comparisons; no p below {MIN_GROUPS_FOR_P} groups.",
        "",
        _row(["Group", reference, *others]),
        _row(["---"] * (len(others) + 2)),
    ]
    for group in groups:
        cells = [group]
        for candidate in (reference, *others):
            cells.append(_format(values.get(candidate, {}).get(group, math.nan), metric))
        lines.append(_row(cells))
    return [*lines, ""]


def _paired_cells(candidate: str, differences: np.ndarray, metric: Metric) -> list[str]:
    n = len(differences)
    if n == 0:
        return [candidate, "0", "–", "–", "–"]
    sign = 1.0 if metric.higher_is_better is not False else -1.0
    better = int(np.sum(sign * differences > 0))
    worse = int(np.sum(sign * differences < 0))
    sd = f" ± {np.std(differences, ddof=1):.{metric.digits}f}" if n > 1 else ""
    return [
        candidate,
        str(n),
        f"{np.mean(differences):+.{metric.digits}f}{sd}{metric.unit}",
        f"{better} / {n - better - worse} / {worse}",
        _wilcoxon(differences),
    ]


def _differences(values: Mapping[str, float], reference: Mapping[str, float]) -> np.ndarray:
    pairs = [
        values[group] - reference[group]
        for group in sorted(values.keys() & reference.keys())
        if math.isfinite(values[group]) and math.isfinite(reference[group])
    ]
    return np.array(pairs, dtype=np.float64)


def _wilcoxon(differences: np.ndarray) -> str:
    if len(differences) < MIN_GROUPS_FOR_P:
        return "–"
    if not np.any(differences):
        return "–"  # every group equal: no ranks to test
    return f"{wilcoxon(differences, zero_method='wilcox').pvalue:.3f}"


def _errors(rows: Sequence[ResultRow], many_seeds: bool) -> list[str]:
    failed = [row for row in rows if row.get("error")]
    if not failed:
        return []
    lines = ["## Errors", ""]
    for row in failed:
        seed = f" · seed {row['seed']}" if many_seeds else ""
        lines.append(f"- {row['candidate']} · {row['task']} · {row['fold']}{seed}: {row['error']}")
    return [*lines, ""]


def _mean_sd(numbers: Sequence[float], metric: Metric) -> str:
    finite = [value for value in numbers if math.isfinite(value)]
    if not finite:
        return "–"
    mean = f"{np.mean(finite):.{metric.digits}f}"
    if len(finite) < 2:
        return f"{mean}{metric.unit}"
    return f"{mean} ± {np.std(finite, ddof=1):.{metric.digits}f}{metric.unit}"


def _format(value: float, metric: Metric) -> str:
    return "–" if not math.isfinite(value) else f"{value:.{metric.digits}f}{metric.unit}"


def _mean(values: Sequence[float]) -> float:
    finite = [value for value in values if math.isfinite(value)]
    return float(np.mean(finite)) if finite else math.nan


def _number(text: str) -> float:
    try:
        return float(text) if text != "" else math.nan
    except ValueError:
        return math.nan


def _list(record: Mapping[str, object], key: str) -> list[Any]:
    value = record.get(key)
    return list(value) if isinstance(value, list) else []


def _row(cells: Sequence[str]) -> str:
    return "| " + " | ".join(cells) + " |"
