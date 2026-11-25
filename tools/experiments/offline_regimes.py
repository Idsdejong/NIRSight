"""What zero-phase filtering and random k-fold add to rest vs tap, against causal replay (step 4).

    uv run python -m tools.experiments.offline_regimes \\
        --out reports/experiments/data/offline-regimes-rest-vs-tap --n-jobs 4

The RQ4 sweep's open-access choice (``CONFIGURATION``) on finger-tapping-2025's test subjects,
under four regimes, with nothing retuned (``reports/experiments/offline-regimes-rest-vs-tap.md``):

1. ``causal``: the sweep's test, train run 1 → score run 2, through ``predict_causal``. It must
   reproduce the sweep's ``selected.csv`` exactly at the sweep's times (``SWEEP_TIMES``), or
   nothing is written.
2. ``zero_phase``: the same split, with the band-pass run forwards and backwards over each whole
   run (``sosfiltfilt``) in place of the causal filter, followed by the same common-average
   reference (``ZeroPhaseCache``).
3. ``kfold``: causal filtering; the labelled windows of runs 1 and 2 pooled into a stratified,
   seeded 10-fold split; every window predicted by the model of its own fold
   (``kfold_predictions``); both runs' trials scored and pooled (``pooled_trial_scores``).
4. ``both``: zero-phase filtering and random k-fold together.

The program's causal pipeline isn't changed: the zero-phase signal is built from the program's
own ``hb`` tap, and a guard checks that the causal filter and the common-average reference rerun
on that tap give the program's ``filtered`` tap exactly, so only that filter is replaced.

Writes ``settings.json``, ``subjects.csv``, ``curves-regimes.csv``, ``over-time.csv``,
``comparisons.csv`` and ``numbers.tex`` (through ``paper_numbers``), and prints the record's
tables.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np
from joblib import Parallel, delayed
from scipy.signal import sosfiltfilt
from sklearn.model_selection import StratifiedKFold

from fnirs_analyses.classify.model import NO_CLASS, Model
from fnirs_analyses.classify.predictions import Predictions
from fnirs_analyses.classify.scoring import (
    TRIAL_TIMES_SECONDS,
    TrialScores,
    score_trials,
    selection_objective,
)
from fnirs_analyses.core.history import History
from fnirs_analyses.processing.common_average import CommonAverage
from fnirs_analyses.processing.filters import BandPassParams, SosFilter, bandpass_sos
from fnirs_analyses.processing.pipeline import Tap
from fnirs_analyses.processing.presets import Preset
from fnirs_analyses.session.preparation import PreparedRun
from fnirs_analyses.session.view_pipeline import ViewPipeline
from tools.datasets.finger_tapping import TAPS_PER_GROUP
from tools.experiments.paper_numbers import NamedNumber, write_numbers
from tools.experiments.results import tree_state
from tools.experiments.signal_cache import SignalCache, signal_key
from tools.experiments.splits import ALL_TRIALS, Split, between_runs_split
from tools.experiments.subject_statistics import (
    Summary,
    bootstrap_interval,
    holm,
    summarize,
    wilcoxon_test,
)
from tools.experiments.sweep import Configuration, predict_causal
from tools.experiments.sweep_dataset import DATASETS, TEST, stage_splits
from tools.training.training import EstimatorFactory, RecordingWindows, TrainingSetup, fit

REPO_ROOT = Path(__file__).resolve().parents[2]
# EDIT THESE CONSTANTS
DATASET = DATASETS["finger-tapping-2025"]
UNIT = "open-test"  # the RQ4 sweep's unit whose grid holds the choice
CONFIGURATION = "L1-logistic-d3db289f1a"  # the sweep's open-access overall choice
SWEEP_POOL = "overall"  # its rows in the sweep's selected.csv
SEED = 0  # the sweep's: estimators, folds and the bootstrap
FOLDS = 10
CAUSAL, ZERO_PHASE, KFOLD, BOTH = "causal", "zero_phase", "kfold", "both"
REGIMES = (CAUSAL, ZERO_PHASE, KFOLD, BOTH)
CURVE_TIMES = np.arange(-5.0, 11.0)  # what is reported
SWEEP_TIMES = np.arange(-5.0, 11.0)  # what the sweep's selected.csv holds, and is compared
LONGEST_WINDOW = 10.0  # the sweep's grid's W_max, which sets the trials
SWEEP_TEST = REPO_ROOT / "reports" / "experiments" / "data" / "rq4-sweep" / UNIT
METRICS = {"objective": None, "at_3s": 3.0, "at_6s": 6.0}  # None: the mean over t = 1–10 s
ALL, GOOD = "all", "good"
EARLY_SECONDS, LATE_SECONDS = (1.0, 4.0), (5.0, 10.0)  # R7's comparison, fixed in the plan


# --- Zero-phase filtering ---------------------------------------------------------------------


def zero_phase(sos: np.ndarray, values: np.ndarray) -> np.ndarray:
    """Return each column of ``values (k, c)`` run forwards and backwards through ``sos``.

    As the causal filter skips non-finite samples, a column's finite samples are filtered together
    and its non-finite ones stay NaN; a column without finite samples is all NaN. scipy's default
    padding is used.
    """
    out = np.full(values.shape, np.nan)
    finite = np.isfinite(values)
    for column in range(values.shape[1]):
        rows = finite[:, column]
        if rows.any():
            out[rows, column] = sosfiltfilt(sos, values[rows, column])
    return out


AFTER_BEER_LAMBERT = (("butterworth", "standard"), ("common_average", "standard"))


def band_pass_of(preset: Preset) -> BandPassParams:
    """Return the band-pass of a preset whose stages after Beer–Lambert are exactly the standard
    Butterworth band-pass and then the standard common-average reference
    (``AFTER_BEER_LAMBERT``); raise ``ValueError`` for any other preset, since the zero-phase
    regime would then change more than that filter."""
    stages = [item for item in preset.stages if item.enabled]
    kinds = [item.kind for item in stages]
    if "beer_lambert" not in kinds:
        raise ValueError(f"Preset '{preset.name}' has no Beer–Lambert stage")
    after = stages[kinds.index("beer_lambert") + 1 :]
    if tuple((item.kind, item.method) for item in after) != AFTER_BEER_LAMBERT:
        raise ValueError(
            f"Preset '{preset.name}' has {[item.label for item in after]} after Beer–Lambert; "
            "the zero-phase regime needs the standard band-pass, then the common average"
        )
    params = after[0].params
    if not isinstance(params, BandPassParams):
        raise ValueError(f"Preset '{preset.name}': its band-pass has params {params!r}")
    return params


class ZeroPhaseSignal:
    """A processed run whose ``filtered`` tap is the zero-phase band-pass of the program's ``hb``
    tap, followed by the same common-average reference; the other taps are the program's. It
    stands in for a ``ViewPipeline`` in ``cut_windows``, which reads ``pipeline`` and
    ``history``. The reference uses each sample alone, so it has no state to replay.

    Building it raises ``ValueError`` unless the causal filter and the reference, rerun on the
    ``hb`` tap, give the program's ``filtered`` tap exactly: only that filter is replaced.
    """

    def __init__(self, causal: ViewPipeline) -> None:
        self.pipeline = causal.pipeline
        self._causal = causal
        sos = bandpass_sos(band_pass_of(self.pipeline.preset), self.pipeline.context.sfreq)
        hb = causal.history("hb")
        info = self.pipeline.tap("hb")
        reference = CommonAverage(info)
        one_way = SosFilter(sos, info.channels, info.unit).process(hb.times, hb.values)
        again = reference.process(hb.times, one_way)
        if not np.array_equal(again, causal.history("filtered").values, equal_nan=True):
            raise ValueError(
                "The causal band-pass and common average rerun on the hb tap aren't the "
                "filtered tap"
            )
        self.sos = sos
        self._filtered = History(hb.n_channels, max(1, len(hb)))
        self._filtered.append(hb.times, reference.process(hb.times, zero_phase(sos, hb.values)))

    def history(self, tap: Tap) -> History:
        """Return a tap's history: the zero-phase one for ``filtered``, else the program's."""
        return self._filtered if tap == "filtered" else self._causal.history(tap)


class ZeroPhaseCache(SignalCache):
    """A subject's runs with the zero-phase signal, sharing the causal cache's prepared runs and
    processed signals; windows are cut from the zero-phase ``filtered`` tap."""

    def __init__(self, causal: SignalCache) -> None:
        super().__init__()
        self._causal = causal
        self._zero: dict[tuple[object, ...], ZeroPhaseSignal] = {}

    def prepared(self, path: Path, setup: TrainingSetup) -> PreparedRun:
        """Return the causal cache's prepared run: preparation has no filter."""
        return self._causal.prepared(path, setup)

    def signal(self, path: Path, setup: TrainingSetup) -> ZeroPhaseSignal:  # type: ignore[override]
        """Return the run with its band-pass zero-phase, built on the causal cache's signal."""
        key = (path, *signal_key(setup))
        if key not in self._zero:
            self._zero[key] = ZeroPhaseSignal(self._causal.signal(path, setup))
        return self._zero[key]


