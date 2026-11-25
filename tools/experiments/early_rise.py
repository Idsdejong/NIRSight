"""Rest vs tap's rise at t = 1 s on finger-tapping-2025: the scoring, the previous block, or onset.

On the RQ4 sweep's open-access test split (train run 1, score run 2, 22 subjects) rest vs tap
rises from 0.51 at t = 0 to 0.60 at t = 1 s, with windows that lie mostly before onset. This tool
reruns the sweep's open-access choice on that split, with the sweep's own code
(``predict_causal``, its grid, splits and seed), and computes the five checks of the record
``reports/experiments/early-rise-rest-vs-tap.md``:

1. **Scoring modes** (``modes.csv``): every window scored (``within_trial=False``, the sweep's
   curve) and a session's scoring (the latest prediction issued during the trial, t > 0), on one
   grid from −3 to 3 s in 0.25 s steps.
2. **Recall per class** (``recall.csv``) at t = −2 … 3 s, every window scored.
3. **P(tap) per class** (``decision.csv``) at every sample from −5 to 5 s: the fitted model
   predicts on windows cut every sample (its own windows are cut every 1 s; the features and the
   model are the same: a per-second feature is computed over a part of each window's own
   samples, wherever the window ends).
4. **The grand average** (``average.csv``) of the configuration's processed HbO and HbR per
   class on the test run, over each subject's most responsive pairs, chosen on the training run
   alone: per measure, the ``CHANNELS_PER_MEASURE`` good pairs whose tapping average over
   ``RESPONSE_SECONDS`` minus its mean over ``PRE_SECONDS`` rises most (HbO) or falls most (HbR).
5. Marker timing isn't computed; the record cites the dataset notes.

For 3 and 4, each subject's curve gets a polynomial of degree ``TREND_DEGREE`` fitted over
``TREND_SECONDS``, before onset; its residual after onset is the departure from the pre-onset
trend (``departures.csv``):
the first t > 0 from which the 95 % CI of the mean residual over subjects excludes 0 for at least
``HOLD_SECONDS``, and the residual at 1, 1.5 and 2 s.

``rq2.csv`` applies RQ2's onset rule to the sweep's curve (1 s grid): the first t after a
reference time whose paired 95 % CI of the rise from it lies above 0, from t = 0 and from t = −3 s,
and the time to peak of the mean curve over t = 0–10 s.

The 22 and the six good-signal subjects are summarised apart; CIs are t-based over subjects. The
every-window curves at whole seconds are checked against the sweep's committed ``selected.csv``
and must match exactly. Run with ``uv run python -m tools.experiments.early_rise --out
<folder>``.
"""

from __future__ import annotations

import argparse
import csv
import json
import warnings
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
from joblib import Parallel, delayed

from fnirs_analyses.classify.scoring import score_trials
from tools.experiments.batch_scoring import held_out_predictions
from tools.experiments.results import tree_state
from tools.experiments.rq4_sweep import (
    LONGEST_WINDOW,
    OPEN_DATASET,
    OPEN_TEST,
    RECORD,
    SEED,
    unit_configurations,
)
from tools.experiments.signal_cache import SignalCache
from tools.experiments.splits import ALL_TRIALS, Split
from tools.experiments.subject_statistics import summarize
from tools.experiments.sweep import Configuration, predict_causal
from tools.experiments.sweep_dataset import TEST, stage_splits
from tools.experiments.trial_average import trial_average

REPO_ROOT = Path(__file__).resolve().parents[2]
SWEEP_SELECTED = RECORD / OPEN_TEST / "selected.csv"
SWEEP_POOL = "overall"

