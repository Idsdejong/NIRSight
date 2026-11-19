"""A sensitivity check of the own-recording schemes: leave the held-out run's twin out too.

    PYTHONUTF8=1 uv run python -m tools.experiments.own_recording_twin_out \\
        --record reports/experiments/data/own-recording-schemes

Added after the record's results. All five runs of eps-finger-tapping-2026 used seed 1, and runs 1
and 2 were both started as "run 1", so they share one trial order. Under leave one run out the
model tested on run 1 was trained on run 2, its twin, and the reverse. This reruns the record's
analysis under C (the chosen configuration) with one change: when a run with a twin is held out,
its twin is left out of training too (runs 1 and 2 are scored by a model trained on runs 3–5);
the other runs are scored as before.

The twins are found from the data, not assumed: two runs are twins when their ``events.tsv`` give
the same trial order with onsets (from the first event) within 1 s and their stimulus logs in
``sourcedata/nirsight`` the same steps. The tool refuses to run unless that finds runs 1 and 2
only. It refuses to write unless the runs without a twin give the record's predictions exactly
(``trials.csv``), and unless the record's values recomputed from its ``trials.csv`` equal its
``comparisons.csv``.

Writes into the record's folder ``twin-out-trials.csv`` (per scheme, trial and t, as
``trials.csv``, with the runs trained on), ``twin-out.csv`` (per training, curve and quantity: the
level before onset, the mean over 1–10 s and the rise, bootstrap CI, the rise's sign-flip p and
its Holm over the four schemes), ``twin-out-by-run.csv`` (L1 by held-out runs, 1–2 against 3–5,
both trainings) and ``twin-out-settings.json``. It then writes the record's ``numbers.tex`` again:
its existing lines unchanged, then the ``\\ownTwinOut…`` lines.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
from collections.abc import Mapping, Sequence
from pathlib import Path

import numpy as np

from fnirs_analyses.classify.model import NO_CLASS
from tools.experiments import own_recording_schemes as own
from tools.experiments.offline_regimes import write_csv
from tools.experiments.own_recording_schemes import (
    BEFORE_SECONDS,
    CHOSEN,
    COMPARISONS_FILE,
    CURVE_WORDS,
    CURVES,
    DATASET,
    MATCHED,
    OBJECTIVE_SECONDS,
    REPO_ROOT,
    RUNS,
    SCHEMES,
    SCHEMES_BY_NAME,
    SEED,
    SUBJECT,
    TIMES,
    TRIALS_FILE,
    CurveResult,
    LateRestCache,
    Pooled,
    analyse,
    check_late_rests,
    configurations,
    per_trial_share,
    scheme_of,
    score_runs,
    sign_flip_p,
)
from tools.experiments.paper_numbers import NamedNumber, write_numbers
from tools.experiments.results import tree_state
from tools.experiments.subject_statistics import holm

STIMULUS_LOGS = DATASET / "sourcedata" / "nirsight"
EXPECTED_TWINS = {1: 2, 2: 1}  # the check's premise; ``twins`` must find exactly this
ONSET_TOLERANCE_SECONDS = 1.0
RECORD, TWIN_OUT = "record", "twin out"  # the trainings: the other four runs; without the twin
TRAINING_WORDS = {RECORD: "Record", TWIN_OUT: "TwinOut"}
QUANTITIES = ("before_onset", "objective", "rise")
QUANTITY_WORDS = {"before_onset": "BeforeOnset", "objective": "Objective", "rise": "Rise"}
WITH_TWIN, WITHOUT_TWIN = "runs 1–2", "runs 3–5"
HELD_OUT_WORDS = {WITH_TWIN: "RunsOneTwo", WITHOUT_TWIN: "RunsThreeToFive"}
TWIN_TRIALS_FILE = "twin-out-trials.csv"
SUMMARY_FILE = "twin-out.csv"
BY_RUN_FILE = "twin-out-by-run.csv"
SETTINGS_FILE = "twin-out-settings.json"
NUMBERS_FILE = "numbers.tex"
P_FORMAT = ".2g"


# --- The twins --------------------------------------------------------------------------------


def events(run: int) -> list[tuple[str, float]]:
    """Return the run's ``events.tsv`` as (trial type, onset since its first event)."""
    path = (
        DATASET / f"sub-{SUBJECT}" / "nirs" / f"sub-{SUBJECT}_task-motor_run-{run:02d}_events.tsv"
    )
    with open(path, newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file, delimiter="\t"))
    first = float(rows[0]["onset"])
    return [(row["trial_type"], float(row["onset"]) - first) for row in rows]