# --- Random k-fold ----------------------------------------------------------------------------


def fold_of(classes: np.ndarray, folds: int, seed: int) -> np.ndarray:
    """Return each window's fold, ``(m,)`` int from 0: a stratified, shuffled split of the windows
    with a class (``classes != NO_CLASS``), seeded; a window without a class gets fold 0."""
    labelled = np.flatnonzero(classes != NO_CLASS)
    result = np.zeros(len(classes), dtype=np.int64)
    splitter = StratifiedKFold(n_splits=folds, shuffle=True, random_state=seed)
    for number, (_, test) in enumerate(splitter.split(labelled, classes[labelled])):
        result[labelled[test]] = number
    return result


def subset(windows: RecordingWindows, keep: np.ndarray) -> RecordingWindows:
    """Return the windows where ``keep (m,)`` is True."""
    return replace(
        windows,
        ends=windows.ends[keep],
        features=windows.features[keep],
        classes=windows.classes[keep],
        in_trial=windows.in_trial[keep],
    )


def estimator_factory(configuration: Configuration) -> EstimatorFactory:
    """Return the configuration's estimator with its parameters; raise ``ValueError`` for one
    that tunes itself, whose inner folds this regime doesn't define."""
    if configuration.inner_grid:
        raise ValueError(f"{configuration.name} tunes itself; the k-fold regime can't fit it")

    def build(seed: int) -> object:
        estimator = configuration.factory(seed)
        if configuration.parameters:
            estimator.set_params(**configuration.parameters)
        return estimator

    return build