# EDIT THESE CONSTANTS
DATASET = OPEN_DATASET
# The sweep's open-access choice (model, id), frozen on development before the test.
CONFIGURATIONS = {"chosen": ("logistic", "d3db289f1a")}
SIGNAL_OF = "chosen"  # whose processed signal the grand average shows
REST, TAP = "rest", "tapping"
MODE_TIMES = np.round(np.arange(-3.0, 3.0 + 1e-9, 0.25), 2)
RECALL_TIMES = np.arange(-2.0, 4.0)
CURVE_TIMES = np.arange(-5.0, 11.0)
DECISION_SPAN = (-5.0, 5.0)
AVERAGE_SPAN = (-5.0, 10.0)
TREND_SECONDS = (-3.0, 0.0)
# A quadratic: every curve bends before onset (the previous block's response), and a straight
# line would count that bend as a departure at once.
TREND_DEGREE = 2
HOLD_SECONDS = 1.0
DEPARTURE_LIMIT_SECONDS = TREND_SECONDS[1] - TREND_SECONDS[0]  # no further than it was fitted
RESIDUAL_AT = (1.0, 1.5, 2.0)
CHANNELS_PER_MEASURE = 5
RESPONSE_SECONDS = (4.0, 10.0)
PRE_SECONDS = (-2.0, 0.0)
RULE_FROM = (0.0, -3.0)
PEAK_SPAN = (0.0, 10.0)
ALL, SIX = "22", "six"


@dataclass(frozen=True, slots=True)
class SubjectResult:
    """One subject's numbers, per configuration name where they depend on it.

    - ``modes``: ``{config: {"every_window": (m,), "session": (m,)}}`` on ``MODE_TIMES``; session
      NaN for t ≤ 0.
    - ``recall``: ``{config: (len(RECALL_TIMES), 2)}``, rest then tapping.
    - ``curve``: ``{config: (len(CURVE_TIMES),)}``, every window scored.
    - ``decision``: ``{config: (samples, 2)}``, mean P(tap) of the rest and the tapping trials.
    - ``decision_times``, ``average_times``: their grids, s since onset.
    - ``average``: ``{measure: (samples, 2)}``, rest then tapping, in µM.
    - ``pairs``: ``{measure: the pairs chosen on the training run}``.
    """

    subject: str
    modes: Mapping[str, Mapping[str, np.ndarray]]
    recall: Mapping[str, np.ndarray]
    curve: Mapping[str, np.ndarray]
    decision_times: np.ndarray
    decision: Mapping[str, np.ndarray]
    average_times: np.ndarray
    average: Mapping[str, np.ndarray]
    pairs: Mapping[str, tuple[str, ...]]


def configurations() -> dict[str, Configuration]:
    """Return the configurations by their label here, from the sweep's own grid. An id is unique
    per model only, so they are found on both."""
    found = {(item.model, item.id): item for item in unit_configurations(OPEN_TEST)}
    return {label: found[key] for label, key in CONFIGURATIONS.items()}


def test_splits() -> list[Split]:
    """Return the sweep's test splits, cut for its grid's longest window."""
    return stage_splits(DATASET, TEST, LONGEST_WINDOW)


def trial_values(
    ends: np.ndarray, values: np.ndarray, onsets: np.ndarray, times: np.ndarray
) -> np.ndarray:
    """Return the latest of ``values (k,)`` whose end is ≤ onset + t, ``(n, m)``; NaN before the
    first end and after the last: what a user has at each time, as the scoring takes it."""
    moments = onsets[:, None] + times
    latest = np.searchsorted(ends, moments, side="right") - 1
    known = (latest >= 0) & (moments <= ends[-1])
    result = np.full(moments.shape, np.nan)
    result[known] = values[latest[known]]
    return result


def class_means(per_trial: np.ndarray, expected: np.ndarray, n_classes: int) -> np.ndarray:
    """Return the mean over each class's trials of ``per_trial (n, m)``, ``(m, n_classes)``."""
    return np.stack(
        [np.nanmean(per_trial[expected == index], axis=0) for index in range(n_classes)], axis=1
    )


def sample_grid(span: tuple[float, float], period: float) -> np.ndarray:
    """Return the times from ``span[0]`` to ``span[1]`` in steps of ``period``, both included."""
    return span[0] + np.arange(round((span[1] - span[0]) / period) + 1) * period


