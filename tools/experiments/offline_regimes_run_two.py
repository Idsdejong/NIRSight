"""A sensitivity check of the offline-regimes record: k-fold and both on run 2's trials only.

    uv run python -m tools.experiments.offline_regimes_run_two \\
        --record reports/experiments/data/offline-regimes-rest-vs-tap --n-jobs 8

Added after the record's results. Its k-fold regimes score the trials of runs 1 and 2, causal
replay run 2's alone, so their difference from causal mixes the shuffled split with the trial set.
This reruns the record's four regimes with its code and seed. The k-fold models and predictions
are the same as in the record. It scores those predictions on run 2's trials alone, the trials
causal replay scores. It refuses to write unless the causal regime reproduces the sweep's
``selected.csv`` and the k-fold and both curves reproduce the record's ``curves-regimes.csv``,
exactly.

Writes ``<record>/run-two.csv`` (per subject and regime: the mean over t = 1–10 s, the values at 3
and 6 s, their differences from causal and the trials) and ``run-two-settings.json``. It then
writes the record's ``numbers.tex`` again: its existing lines unchanged, then the
``\\regimesKFoldRunTwo…`` and ``\\regimesBothRunTwo…`` lines.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections.abc import Mapping, Sequence
from pathlib import Path

import numpy as np
from joblib import Parallel, delayed

from tools.experiments.offline_regimes import (
    BOTH,
    CAUSAL,
    CURVE_TIMES,
    DATASET,
    KFOLD,
    METRICS,
    REPO_ROOT,
    SWEEP_TEST,
    SubjectResult,
    check_reproduces,
    configuration_and_splits,
    metric,
    numbers,
    score_subject,
    sweep_curves,
    write_csv,
)
from tools.experiments.paper_numbers import NamedNumber, write_numbers
from tools.experiments.results import tree_state
from tools.experiments.subject_statistics import summarize, wilcoxon_test

RUN_TWO_FILE = "run-two.csv"
SETTINGS_FILE = "run-two-settings.json"
CURVES_FILE = "curves-regimes.csv"
NUMBERS_FILE = "numbers.tex"
REGIME_WORDS = {KFOLD: "KFoldRunTwo", BOTH: "BothRunTwo"}
METRIC_WORDS = {"objective": "Objective", "at_3s": "AtThree", "at_6s": "AtSix"}


def check_record_curves(results: Sequence[SubjectResult], rows: Sequence[Mapping[str, str]]) -> int:
    """Raise ``ValueError`` unless the k-fold and both curves equal the record's
    ``curves-regimes.csv`` exactly at every subject and reported t; return the values compared."""
    wanted = {
        (row["subject"], row["regime"], float(row["t_seconds"])): float(row["balanced_accuracy"])
        for row in rows
        if row["regime"] in REGIME_WORDS
    }
    found = {}
    for result in results:
        for regime in REGIME_WORDS:
            curve = result.curves[regime]
            for t in CURVE_TIMES:
                index = int(np.flatnonzero(np.isclose(curve.times_seconds, t))[0])
                found[(result.subject, regime, float(t))] = float(curve.balanced_accuracy[index])
    if set(found) != set(wanted):
        raise ValueError(f"The rerun has {len(found)} k-fold values, the record {len(wanted)}")
    differ = [key for key, value in found.items() if value != wanted[key]]
    if differ:
        raise ValueError(f"{len(differ)} k-fold values differ from the record, e.g. {differ[0]}")
    return len(found)


def run_two_rows(results: Sequence[SubjectResult], good: set[str]) -> list[dict[str, object]]:
    """Return a row per subject and k-fold regime, scored on run 2's trials: the metrics, their
    differences from causal and the trials."""
    rows = []
    for result in results:
        causal = {name: metric(result.curves[CAUSAL], name) for name in METRICS}
        for regime in REGIME_WORDS:
            curve = result.run_two[regime]
            if not np.array_equal(curve.onsets, result.curves[CAUSAL].onsets):
                raise ValueError(f"sub-{result.subject} {regime}: run 2's trials aren't causal's")
            values = {name: metric(curve, name) for name in METRICS}
            rows.append(
                {
                    "subject": result.subject,
                    "included": "yes" if result.subject in good else "no",
                    "regime": regime,
                    "trials": len(curve.onsets),
                    **values,
                    **{f"{name}_minus_causal": values[name] - causal[name] for name in METRICS},
                }
            )
    return rows


def run_two_numbers() -> list[NamedNumber]:
    """Return the check's numbers for the 22: each regime's level and its difference from causal
    on the mean over 1–10 s, with the t-CI and the Wilcoxon p."""
    found = []
    for regime, word in REGIME_WORDS.items():
        where = {"regime": regime}
        for statistic, suffix in (("mean", "Mean"), ("ci_low", "CiLow"), ("ci_high", "CiHigh")):
            found.append(
                NamedNumber(
                    f"regimes{word}AllObjective{suffix}",
                    RUN_TWO_FILE,
                    where,
                    "objective",
                    statistic,
                )
            )
        for statistic, suffix in (
            ("mean", "Mean"),
            ("ci_low", "CiLow"),
            ("ci_high", "CiHigh"),
            ("wilcoxon_p", "P"),
        ):
            found.append(
                NamedNumber(
                    f"regimes{word}GainAllObjective{suffix}",
                    RUN_TWO_FILE,
                    where,
                    "objective_minus_causal",
                    statistic,
                )
            )
    return found


def report(rows: Sequence[Mapping[str, object]]) -> str:
    """Return the check's table for the 22 and the six as Markdown."""
    lines = [
        "K-fold regimes scored on run 2's trials only, minus causal, paired per subject; "
        "mean (t-based 95 % CI); Wilcoxon two-sided:",
        "",
        "| Regime | Group | n | Trials | Mean over 1–10 s | Minus causal | p | t = 3 s, minus | "
        "t = 6 s, minus |",
        "|---|---|---:|---:|---|---|---:|---|---|",
    ]
    for regime in REGIME_WORDS:
        for group in ("all", "good"):
            picked = [
                r
                for r in rows
                if r["regime"] == regime and (group == "all" or r["included"] == "yes")
            ]
            level = summarize([float(r["objective"]) for r in picked])
            cells = [
                summarize([float(r[f"{name}_minus_causal"]) for r in picked]) for name in METRICS
            ]
            p = wilcoxon_test([float(r["objective_minus_causal"]) for r in picked]).p_value
            trials = sorted({int(r["trials"]) for r in picked})
            lines.append(
                f"| {regime} | {group} | {level.n} | {'–'.join(map(str, trials))} | "
                f"{level.mean:.3f} ({level.ci_low:.3f} to {level.ci_high:.3f}) | "
                + " | ".join([_gain(cells[0]), f"{p:.2g}", _gain(cells[1]), _gain(cells[2])])
                + " |"
            )
    return "\n".join(lines)