def kfold_predictions(
    runs: Sequence[RecordingWindows], configuration: Configuration, name: str, seed: int
) -> tuple[list[Predictions], list[np.ndarray]]:
    """Return every window's prediction in each of ``runs``, and each window's fold.

    The runs' windows are pooled in order and split by ``fold_of``; a model is fitted on each
    fold's complement of labelled windows and predicts the windows of its fold, so no window is
    predicted by a model that trained on it.
    """
    sizes = [len(run.ends) for run in runs]
    folds = fold_of(np.concatenate([run.classes for run in runs]), FOLDS, seed)
    per_run = np.split(folds, np.cumsum(sizes)[:-1])
    factory = estimator_factory(configuration)
    setup = configuration.setup
    probabilities = [np.full((size, len(setup.classes)), np.nan) for size in sizes]
    for number in range(FOLDS):
        train = [
            subset(run, (fold != number) & (run.classes != NO_CLASS))
            for run, fold in zip(runs, per_run, strict=True)
        ]
        model: Model = fit(
            train, setup, f"{name}-fold-{number + 1}", configuration.model, factory, seed
        )
        for run, fold, out in zip(runs, per_run, probabilities, strict=True):
            here = fold == number
            if here.any():
                out[here] = model.predict_proba(run.features[here])
    predictions = []
    for run, out in zip(runs, probabilities, strict=True):
        unknown = np.full(len(run.ends), np.nan)
        predictions.append(Predictions(run.ends, out, unknown, unknown))
    return predictions, per_run