def stimulus_log(run: int) -> dict[str, object]:
    """Return the run's one stimulus log; raise ``ValueError`` for none or several."""
    found = sorted(STIMULUS_LOGS.glob(f"sub-{SUBJECT}_task-motor_run-{run:02d}_stimulus_*.json"))
    if len(found) != 1:
        raise ValueError(f"Run {run} has {len(found)} stimulus logs in {STIMULUS_LOGS}; expected 1")
    return json.loads(found[0].read_text(encoding="utf-8"))


def steps(log: Mapping[str, object]) -> list[tuple[object, object]]:
    """Return a stimulus log's steps as (marker value, planned seconds)."""
    return [(step["value"], step["seconds"]) for step in log["steps"]]  # type: ignore[index]


def same_order(a: Sequence[tuple[str, float]], b: Sequence[tuple[str, float]]) -> float | None:
    """Return the largest onset difference of two runs' events when they have the same trial
    order and every onset within ``ONSET_TOLERANCE_SECONDS``; None otherwise."""
    if [name for name, _ in a] != [name for name, _ in b]:
        return None
    largest = max(abs(x - y) for (_, x), (_, y) in zip(a, b, strict=True))
    return largest if largest <= ONSET_TOLERANCE_SECONDS else None


def twins(
    runs_events: Mapping[int, Sequence[tuple[str, float]]],
    runs_steps: Mapping[int, Sequence[tuple[object, object]]],
) -> tuple[dict[int, int], dict[str, float]]:
    """Return each run's twin, and the largest onset difference of each pair.

    Two runs are twins when their events have the same order within the tolerance and their
    stimulus logs the same steps. Raise ``ValueError`` when the events and the logs disagree, or a
    run has more than one twin.
    """
    found: dict[int, int] = {}
    differences: dict[str, float] = {}
    runs = sorted(runs_events)
    for i, a in enumerate(runs):
        for b in runs[i + 1 :]:
            largest = same_order(runs_events[a], runs_events[b])
            logged = list(runs_steps[a]) == list(runs_steps[b])
            if (largest is not None) != logged:
                raise ValueError(f"Runs {a} and {b}: the events and the stimulus logs disagree")
            if largest is None:
                continue
            if a in found or b in found:
                raise ValueError(f"Runs {a} and {b}: a run has more than one twin")
            found[a], found[b] = b, a
            differences[f"{a}-{b}"] = largest
    return found, differences


def training_runs(found: Mapping[int, int]) -> dict[int, list[int]]:
    """Return each run's training runs: the other runs, its twin left out."""
    return {
        held_out: [run for run in RUNS if run not in (held_out, found.get(held_out))]
        for held_out in RUNS
    }


# --- The record's trials ----------------------------------------------------------------------


def record_pooled(rows: Sequence[Mapping[str, str]], scheme: str) -> Pooled:
    """Return the record's chosen-configuration trials of ``scheme`` from its ``trials.csv``."""
    classes = SCHEMES_BY_NAME[scheme].classes
    picked = [r for r in rows if r["configuration"] == CHOSEN and r["scheme"] == scheme]
    m = len(TIMES)
    if len(picked) % m:
        raise ValueError(f"{scheme}: {len(picked)} rows aren't whole trials of {m} times")
    trials = [picked[i : i + m] for i in range(0, len(picked), m)]
    for trial in trials:
        if [float(r["t_seconds"]) for r in trial] != [float(t) for t in TIMES] or len(
            {(r["run"], r["onset_seconds"]) for r in trial}
        ) != 1:
            raise ValueError(f"{scheme}: a trial's rows aren't its times in order")

    def index(name: str) -> int:
        return NO_CLASS if name == "" else classes.names.index(name)

    return Pooled(
        classes,
        np.array([[index(r["predicted"]) for r in trial] for trial in trials], dtype=np.int64),
        np.array([index(trial[0]["class"]) for trial in trials], dtype=np.int64),
        np.array([int(trial[0]["run"]) for trial in trials]),
        np.array([float(trial[0]["onset_seconds"]) for trial in trials]),
        tuple(trial[0]["marker"] for trial in trials),
        tuple(trial[0]["group"] for trial in trials),
    )