def responsive_pairs(
    times: np.ndarray, tapping: np.ndarray, pairs: Sequence[str], sign: float, count: int
) -> tuple[str, ...]:
    """Return the ``count`` pairs whose tapping average ``(m, c)`` over ``RESPONSE_SECONDS`` minus
    its mean over ``PRE_SECONDS``, times ``sign``, is largest; pairs with no value are skipped."""
    late = (times >= RESPONSE_SECONDS[0]) & (times <= RESPONSE_SECONDS[1])
    early = (times >= PRE_SECONDS[0]) & (times <= PRE_SECONDS[1])
    with warnings.catch_warnings():  # a bad pair has no value: its mean is NaN, and skipped
        warnings.simplefilter("ignore", RuntimeWarning)
        response = sign * (np.nanmean(tapping[late], axis=0) - np.nanmean(tapping[early], axis=0))
    order = [
        i for i in np.argsort(-np.nan_to_num(response, nan=-np.inf)) if np.isfinite(response[i])
    ]
    return tuple(pairs[i] for i in order[:count])


def to_micromolar(values: np.ndarray, unit: str) -> np.ndarray:
    """Return ``values`` in µM from the tap's ``unit``."""
    factors = {"M": 1e6, "mM": 1e3, "uM": 1.0, "µM": 1.0, "umol/L": 1.0, "mol/L": 1e6}
    if unit not in factors:
        raise ValueError(f"Unknown concentration unit {unit!r}")
    return values * factors[unit]


def score_subject(split: Split, chosen: Mapping[str, Configuration]) -> SubjectResult:
    """Return one subject's numbers under every configuration of ``chosen``."""
    signals = SignalCache()
    trials = split.test_trials[ALL_TRIALS]
    modes, recall, curve, decision = {}, {}, {}, {}
    decision_times = np.array([])
    for label, configuration in chosen.items():
        setup = configuration.setup
        output = predict_causal(split, configuration, signals, SEED)
        every = output.predictions
        windows = signals.windows(split.test, setup)
        session = held_out_predictions(output.model, windows)
        positive = MODE_TIMES > 0
        on_every = score_trials(every, setup.classes, trials, MODE_TIMES, within_trial=False)
        on_session = score_trials(session, setup.classes, trials, MODE_TIMES[positive])
        session_curve = np.full(len(MODE_TIMES), np.nan)
        session_curve[positive] = on_session.balanced_accuracy
        modes[label] = {"every_window": on_every.balanced_accuracy, "session": session_curve}
        recall[label] = score_trials(
            every, setup.classes, trials, RECALL_TIMES, within_trial=False
        ).recall
        whole = score_trials(every, setup.classes, trials, CURVE_TIMES, within_trial=False)
        curve[label] = whole.balanced_accuracy
        # P(tap) on windows cut every sample, from the same model.
        period = 1.0 / signals.prepared(split.test, setup).recording.sfreq
        dense_setup = replace(setup, window=replace(setup.window, step_seconds=period))
        dense = signals.windows(split.test, dense_setup)
        tap = setup.classes.names.index(TAP)
        p_tap = output.model.predict_proba(dense.features)[:, tap]
        decision_times = sample_grid(DECISION_SPAN, period)
        per_trial = trial_values(dense.ends, p_tap, whole.onsets, decision_times)
        decision[label] = class_means(per_trial, whole.expected, len(setup.classes))
    average_times, average, pairs = grand_average(split, chosen[SIGNAL_OF], signals)
    return SubjectResult(
        split.subject, modes, recall, curve, decision_times, decision, average_times, average, pairs
    )