def _gain(summary) -> str:  # noqa: ANN001 - a Summary
    return f"{summary.mean:+.3f} ({summary.ci_low:+.3f} to {summary.ci_high:+.3f})"


def main(arguments: Sequence[str] | None = None) -> int:
    """Rerun the regimes, check them against the record, score k-fold on run 2's trials."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--record", required=True, type=Path)
    parser.add_argument("--n-jobs", type=int, default=4)
    options = parser.parse_args(arguments)
    record = options.record
    if (record / RUN_TWO_FILE).exists():
        raise FileExistsError(f"{record / RUN_TWO_FILE} exists; a record is never overwritten")
    state = tree_state(REPO_ROOT)
    configuration, splits, longest = configuration_and_splits()
    print(f"{DATASET.name}: {configuration.name}, {len(splits)} subjects, rerun", flush=True)
    results = Parallel(n_jobs=options.n_jobs, verbose=5)(
        delayed(score_subject)(split, configuration, longest) for split in splits
    )
    causal = check_reproduces(results, sweep_curves(SWEEP_TEST / "selected.csv", configuration))
    with open(record / CURVES_FILE, newline="", encoding="utf-8") as file:
        kfold = check_record_curves(results, list(csv.DictReader(file)))
    print(f"Reproduced: {causal} causal values of the sweep, {kfold} k-fold values of the record")
    good = set(DATASET.included or ())
    rows = run_two_rows(results, good)
    old = (record / NUMBERS_FILE).read_text(encoding="utf-8")
    write_csv(record / RUN_TWO_FILE, rows)
    write_numbers(record / NUMBERS_FILE, record, numbers() + run_two_numbers())
    new = (record / NUMBERS_FILE).read_text(encoding="utf-8")
    if not new.startswith(old):
        (record / NUMBERS_FILE).write_text(old, encoding="utf-8")
        raise ValueError("The record's numbers changed; numbers.tex restored")
    settings = {
        "check": "k-fold and both scored on run 2's trials only; added after the results",
        "record": record.resolve().relative_to(REPO_ROOT.resolve()).as_posix(),
        "configuration": configuration.name,
        "causal_equals_sweep_values": causal,
        "kfold_equals_record_values": kfold,
        "commit": state.commit,
        "dirty": state.dirty,
    }
    (record / SETTINGS_FILE).write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    print(report(rows))
    print(f"Written to {record / RUN_TWO_FILE}; numbers appended to {record / NUMBERS_FILE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