def pooled_trial_scores(parts: Sequence[TrialScores]) -> TrialScores:
    """Return the trials of ``parts``, each scored on its own run, as one curve: per class and
    time, the right trials over the counted ones of every part, as ``score_trials`` computes."""
    times = parts[0].times_seconds
    for part in parts[1:]:
        if not np.array_equal(part.times_seconds, times) or part.chance != parts[0].chance:
            raise ValueError("Pooled trial scores need one time grid and one class set")
    n_classes = parts[0].recall.shape[1]
    expected = np.concatenate([part.expected for part in parts])
    predicted = np.vstack([part.predicted for part in parts])
    counted = np.zeros((len(times), n_classes), dtype=np.int64)
    right = np.zeros((len(times), n_classes), dtype=np.int64)
    for index in range(n_classes):
        of_class = predicted[expected == index]
        counted[:, index] = np.sum(of_class != NO_CLASS, axis=0)
        right[:, index] = np.sum(of_class == index, axis=0)
    recall = np.full(counted.shape, np.nan)
    present = counted > 0
    recall[present] = right[present] / counted[present]
    n_present = present.sum(axis=1)
    balanced = np.full(len(times), np.nan)
    some = n_present > 0
    balanced[some] = np.nansum(recall[some], axis=1) / n_present[some]
    return TrialScores(
        times,
        np.concatenate([part.onsets for part in parts]),
        expected,
        predicted,
        balanced,
        recall,
        counted.sum(axis=1),
        parts[0].chance,
    )


def unlabelled_cells(predictions: Predictions, classes: np.ndarray, curve: TrialScores) -> int:
    """Return how many (trial, t) cells of ``curve`` were scored on a window without a class."""
    moments = curve.onsets[:, None] + curve.times_seconds
    latest = np.searchsorted(predictions.ends, moments, side="right") - 1
    counted = curve.predicted != NO_CLASS
    return int(np.sum(classes[latest[counted]] == NO_CLASS))


# --- One subject ------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class SubjectResult:
    """One subject's curve under each regime, and what the k-fold regimes scored on.

    - ``curves``: ``{regime: TrialScores}`` on ``TRIAL_TIMES_SECONDS``.
    - ``trials``: ``{regime: trials scored}``.
    - ``unlabelled``: ``{regime: (trial, t) cells scored on a window without a class}``, the
      k-fold regimes only.
    - ``run_two``: ``{regime: TrialScores}``, the k-fold regimes' curve over run 2's trials alone,
      the trials causal replay scores, from the same predictions (a sensitivity check).
    """

    subject: str
    curves: Mapping[str, TrialScores]
    trials: Mapping[str, int]
    unlabelled: Mapping[str, int]
    run_two: Mapping[str, TrialScores] = field(default_factory=dict)


def score_subject(split: Split, configuration: Configuration, longest: float) -> SubjectResult:
    """Return one subject's curves under the four regimes."""
    setup = configuration.setup
    causal = SignalCache()
    caches = {CAUSAL: causal, ZERO_PHASE: ZeroPhaseCache(causal)}
    run_1 = between_runs_split(split.subject, split.test, split.train.path, TAPS_PER_GROUP, longest)
    trials = {
        split.train.path: run_1.test_trials[ALL_TRIALS],
        split.test: split.test_trials[ALL_TRIALS],
    }
    curves: dict[str, TrialScores] = {}
    counts: dict[str, int] = {}
    unlabelled: dict[str, int] = {}
    run_two: dict[str, TrialScores] = {}
    for regime, signals in caches.items():
        output = predict_causal(split, configuration, signals, SEED)
        curves[regime] = score_trials(
            output.predictions,
            setup.classes,
            split.test_trials[ALL_TRIALS],
            TRIAL_TIMES_SECONDS,
            within_trial=False,
        )
        counts[regime] = len(curves[regime].onsets)
    for regime, signals in ((KFOLD, causal), (BOTH, caches[ZERO_PHASE])):
        paths = (split.train.path, split.test)
        runs = [signals.windows(path, setup) for path in paths]
        name = f"sub-{split.subject}-{regime}-{configuration.name}"
        predictions, _ = kfold_predictions(runs, configuration, name, SEED)
        parts = [
            score_trials(
                found, setup.classes, trials[path], TRIAL_TIMES_SECONDS, within_trial=False
            )
            for found, path in zip(predictions, paths, strict=True)
        ]
        curves[regime] = pooled_trial_scores(parts)
        run_two[regime] = parts[1]
        counts[regime] = len(curves[regime].onsets)
        unlabelled[regime] = sum(
            unlabelled_cells(found, run.classes, part)
            for found, run, part in zip(predictions, runs, parts, strict=True)
        )
    return SubjectResult(split.subject, curves, counts, unlabelled, run_two)