def check_same_trials(rerun: Pooled, record: Pooled, kept: Sequence[int], scheme: str) -> int:
    """Raise ``ValueError`` unless the rerun scores the record's trials, and on the runs in
    ``kept`` predicts what the record did at every t; return the predictions compared."""
    same = (
        np.array_equal(rerun.runs, record.runs)
        and np.allclose(rerun.onsets, record.onsets, atol=1e-6)
        and np.array_equal(rerun.expected, record.expected)
        and rerun.groups == record.groups
    )
    if not same:
        raise ValueError(f"{scheme}: the rerun doesn't score the record's trials")
    rows = np.isin(rerun.runs, kept)
    if not np.array_equal(rerun.predicted[rows], record.predicted[rows]):
        raise ValueError(f"{scheme}: runs {list(kept)} don't reproduce the record's predictions")
    return int(rerun.predicted[rows].size)


# --- Values -----------------------------------------------------------------------------------


def rise_p(pooled: Pooled) -> float:
    """Return the rise's sign-flip p against 0, as the record computes it."""
    rise = per_trial_share(pooled, OBJECTIVE_SECONDS) - per_trial_share(pooled, BEFORE_SECONDS)
    return sign_flip_p(rise, pooled.expected, len(pooled.classes), SEED)


def curve_of(pooled: Pooled, curve: str) -> Pooled:
    return pooled.matched() if curve.endswith(MATCHED) else pooled


def value_rows(
    training: str, curve: str, result: CurveResult, p: float, extra: Mapping[str, object]
) -> list[dict[str, object]]:
    """Return a row per quantity of ``result``: value, bootstrap CI, trials; the rise with ``p``."""
    observed, intervals = result.observed(), result.intervals()
    return [
        {
            "training": training,
            **extra,
            "curve": curve,
            "quantity": quantity,
            "chance": result.chance,
            "value": observed[quantity],
            "ci_low": intervals[quantity][0],
            "ci_high": intervals[quantity][1],
            "trials": len(result.pooled.expected),
            "p": p if quantity == "rise" else "",
            "p_holm": "",
        }
        for quantity in QUANTITIES
    ]


def check_record_values(
    rows: Sequence[Mapping[str, object]], comparisons: Sequence[Mapping[str, str]]
) -> int:
    """Raise ``ValueError`` unless the record's values recomputed from ``trials.csv`` equal its
    ``comparisons.csv`` (value, CI, the rise's p and Holm p); return the values compared."""
    wanted = {(r["curve"], r["quantity"]): r for r in comparisons if r["configuration"] == CHOSEN}
    compared = 0
    for row in rows:
        if row["training"] != RECORD:
            continue
        other = wanted[row["curve"], row["quantity"]]
        for column in ("value", "ci_low", "ci_high", "p", "p_holm"):
            if row[column] == "" and column in ("p", "p_holm"):
                continue
            if not np.isclose(float(row[column]), float(other[column]), rtol=0, atol=1e-12):
                raise ValueError(
                    f"{row['curve']} {row['quantity']} {column}: {row[column]} recomputed, "
                    f"{other[column]} in {COMPARISONS_FILE}"
                )
            compared += 1
    return compared


def add_holm(rows: list[dict[str, object]]) -> None:
    """Fill each training's Holm p of the rise over the four schemes."""
    for training in (RECORD, TWIN_OUT):
        family = {
            str(r["curve"]): float(r["p"])  # type: ignore[arg-type]
            for r in rows
            if r["training"] == training
            and r["quantity"] == "rise"
            and r["curve"] in SCHEMES_BY_NAME
        }
        adjusted = holm(family)
        for r in rows:
            if r["training"] == training and r["quantity"] == "rise" and r["curve"] in adjusted:
                r["p_holm"] = adjusted[str(r["curve"])]


# --- Numbers and report -----------------------------------------------------------------------