def grand_average(
    split: Split, configuration: Configuration, signals: SignalCache
) -> tuple[np.ndarray, dict[str, np.ndarray], dict[str, tuple[str, ...]]]:
    """Return the test run's processed HbO and HbR (the configuration's preset, with its common
    average reference when it has one) per class over the pairs chosen on the training run, in
    µM, on the training-free grid ``AVERAGE_SPAN``; and those pairs."""
    setup = configuration.setup
    classes = setup.classes
    train_run = signals.prepared(split.train.path, setup)
    train = trial_average(
        train_run,
        signals.signal(split.train.path, setup),
        classes,
        start_seconds=PRE_SECONDS[0],
        stop_seconds=RESPONSE_SECONDS[1],
    )
    test_run = signals.prepared(split.test, setup)
    onsets = {marker.time for marker in split.test_trials[ALL_TRIALS]}
    scored = replace(test_run, markers=tuple(m for m in test_run.markers if m.time in onsets))
    test = trial_average(
        scored,
        signals.signal(split.test, setup),
        classes,
        start_seconds=AVERAGE_SPAN[0],
        stop_seconds=AVERAGE_SPAN[1],
    )
    tap = classes.names.index(TAP)
    rest = classes.names.index(REST)
    average, pairs = {}, {}
    for measure, sign in (("hbo", 1.0), ("hbr", -1.0)):
        columns = [i for i, channel in enumerate(train.channels) if channel.measure == measure]
        names = [train.channels[i].pair for i in columns]
        pairs[measure] = responsive_pairs(
            train.times_seconds, train.mean[:, tap, columns], names, sign, CHANNELS_PER_MEASURE
        )
        keep = [
            i
            for i, channel in enumerate(test.channels)
            if channel.measure == measure and channel.pair in pairs[measure]
        ]
        values = np.nanmean(test.mean[:, :, keep], axis=2)
        average[measure] = to_micromolar(values[:, [rest, tap]], test.unit)
    return test.times_seconds, average, pairs


def interval(values: np.ndarray) -> tuple[float, float, float, int]:
    """Return the mean, CI bounds and n of the finite ``values`` over subjects; NaN with < 2."""
    found = values[np.isfinite(values)]
    if len(found) < 2:
        return float("nan"), float("nan"), float("nan"), len(found)
    summary = summarize(found)
    return summary.mean, summary.ci_low, summary.ci_high, summary.n


def trend_fits(times: np.ndarray, curves: np.ndarray) -> np.ndarray:
    """Return each subject's polynomial of degree ``TREND_DEGREE`` fitted to its curve
    ``(n, m)`` over ``TREND_SECONDS``, ``(n, degree + 1)``, highest power first."""
    fit = (times >= TREND_SECONDS[0] - 1e-9) & (times <= TREND_SECONDS[1] + 1e-9)
    return np.array([np.polyfit(times[fit], curve[fit], TREND_DEGREE) for curve in curves])


def residuals(times: np.ndarray, curves: np.ndarray) -> np.ndarray:
    """Return each subject's curve ``(n, m)`` minus its pre-onset trend, extended over every
    time."""
    fits = trend_fits(times, curves)
    return np.array(
        [curve - np.polyval(fit, times) for curve, fit in zip(curves, fits, strict=True)]
    )


def slopes_at_onset(times: np.ndarray, curves: np.ndarray) -> np.ndarray:
    """Return each subject's pre-onset trend's slope at t = 0, per s."""
    return trend_fits(times, curves)[:, -2]


def first_departure(times: np.ndarray, residual: np.ndarray) -> float:
    """Return the first t > 0 from which the CI of the mean ``residual (n, m)`` excludes 0 on the
    same side for ``HOLD_SECONDS``, all of it by ``DEPARTURE_LIMIT_SECONDS``; NaN when it never
    does. Further on, the trend is extrapolated further than it was fitted over."""
    sides = np.zeros(len(times))
    for index in range(len(times)):
        _, low, high, _ = interval(residual[:, index])
        sides[index] = 1 if low > 0 else -1 if high < 0 else 0
    after = np.flatnonzero(times > 0)
    for index in after:
        side = sides[index]
        span = (times >= times[index]) & (times <= times[index] + HOLD_SECONDS + 1e-9)
        last = min(times[-1], DEPARTURE_LIMIT_SECONDS)
        if side != 0 and times[index] + HOLD_SECONDS <= last + 1e-9 and np.all(sides[span] == side):
            return float(times[index])
    return float("nan")