# --- Checks against the sweep -----------------------------------------------------------------


def sweep_curves(path: Path, configuration: Configuration) -> dict[tuple[str, float], float]:
    """Return the sweep's test curve of ``configuration`` from its ``selected.csv`` (a row per
    pool and subject, a column ``t-5`` … ``t+10`` per time), by ``(subject, t)`` at
    ``SWEEP_TIMES``."""
    found = {}
    with open(path, newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            if (row["pool"], row["model"], row["configuration"]) == (
                SWEEP_POOL,
                configuration.model,
                configuration.id,
            ):
                for t in SWEEP_TIMES:
                    found[(row["subject"], float(t))] = float(row[f"t{int(t):+d}"])
    return found


def check_reproduces(
    results: Sequence[SubjectResult], wanted: Mapping[tuple[str, float], float]
) -> int:
    """Raise ``ValueError`` unless the causal regime's curves equal ``wanted`` exactly, at every
    subject and every time of ``SWEEP_TIMES`` (the sweep's), with none missing; return how many
    values were compared."""
    times = {float(t) for t in SWEEP_TIMES}
    found = {
        (result.subject, float(t)): float(value)
        for result in results
        for t, value in zip(
            result.curves[CAUSAL].times_seconds,
            result.curves[CAUSAL].balanced_accuracy,
            strict=True,
        )
        if float(t) in times
    }
    if set(found) != set(wanted):
        raise ValueError(f"The causal regime has {len(found)} values, the sweep {len(wanted)}")
    differ = [
        key
        for key, value in found.items()
        if not (value == wanted[key] or (np.isnan(value) and np.isnan(wanted[key])))
    ]
    if differ:
        raise ValueError(f"{len(differ)} causal values differ from the sweep's, e.g. {differ[0]}")
    return len(found)


# --- Tables -----------------------------------------------------------------------------------


def metric(curve: TrialScores, name: str) -> float:
    """Return a metric of ``METRICS`` from a curve."""
    at = METRICS[name]
    if at is None:
        return selection_objective(curve)
    return float(curve.balanced_accuracy[np.flatnonzero(np.isclose(curve.times_seconds, at))[0]])


def subject_rows(results: Sequence[SubjectResult], good: set[str]) -> list[dict[str, object]]:
    """Return a row per subject and regime: the metrics and their differences from causal."""
    rows = []
    for result in results:
        causal = {name: metric(result.curves[CAUSAL], name) for name in METRICS}
        for regime in REGIMES:
            values = {name: metric(result.curves[regime], name) for name in METRICS}
            rows.append(
                {
                    "subject": result.subject,
                    "included": "yes" if result.subject in good else "no",
                    "regime": regime,
                    "trials": result.trials[regime],
                    **values,
                    **{f"{name}_minus_causal": values[name] - causal[name] for name in METRICS},
                }
            )
    return rows


def curve_rows(results: Sequence[SubjectResult], good: set[str]) -> list[dict[str, object]]:
    """Return a row per subject, regime and reported t: the balanced accuracy, its trials and
    the difference from causal."""
    rows = []
    for result in results:
        causal = result.curves[CAUSAL]
        for regime in REGIMES:
            curve = result.curves[regime]
            for t in CURVE_TIMES:
                index = int(np.flatnonzero(np.isclose(curve.times_seconds, t))[0])
                rows.append(
                    {
                        "subject": result.subject,
                        "included": "yes" if result.subject in good else "no",
                        "regime": regime,
                        "t_seconds": float(t),
                        "balanced_accuracy": float(curve.balanced_accuracy[index]),
                        "trials": int(curve.n_trials[index]),
                        "minus_causal": float(
                            curve.balanced_accuracy[index] - causal.balanced_accuracy[index]
                        ),
                    }
                )
    return rows


def group_rows(rows: Sequence[Mapping[str, object]], group: str) -> list[Mapping[str, object]]:
    """Return the rows of a group: every subject, or the included ones."""
    return [row for row in rows if group == ALL or row["included"] == "yes"]


def over_time_rows(curves: Sequence[Mapping[str, object]]) -> list[dict[str, object]]:
    """Return per group, regime and t: the mean curve and the paired difference from causal, each
    with its t-based CI."""
    rows = []
    for group in (ALL, GOOD):
        picked = group_rows(curves, group)
        for regime in REGIMES:
            for t in CURVE_TIMES:
                at = [r for r in picked if r["regime"] == regime and r["t_seconds"] == float(t)]
                level = summarize([float(r["balanced_accuracy"]) for r in at])
                difference = [float(r["minus_causal"]) for r in at]
                row: dict[str, object] = {
                    "group": group,
                    "regime": regime,
                    "t_seconds": float(t),
                    "n": level.n,
                    "mean": level.mean,
                    "ci_low": level.ci_low,
                    "ci_high": level.ci_high,
                }
                if regime == CAUSAL:
                    row.update(difference_mean=0.0, difference_ci_low=0.0, difference_ci_high=0.0)
                else:
                    gap = summarize(difference)
                    row.update(
                        difference_mean=gap.mean,
                        difference_ci_low=gap.ci_low,
                        difference_ci_high=gap.ci_high,
                    )
                rows.append(row)
    return rows


def comparison_rows(subjects: Sequence[Mapping[str, object]]) -> list[dict[str, object]]:
    """Return regimes 2–4 against causal per group and metric, with Holm's p over the three
    comparisons on the objective within each group."""
    rows = []
    for group in (ALL, GOOD):
        picked = group_rows(subjects, group)
        family = {}
        for regime in REGIMES[1:]:
            for name in METRICS:
                values = np.array(
                    [float(r[f"{name}_minus_causal"]) for r in picked if r["regime"] == regime]
                )
                summary = summarize(values)
                boot = bootstrap_interval(values, SEED)
                p = wilcoxon_test(values).p_value
                rows.append(
                    {
                        "group": group,
                        "comparison": f"{regime} minus causal",
                        "metric": name,
                        "n": summary.n,
                        "mean": summary.mean,
                        "sd": summary.sd,
                        "ci_low": summary.ci_low,
                        "ci_high": summary.ci_high,
                        "bootstrap_low": boot.low,
                        "bootstrap_high": boot.high,
                        "p": p,
                        "p_holm": "",
                    }
                )
                if name == "objective":
                    family[f"{regime} minus causal"] = p
        adjusted = holm(family)
        for row in rows:
            if row["group"] == group and row["metric"] == "objective":
                row["p_holm"] = adjusted[str(row["comparison"])]
    return rows


# --- Numbers ----------------------------------------------------------------------------------

REGIME_WORDS = {CAUSAL: "Causal", ZERO_PHASE: "ZeroPhase", KFOLD: "KFold", BOTH: "Both"}
GROUP_WORDS = {ALL: "All", GOOD: "Good"}
METRIC_WORDS = {"objective": "Objective", "at_3s": "AtThree", "at_6s": "AtSix"}
SUBJECTS_FILE = "subjects.csv"
COMPARISONS_FILE = "comparisons.csv"


def numbers() -> list[NamedNumber]:
    """Return T2's numbers: each regime's level, and regimes 2–4 minus causal, for both groups."""
    found = []
    for regime, regime_word in REGIME_WORDS.items():
        for group, group_word in GROUP_WORDS.items():
            where = {"regime": regime} if group == ALL else {"regime": regime, "included": "yes"}
            for name, metric_word in METRIC_WORDS.items():
                stem = f"regimes{regime_word}{group_word}{metric_word}"
                for statistic, word in (
                    ("mean", "Mean"),
                    ("sd", "Sd"),
                    ("ci_low", "CiLow"),
                    ("ci_high", "CiHigh"),
                ):
                    found.append(
                        NamedNumber(f"{stem}{word}", SUBJECTS_FILE, where, name, statistic)
                    )
                if regime == CAUSAL:
                    continue
                statistics = [("mean", "Mean"), ("ci_low", "CiLow"), ("ci_high", "CiHigh")]
                if name == "objective":
                    statistics += [
                        ("bootstrap_low", "BootstrapLow"),
                        ("bootstrap_high", "BootstrapHigh"),
                        ("wilcoxon_p", "P"),
                    ]
                gain = f"regimes{regime_word}Gain{group_word}{metric_word}"
                for statistic, word in statistics:
                    found.append(
                        NamedNumber(
                            f"{gain}{word}", SUBJECTS_FILE, where, f"{name}_minus_causal", statistic
                        )
                    )
                if name == "objective":
                    found.append(
                        NamedNumber(
                            f"{gain}HolmP",
                            COMPARISONS_FILE,
                            {
                                "group": group,
                                "comparison": f"{regime} minus causal",
                                "metric": name,
                            },
                            "p_holm",
                        )
                    )
    return found


# --- The record's tables ----------------------------------------------------------------------


def report(
    subjects: Sequence[Mapping[str, object]],
    comparisons: Sequence[Mapping[str, object]],
    over_time: Sequence[Mapping[str, object]],
) -> str:
    """Return the record's tables as Markdown."""
    lines = [
        "Each regime, mean (t-based 95 % CI) over subjects; SD of the mean over 1–10 s:",
        "",
        "| Regime | Group | n | Mean over 1–10 s | SD | t = 3 s | t = 6 s |",
        "|---|---|---:|---|---:|---|---|",
    ]
    for regime in REGIMES:
        for group in (ALL, GOOD):
            picked = [r for r in group_rows(subjects, group) if r["regime"] == regime]
            cells = [summarize([float(r[name]) for r in picked]) for name in METRICS]
            lines.append(
                f"| {regime} | {group} | {cells[0].n} | {_ci(cells[0])} | {cells[0].sd:.3f} | "
                f"{_ci(cells[1])} | {_ci(cells[2])} |"
            )
    lines += [
        "",
        "Regimes 2–4 minus causal, paired per subject; Wilcoxon two-sided; Holm over the three "
        "comparisons on the mean over 1–10 s within each group:",
        "",
        "| Comparison | Group | Metric | Mean difference | t 95 % CI | Bootstrap 95 % CI | p | "
        "p (Holm) |",
        "|---|---|---|---:|---|---|---:|---:|",
    ]
    for row in comparisons:
        holm_p = row["p_holm"]
        lines.append(
            f"| {row['comparison']} | {row['group']} | {row['metric']} | {row['mean']:+.3f} | "
            f"{row['ci_low']:+.3f} to {row['ci_high']:+.3f} | "
            f"{row['bootstrap_low']:+.3f} to {row['bootstrap_high']:+.3f} | {row['p']:.3f} | "
            + (f"{holm_p:.3f}" if holm_p != "" else "–")
            + " |"
        )
    for group in (ALL, GOOD):
        lines += [
            "",
            f"Paired difference from causal against time since onset, {group}: mean (t 95 % CI); "
            "causal's own curve first:",
            "",
            "| t (s) | causal | zero_phase − causal | kfold − causal | both − causal |",
            "|---:|---|---|---|---|",
        ]
        for t in CURVE_TIMES:
            at = {r["regime"]: r for r in over_time if r["group"] == group and r["t_seconds"] == t}
            cells = [
                f"{at[CAUSAL]['mean']:.3f} ({at[CAUSAL]['ci_low']:.3f} to "
                f"{at[CAUSAL]['ci_high']:.3f})"
            ]
            cells += [
                f"{at[r]['difference_mean']:+.3f} ({at[r]['difference_ci_low']:+.3f} to "
                f"{at[r]['difference_ci_high']:+.3f})"
                for r in REGIMES[1:]
            ]
            lines.append(f"| {t:g} | " + " | ".join(cells) + " |")
    lines += ["", "R7: mean paired difference from causal over t = 1–4 s and 5–10 s:", ""]
    lines += ["| Regime | Group | 1–4 s | 5–10 s |", "|---|---|---:|---:|"]
    for regime in REGIMES[1:]:
        for group in (ALL, GOOD):
            parts = []
            for span in (EARLY_SECONDS, LATE_SECONDS):
                values = [
                    float(r["difference_mean"])
                    for r in over_time
                    if r["group"] == group
                    and r["regime"] == regime
                    and span[0] <= float(r["t_seconds"]) <= span[1]
                ]
                parts.append(f"{np.mean(values):+.3f}")
            lines.append(f"| {regime} | {group} | {parts[0]} | {parts[1]} |")
    return "\n".join(lines)


def _ci(summary: Summary) -> str:
    return f"{summary.mean:.3f} ({summary.ci_low:.3f} to {summary.ci_high:.3f})"


def write_csv(path: Path, rows: Sequence[Mapping[str, object]]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


# --- Main -------------------------------------------------------------------------------------


def configuration_and_splits() -> tuple[Configuration, list[Split], float]:
    """Return the chosen configuration from the sweep's grid of ``UNIT``, the sweep's test splits
    cut for that grid's longest window, and that window. Raise ``ValueError`` unless the
    sweep's dataset, times and W_max are this tool's."""
    # Imported here: rq4_sweep imports the scheme records, which import this module.
    from tools.experiments import rq4_sweep

    if (
        rq4_sweep.OPEN_DATASET != DATASET
        or not np.array_equal(rq4_sweep.TIMES, SWEEP_TIMES)
        or rq4_sweep.LONGEST_WINDOW != LONGEST_WINDOW
    ):
        raise ValueError("The RQ4 sweep's dataset, times or W_max aren't this tool's")
    configurations = rq4_sweep.unit_configurations(UNIT)
    (configuration,) = [item for item in configurations if item.name == CONFIGURATION]
    return configuration, stage_splits(DATASET, TEST, LONGEST_WINDOW), LONGEST_WINDOW


def main(arguments: Sequence[str] | None = None) -> int:
    """Score the four regimes; write the record's files if the causal one reproduces the sweep."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--n-jobs", type=int, default=4)
    options = parser.parse_args(arguments)
    out = options.out
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"{out} isn't empty; a record is never overwritten")
    state = tree_state(REPO_ROOT)  # before the run: what it writes must not count
    configuration, splits, longest = configuration_and_splits()
    print(f"{DATASET.name}: {configuration.name}, {len(splits)} subjects, 4 regimes", flush=True)
    results = Parallel(n_jobs=options.n_jobs, verbose=5)(
        delayed(score_subject)(split, configuration, longest) for split in splits
    )
    compared = check_reproduces(results, sweep_curves(SWEEP_TEST / "selected.csv", configuration))
    print(f"The causal regime equals the sweep's selected.csv: {compared} values", flush=True)
    good = set(DATASET.included or ())
    subjects = subject_rows(results, good)
    curves = curve_rows(results, good)
    over_time = over_time_rows(curves)
    comparisons = comparison_rows(subjects)
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / SUBJECTS_FILE, subjects)
    write_csv(out / "curves-regimes.csv", curves)
    write_csv(out / "over-time.csv", over_time)
    write_csv(out / COMPARISONS_FILE, comparisons)
    settings = {
        "dataset": DATASET.name,
        "configuration": {"name": configuration.name, "values": dict(configuration.values)},
        "sweep_unit": UNIT,
        "regimes": list(REGIMES),
        "split": "train run 1, score run 2 (the sweep's test); k-fold: runs 1 and 2 pooled",
        "folds": FOLDS,
        "fold_rule": "StratifiedKFold(shuffle=True, random_state=seed) over the labelled windows "
        "of runs 1 and 2, in time order, run 1 first; a window without a class gets fold 1",
        "zero_phase": "scipy.signal.sosfiltfilt of the hb tap, the causal band-pass's sections, "
        "default padding, per channel over its finite samples; then the preset's common-average "
        "reference, as in the causal pipeline",
        "first_trial_offset_seconds": longest - 0.5,
        "seed": SEED,
        "times_seconds": CURVE_TIMES.tolist(),
        "subjects": [split.subject for split in splits],
        "good": sorted(good),
        "trials": {r.subject: dict(r.trials) for r in results},
        "kfold_cells_on_windows_without_a_class": {r.subject: dict(r.unlabelled) for r in results},
        "causal_equals_sweep_values": compared,
        "causal_equals_sweep_times_seconds": SWEEP_TIMES.tolist(),
        "sweep_record": SWEEP_TEST.relative_to(REPO_ROOT).as_posix(),
        "commit": state.commit,
        "dirty": state.dirty,
    }
    (out / "settings.json").write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    write_numbers(out / "numbers.tex", out, numbers())
    print(report(subjects, comparisons, over_time))
    print(f"Written to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