def twin_numbers() -> list[NamedNumber]:
    """Return the check's numbers, all prefixed ``ownTwinOut``: each curve under twin out, and
    L1 by held-out runs under both trainings."""
    found = []
    stats = (("value", "Mean"), ("ci_low", "CiLow"), ("ci_high", "CiHigh"))
    for curve in CURVES:
        for quantity in QUANTITIES:
            stem = f"ownTwinOut{CURVE_WORDS[curve]}{QUANTITY_WORDS[quantity]}"
            where = {"training": TWIN_OUT, "curve": curve, "quantity": quantity}
            for column, word in stats:
                found.append(NamedNumber(f"{stem}{word}", SUMMARY_FILE, where, column))
            if quantity == "rise":
                columns = [("p", "P")] + ([("p_holm", "HolmP")] if curve in SCHEMES_BY_NAME else [])
                for column, word in columns:
                    found.append(
                        NamedNumber(
                            f"{stem}{word}", SUMMARY_FILE, where, column, number_format=P_FORMAT
                        )
                    )
    for training, training_word in TRAINING_WORDS.items():
        for held_out, held_word in HELD_OUT_WORDS.items():
            prefix = f"ownTwinOutByRun{training_word}LOne{held_word}"
            for quantity in QUANTITIES:
                where = {"training": training, "held_out": held_out, "quantity": quantity}
                stem = f"{prefix}{QUANTITY_WORDS[quantity]}"
                for column, word in stats:
                    found.append(NamedNumber(f"{stem}{word}", BY_RUN_FILE, where, column))
                if quantity == "rise":
                    found.append(
                        NamedNumber(f"{stem}P", BY_RUN_FILE, where, "p", number_format=P_FORMAT)
                    )
            where = {"training": training, "held_out": held_out, "quantity": "rise"}
            found.append(
                NamedNumber(f"{prefix}Trials", BY_RUN_FILE, where, "trials", number_format=".0f")
            )
    return found


def _ci(row: Mapping[str, object]) -> str:
    sign = "+" if row["quantity"] == "rise" else ""
    value, low, high = (float(row[c]) for c in ("value", "ci_low", "ci_high"))  # type: ignore[arg-type]
    return f"{value:{sign}.3f} ({low:{sign}.3f} to {high:{sign}.3f})"


def _p(row: Mapping[str, object]) -> str:
    holm_p = f", Holm {float(row['p_holm']):.2g}" if row["p_holm"] != "" else ""  # type: ignore[arg-type]
    return f"{float(row['p']):.2g}{holm_p}"  # type: ignore[arg-type]


def report(summary: Sequence[Mapping[str, object]], by_run: Sequence[Mapping[str, object]]) -> str:
    """Return the check's tables as Markdown."""
    by = {(r["training"], r["curve"], r["quantity"]): r for r in summary}
    lines = [
        "C, record (trained on the other four runs) against twin out (runs 1 and 2 trained on "
        "runs 3–5); value (bootstrap 95 % CI); the rise's sign-flip p (Holm over the four "
        "schemes):",
        "",
        "| Curve | Training | Trials | Before onset | Mean over 1–10 s | Rise | Rise p |",
        "|---|---|---:|---|---|---|---|",
    ]
    for curve in CURVES:
        for training in (RECORD, TWIN_OUT):
            rise = by[training, curve, "rise"]
            lines.append(
                f"| {curve} | {training} | {rise['trials']} | "
                f"{_ci(by[training, curve, 'before_onset'])} | "
                f"{_ci(by[training, curve, 'objective'])} | {_ci(rise)} | {_p(rise)} |"
            )
    lines += [
        "",
        "L1 by held-out runs, C:",
        "",
        "| Training | Held out | Trials | Before onset | Mean over 1–10 s | Rise | Rise p |",
        "|---|---|---:|---|---|---|---|",
    ]
    rows = {(r["training"], r["held_out"], r["quantity"]): r for r in by_run}
    for training in (RECORD, TWIN_OUT):
        for held_out in HELD_OUT_WORDS:
            rise = rows[training, held_out, "rise"]
            lines.append(
                f"| {training} | {held_out} | {rise['trials']} | "
                f"{_ci(rows[training, held_out, 'before_onset'])} | "
                f"{_ci(rows[training, held_out, 'objective'])} | {_ci(rise)} | {_p(rise)} |"
            )
    return "\n".join(lines)


# --- Main -------------------------------------------------------------------------------------