def first_above(times: np.ndarray, curves: np.ndarray, reference: float) -> float:
    """Return the first t after ``reference`` whose paired CI of ``curves (n, m)`` at t minus at
    ``reference`` lies above 0; NaN when none does."""
    base = int(np.flatnonzero(np.isclose(times, reference))[0])
    for index in range(base + 1, len(times)):
        _, low, _, _ = interval(curves[:, index] - curves[:, base])
        if low > 0:
            return float(times[index])
    return float("nan")


def groups(results: Sequence[SubjectResult]) -> dict[str, list[int]]:
    """Return the rows of the 22 and of the six good-signal subjects."""
    six = set(DATASET.included or ())
    return {
        ALL: list(range(len(results))),
        SIX: [i for i, item in enumerate(results) if item.subject in six],
    }


def mean_rows(
    keys: Mapping[str, object], times: np.ndarray, stacked: np.ndarray
) -> list[dict[str, object]]:
    """Return a row per time of ``stacked (n, m)``: ``keys``, the time, mean, CI and n."""
    rows = []
    for index, t in enumerate(times):
        mean, low, high, n = interval(stacked[:, index])
        rows.append(
            {
                **keys,
                "t_seconds": round(float(t), 3),
                "mean": _round(mean),
                "ci_low": _round(low),
                "ci_high": _round(high),
                "n": n,
            }
        )
    return rows


def tables(results: Sequence[SubjectResult]) -> dict[str, list[dict[str, object]]]:
    """Return every CSV's rows from the subjects' results."""
    out: dict[str, list[dict[str, object]]] = {
        name: [] for name in ("modes", "recall", "decision", "average", "departures", "rq2")
    }
    by_group = groups(results)
    for label in CONFIGURATIONS:
        for group, rows in by_group.items():
            pick = [results[i] for i in rows]
            for scoring in ("every_window", "session"):
                stacked = np.array([r.modes[label][scoring] for r in pick])
                keys = {"configuration": label, "group": group, "scoring": scoring}
                out["modes"] += mean_rows(keys, MODE_TIMES, stacked)
            for index, name in enumerate((REST, TAP)):
                stacked = np.array([r.recall[label][:, index] for r in pick])
                keys = {"configuration": label, "group": group, "class": name}
                out["recall"] += mean_rows(keys, RECALL_TIMES, stacked)
            times = pick[0].decision_times
            per_class = np.array([r.decision[label] for r in pick])
            signals = {REST: per_class[:, :, 0], TAP: per_class[:, :, 1]}
            signals["difference"] = signals[TAP] - signals[REST]
            for name, stacked in signals.items():
                keys = {"configuration": label, "group": group, "class": name}
                out["decision"] += mean_rows(keys, times, stacked)
                out["departures"].append(
                    departure_row(f"P(tap) {label}", group, name, times, stacked)
                )
            curves = np.array([r.curve[label] for r in pick])
            out["rq2"] += rq2_rows(label, group, curves)
    for group, rows in by_group.items():
        pick = [results[i] for i in rows]
        times = pick[0].average_times
        for measure in ("hbo", "hbr"):
            per_class = np.array([r.average[measure] for r in pick])
            signals = {REST: per_class[:, :, 0], TAP: per_class[:, :, 1]}
            signals["difference"] = signals[TAP] - signals[REST]
            for name, stacked in signals.items():
                keys = {"measure": measure, "group": group, "class": name}
                out["average"] += mean_rows(keys, times, stacked)
                out["departures"].append(departure_row(measure, group, name, times, stacked))
    return out


def departure_row(
    what: str, group: str, name: str, times: np.ndarray, stacked: np.ndarray
) -> dict[str, object]:
    """Return the departure of ``stacked (n, m)`` from its pre-onset trend."""
    residual = residuals(times, stacked)
    slope, slope_low, slope_high, _ = interval(slopes_at_onset(times, stacked))
    row: dict[str, object] = {
        "signal": what,
        "group": group,
        "class": name,
        "trend_slope_at_0_per_s": _round(slope),
        "trend_slope_ci": f"{slope_low:.4f} to {slope_high:.4f}",
        "first_departure_seconds": _round(first_departure(times, residual)),
    }
    for at in RESIDUAL_AT:
        index = int(np.argmin(np.abs(times - at)))
        mean, low, high, _ = interval(residual[:, index])
        row[f"residual_{at:g}s"] = _round(mean)
        row[f"residual_{at:g}s_ci"] = f"{low:.4f} to {high:.4f}"
    return row


def rq2_rows(label: str, group: str, curves: np.ndarray) -> list[dict[str, object]]:
    """Return RQ2's onset rule from each reference time, and the time to peak of the mean."""
    means = curves.mean(axis=0)
    span = (CURVE_TIMES >= PEAK_SPAN[0]) & (CURVE_TIMES <= PEAK_SPAN[1])
    peak = int(np.flatnonzero(span)[np.argmax(means[span])])
    return [
        {
            "configuration": label,
            "group": group,
            "reference_seconds": reference,
            "level": _round(float(means[np.isclose(CURVE_TIMES, reference)][0])),
            "first_above_seconds": _round(first_above(CURVE_TIMES, curves, reference)),
            "peak_seconds": float(CURVE_TIMES[peak]),
            "peak_value": _round(float(means[peak])),
        }
        for reference in RULE_FROM
    ]


def sweep_column(t: float) -> str:
    """Return the column of ``selected.csv`` holding time ``t``: ``t-5`` … ``t+0`` … ``t+10``."""
    return f"t{round(t):+d}"