def main(arguments: Sequence[str] | None = None) -> int:
    """Find the twins, rerun C with each twin left out of training, write the check."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--record", required=True, type=Path)
    options = parser.parse_args(arguments)
    record = options.record
    if (record / SUMMARY_FILE).exists():
        raise FileExistsError(f"{record / SUMMARY_FILE} exists; a record is never overwritten")
    state = tree_state(REPO_ROOT)  # before the run: what it writes must not count

    logs = {run: stimulus_log(run) for run in RUNS}
    found_twins, differences = twins(
        {run: events(run) for run in RUNS}, {run: steps(log) for run, log in logs.items()}
    )
    if found_twins != EXPECTED_TWINS:
        raise ValueError(f"Found twins {found_twins}; the check is for runs 1 and 2 only")
    training = training_runs(found_twins)
    kept = [run for run in RUNS if run not in found_twins]
    print(f"Twins {differences} (largest onset difference, s); training {training}", flush=True)

    with open(record / TRIALS_FILE, newline="", encoding="utf-8") as file:
        record_trials = list(csv.DictReader(file))
    with open(record / COMPARISONS_FILE, newline="", encoding="utf-8") as file:
        comparisons = list(csv.DictReader(file))

    found, longest = configurations()
    cache = LateRestCache()
    for run in RUNS:
        check_late_rests(cache.prepared(own.recording(run), found[CHOSEN, "L1"].setup))
    pools: dict[str, dict[str, Pooled]] = {RECORD: {}, TWIN_OUT: {}}
    reproduced = 0
    for scheme in SCHEMES:
        print(f"{CHOSEN} {scheme.name}: {found[CHOSEN, scheme.name].name}, twin out", flush=True)
        rerun = score_runs(cache, found[CHOSEN, scheme.name], longest, training)
        pools[RECORD][scheme.name] = record_pooled(record_trials, scheme.name)
        reproduced += check_same_trials(rerun, pools[RECORD][scheme.name], kept, scheme.name)
        pools[TWIN_OUT][scheme.name] = rerun
    print(f"Runs {kept} reproduce the record's {reproduced} predictions exactly", flush=True)

    summary: list[dict[str, object]] = []
    results: dict[tuple[str, str], CurveResult] = {}
    for training_name in (RECORD, TWIN_OUT):
        for curve in CURVES:
            pooled = curve_of(pools[training_name][scheme_of(curve)], curve)
            result = analyse(curve, training_name, pooled, tested=False)
            results[training_name, curve] = result
            summary += value_rows(training_name, curve, result, rise_p(pooled), {})
    add_holm(summary)
    record_values = check_record_values(summary, comparisons)
    print(f"The record's {record_values} values recomputed from {TRIALS_FILE}", flush=True)

    by_run: list[dict[str, object]] = []
    for training_name in (RECORD, TWIN_OUT):
        l1 = pools[training_name]["L1"]
        for held_out in HELD_OUT_WORDS:
            keep = np.isin(l1.runs, list(found_twins)) == (held_out == WITH_TWIN)
            part = l1.subset(keep)
            result = analyse("L1", training_name, part, tested=False)
            by_run += value_rows(training_name, "L1", result, rise_p(part), {"held_out": held_out})

    twin_results = {(own.CHOSEN, scheme.name): results[TWIN_OUT, scheme.name] for scheme in SCHEMES}
    trial_rows = own.trial_rows(twin_results)
    for row in trial_rows:
        row["configuration"] = f"{CHOSEN}, {TWIN_OUT}"
        row["trained_on"] = " ".join(str(run) for run in training[int(row["run"])])

    old = (record / NUMBERS_FILE).read_text(encoding="utf-8")
    write_csv(record / TWIN_TRIALS_FILE, trial_rows)
    write_csv(record / SUMMARY_FILE, summary)
    write_csv(record / BY_RUN_FILE, [{k: v for k, v in r.items() if k != "p_holm"} for r in by_run])
    write_numbers(record / NUMBERS_FILE, record, own.numbers(comparisons) + twin_numbers())
    new = (record / NUMBERS_FILE).read_text(encoding="utf-8")
    if not new.startswith(old):
        (record / NUMBERS_FILE).write_text(old, encoding="utf-8")
        raise ValueError("The record's numbers changed; numbers.tex restored")
    settings = {
        "check": "C rerun with a held-out run's twin left out of training; added after the results",
        "record": Path(os.path.relpath(record.resolve(), REPO_ROOT.resolve())).as_posix(),
        "twins": {str(run): twin for run, twin in found_twins.items()},
        "twin_largest_onset_difference_seconds": differences,
        "stimulus_logs": {
            str(run): {"seed": log["seed"], "run_logged": log["run"], "steps": len(steps(log))}
            for run, log in logs.items()
        },
        "training_runs": {str(run): runs for run, runs in training.items()},
        "configuration": found[CHOSEN, "L1"].name,
        "predictions_equal_to_the_record": reproduced,
        "record_values_recomputed": record_values,
        "draws": own.DRAWS,
        "seed": SEED,
        "commit": state.commit,
        "dirty": state.dirty,
    }
    (record / SETTINGS_FILE).write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    print(report(summary, by_run))
    print(f"Written to {record}; numbers appended to {record / NUMBERS_FILE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