def check_against_sweep(
    results: Sequence[SubjectResult], chosen: Mapping[str, Configuration], path: Path
) -> int:
    """Raise ``ValueError`` unless the every-window curves at whole seconds equal the sweep's
    ``selected.csv`` at ``path`` (its ``SWEEP_POOL`` rows); return how many values were compared.
    An id is unique per model only, so rows are matched on both."""
    wanted = {(item.model, item.id): label for label, item in chosen.items()}
    sweep: dict[tuple[str, str, float], float] = {}
    with open(path, newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            found = (row["model"], row["configuration"])
            if found in wanted and row["pool"] == SWEEP_POOL:
                for t in CURVE_TIMES:
                    text = row[sweep_column(float(t))]
                    value = float(text) if text else float("nan")
                    sweep[(row["subject"], wanted[found], float(t))] = value
    compared = 0
    for result in results:
        for label in chosen:
            for t, value in zip(CURVE_TIMES, result.curve[label], strict=True):
                key = (result.subject, label, float(t))
                if key not in sweep:
                    raise ValueError(f"sub-{result.subject} {label} at {t:g} s: not in {path}")
                expected = sweep[key]
                if not np.isclose(value, expected, rtol=0, atol=1e-12, equal_nan=True):
                    raise ValueError(
                        f"sub-{result.subject} {label} at {t:g} s: {value} here, {expected} in the "
                        "sweep"
                    )
                compared += 1
    return compared


def main(arguments: Sequence[str] | None = None) -> int:
    """Score the configurations on the sweep's test split; write the CSVs and print the tables."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--n-jobs", type=int, default=4)
    options = parser.parse_args(arguments)
    state = tree_state(REPO_ROOT)
    chosen = configurations()
    splits = test_splits()
    results = Parallel(n_jobs=options.n_jobs)(
        delayed(score_subject)(split, chosen) for split in splits
    )
    compared = check_against_sweep(results, chosen, SWEEP_SELECTED)
    out = tables(results)
    options.out.mkdir(parents=True, exist_ok=True)
    for name, rows in out.items():
        with open(options.out / f"{name}.csv", "w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    with open(options.out / "pairs.csv", "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["subject", "measure", "pairs"])
        for result in results:
            for measure, pairs in result.pairs.items():
                writer.writerow([result.subject, measure, " ".join(pairs)])
    settings = {
        "dataset": DATASET.name,
        "split": "train run 1, score run 2 (the sweep's test)",
        "subjects": [split.subject for split in splits],
        "six": list(DATASET.included or ()),
        "configurations": {
            label: {"name": item.name, "values": dict(item.values)}
            for label, item in chosen.items()
        },
        "grid": f"rq4_sweep {OPEN_TEST}",
        "seed": SEED,
        "mode_times_seconds": MODE_TIMES.tolist(),
        "recall_times_seconds": RECALL_TIMES.tolist(),
        "decision_span_seconds": list(DECISION_SPAN),
        "average_span_seconds": list(AVERAGE_SPAN),
        "average_signal": f"{SIGNAL_OF}'s preset (with its common average reference), filtered tap",
        "trend_seconds": list(TREND_SECONDS),
        "trend_degree": TREND_DEGREE,
        "hold_seconds": HOLD_SECONDS,
        "departure_limit_seconds": DEPARTURE_LIMIT_SECONDS,
        "channels_per_measure": CHANNELS_PER_MEASURE,
        "response_seconds": list(RESPONSE_SECONDS),
        "pre_seconds": list(PRE_SECONDS),
        "rule_from_seconds": list(RULE_FROM),
        "checked_against": SWEEP_SELECTED.relative_to(REPO_ROOT).as_posix(),
        "checked_against_sweep_values": compared,
        "commit": state.commit,
        "dirty": state.dirty,
    }
    (options.out / "settings.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")
    print(f"Checked against the sweep's selected.csv: {compared} values identical")
    print(report(out))
    return 0


def report(out: Mapping[str, Sequence[Mapping[str, object]]]) -> str:
    """Return the record's tables as Markdown."""
    lines = ["Scoring modes, the 22 (mean, 95 % CI):", ""]
    columns = [
        f"{c}, {s.replace('_', ' ')}" for c in CONFIGURATIONS for s in ("every_window", "session")
    ]
    lines += ["| t (s) | " + " | ".join(columns) + " |", "|---:|" + "---|" * len(columns)]
    modes = {
        (r["configuration"], r["scoring"], r["t_seconds"]): r
        for r in out["modes"]
        if r["group"] == ALL
    }
    for t in MODE_TIMES:
        cells = [
            _cell(modes[(c, s, round(float(t), 3))])
            for c in CONFIGURATIONS
            for s in ("every_window", "session")
        ]
        lines.append(f"| {t:g} | " + " | ".join(cells) + " |")
    lines += [
        "",
        "Recall per class, chosen, every window scored:",
        "",
        "| t (s) | rest, 22 | tapping, 22 | rest, six | tapping, six |",
        "|---:|---|---|---|---|",
    ]
    recall = {
        (r["group"], r["class"], r["t_seconds"]): r
        for r in out["recall"]
        if r["configuration"] == "chosen"
    }
    for t in RECALL_TIMES:
        key = round(float(t), 3)
        cells = [_cell(recall[(g, c, key)]) for g in (ALL, SIX) for c in (REST, TAP)]
        lines.append(f"| {t:g} | " + " | ".join(cells) + " |")
    lines += ["", "Departure from the pre-onset trend:", ""]
    header = list(out["departures"][0])
    lines += ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(r[h]) for h in header) + " |" for r in out["departures"]]
    lines += ["", "RQ2's onset rule and the time to peak (every window scored, 1 s grid):", ""]
    header = list(out["rq2"][0])
    lines += ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(r[h]) for h in header) + " |" for r in out["rq2"]]
    return "\n".join(lines)


def _cell(row: Mapping[str, object]) -> str:
    mean = row["mean"]
    if not isinstance(mean, float) or not np.isfinite(mean):
        return "–"
    return f"{mean:.3f} ({float(row['ci_low']):.3f}–{float(row['ci_high']):.3f})"


def _round(value: float) -> float:
    return round(float(value), 6) if np.isfinite(value) else float("nan")


if __name__ == "__main__":
    raise SystemExit(main())
