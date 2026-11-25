"""RQ4's sweep: every dataset chooses its own configuration (``reports/sweep-plan.md``).

On every machine, from a clean checkout of one commit (``--with`` adds the bucket's client):

    uv run --with google-cloud-storage python -m tools.experiments.rq4_sweep data --bucket B
    uv run --with google-cloud-storage python -m tools.experiments.rq4_sweep run --bucket B \
        --unit open-develop --unit own-balanced --unit own-fixed --n-jobs 16 --name pc

Then, on one machine:

    uv run --with google-cloud-storage python -m tools.experiments.rq4_sweep fetch --bucket B
    uv run python -m tools.experiments.rq4_sweep collect --unit open-develop  (and each unit)
    uv run python -m tools.experiments.rq4_sweep numbers  (the record's tables and numbers.tex)

Without ``--bucket``, ``run`` keeps its queue in ``--out`` on this machine alone.
``calibrate --n-jobs 8`` times a sample of jobs and estimates the sweep.

**Units.** One unit is one dataset's part that is run and collected on its own:

- ``open-develop``: finger-tapping-2025's development splits (run 1 → 3 and 3 → 1 of the 16 with
  three runs). Its collected record's ``chosen.csv`` is the choice, per model and overall, with the
  delay tie-breaker (``selection.choose``).
- ``open-test``: its test split (run 1 → 2 of all 22), scored once. ``collect`` refuses it until
  the development record is committed, and reports the committed choice's test scores.
- ``own-balanced`` (sub-02, 5 runs) and ``own-fixed`` (sub-03, 4 runs): nested leave one run out.
  For every configuration, a model is fitted on each run set without one run (the plain
  leave-one-run-out fits, which are also the outer fits) and without two runs (the inner fits).
  A set without runs j and k predicts both, so the balanced order needs 15 fits per
  configuration and the fixed order 10. ``collect`` chooses, for each graded run k, the
  configuration with the best objective over the other runs' inner held-out runs pooled, then
  grades run k with its plain fit: run k never helps choose the configuration that grades it.

**Jobs and the queue.** A job is one subject (or own recording) under at most
``JOB_CONFIGURATIONS`` configurations that share one input: the same processed signal, quality
thresholds, measures, features and windows (``signal_cache.cut_key``). Its signal is processed and
cut once, and every label delay, training window choice, feature count kept and model reuses it.
Machines share the jobs through a queue (``rq4_queue.py``): each takes the costliest job nobody
holds, uploads its result when it finishes, and takes over the jobs of a machine that stopped.
Each result holds the commit it ran at, and the queue refuses a machine at another commit.

**Failures.** A configuration that can't be fitted on a split or fold (no training window within
one trial for a 10 s window in a 10 s trial) is scored NaN there, with the error kept. It can't be
chosen on that unit: on the open-access dataset when it fails on any split, on an own recording
when it fails in any fold of the choice.

**Identity.** On the open-access units, ``REPLAYS`` seeded split × configuration pairs are replayed
in a headless session and must match exactly (``sweep.replay_pair``).

``calibrate`` times a seeded sample of jobs of each unit on its first subject and estimates the
whole sweep in vCPU-hours, writing only to a temporary folder.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import tempfile
import time
import warnings
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from functools import cache
from itertools import combinations
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
CHECKPOINTS = REPO_ROOT / "data" / "sweeps" / "rq4"
RECORD = REPO_ROOT / "reports" / "experiments" / "data" / "rq4-sweep"
THREAD_VARIABLES = (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
    "NUMEXPR_NUM_THREADS",
)
# One thread per process (BLAS, OpenMP, XGBoost): one process per vCPU. Set before numpy loads
# its BLAS in a worker; the workers inherit the environment.
for _name in THREAD_VARIABLES:
    os.environ.setdefault(_name, "1")

from fnirs_analyses.classify.model import NO_CLASS  # noqa: E402
from fnirs_analyses.classify.scoring import OBJECTIVE_SECONDS, score_trials  # noqa: E402
from fnirs_analyses.processing.base import PipelineContext  # noqa: E402
from fnirs_analyses.session.dataset import prepare_recording  # noqa: E402
from tools.datasets.finger_tapping import L1  # noqa: E402
from tools.experiments import rq4_grid  # noqa: E402
from tools.experiments import rq4_queue as queue  # noqa: E402
from tools.experiments.batch_scoring import held_out_predictions  # noqa: E402
from tools.experiments.grid import Grid, group_delay_seconds  # noqa: E402
from tools.experiments.own_recording_schemes import (  # noqa: E402
    Design,
    gradable,
    own_scheme,
    pooled_scores,
    recording,
    setup_for,
)
from tools.experiments.results import configuration_record, tree_state  # noqa: E402
from tools.experiments.selection import (  # noqa: E402
    OVERALL,
    Choice,
    Objective,
    choose,
    total_delay_seconds,
)
from tools.experiments.signal_cache import SignalCache, cut_key  # noqa: E402
from tools.experiments.splits import ALL_TRIALS, Split  # noqa: E402
from tools.experiments.sweep import (  # noqa: E402
    Configuration,
    longest_window_seconds,
    predict_causal,
    predict_causal_batched,
    quiet_constant_features,
    replay_pair,
    windows_to_train_on,
)
from tools.experiments.sweep_dataset import (  # noqa: E402
    DATASETS,
    DEVELOP,
    TEST,
    check_no_leak,
    pair_count,
    stage_splits,
)
from tools.training.training import TrainingSetup, fit  # noqa: E402

OPEN_DEVELOP, OPEN_TEST = "open-develop", "open-test"
OWN_BALANCED, OWN_FIXED = "own-balanced", "own-fixed"
OPEN_DATASET = DATASETS["finger-tapping-2025"]
REST = "rest"
SEED = 0
REPLAYS = 5
TIMES = np.arange(-5.0, 11.0)  # scored and stored; the objective is the mean over 1–10 s
LONGEST_WINDOW = 10.0  # W_max: the trial rule grades every window length on the same trials
JOB_ID_LENGTH = 12
JOB_CONFIGURATIONS = 12  # at most per job: the costliest job then takes well under an hour
# The calibration's seconds per fit at no features, by unit, and the features per window that
# double it: what splitting jobs over machines weighs them by.
COST_PER_FIT = {"open-develop": 2.3, "open-test": 2.3, "own-balanced": 11.6, "own-fixed": 4.4}
COST_FEATURES = 800
CALIBRATION_JOBS = 6  # per unit
BUCKET_PREFIX = "rq4-v3"  # rq4 and rq4-v2 (Cloud Storage) were stopped starts
DATA_FOLDERS = ("finger-tapping-2025", "eps-finger-tapping-2026")
VCPU_SIZES = (44, 88, 176, 360)  # wall time estimates for these many processes


@dataclass(frozen=True, slots=True)
class Unit:
    """A part of the sweep run and collected on its own: an open-access stage, or an own
    recording (``design``)."""

    name: str
    stage: str | None = None
    design: Design | None = None

    @property
    def own(self) -> bool:
        return self.design is not None


UNITS = {
    OPEN_DEVELOP: Unit(OPEN_DEVELOP, stage=DEVELOP),
    OPEN_TEST: Unit(OPEN_TEST, stage=TEST),
    OWN_BALANCED: Unit(OWN_BALANCED, design=Design("02", "bal", (1, 2, 3, 4, 5), stills=12)),
    OWN_FIXED: Unit(OWN_FIXED, design=Design("03", "fix", (1, 2, 3, 4), fixed_order=True)),
}


# --- Grids, splits and jobs -------------------------------------------------------------------


@cache
def unit_grid(name: str) -> Grid:
    """Return the unit's grid: RQ4's on its dataset's setup, rest vs tap."""
    unit = UNITS[name]
    if unit.design is None:
        path = next(iter(open_runs().values()))[0]
        setup = TrainingSetup.from_dataset(OPEN_DATASET.path, L1.classes)
        return rq4_grid.grid(L1.name, setup, pair_count(path), REST)
    design = unit.design
    scheme = own_scheme(L1, design.rest_labels)
    n_pairs = pair_count(recording(design.runs[0], subject=design.subject))
    return rq4_grid.grid(scheme.name, setup_for(scheme.classes), n_pairs, REST)


@cache
def unit_configurations(name: str) -> tuple[Configuration, ...]:
    """Return the unit's configurations, in grid order; raise unless W_max is
    ``LONGEST_WINDOW``."""
    found = tuple(rq4_grid.configurations(unit_grid(name)))
    if longest_window_seconds(found) != LONGEST_WINDOW:
        raise ValueError(f"The grid's longest window isn't {LONGEST_WINDOW:g} s")
    return found


def open_runs() -> dict[str, list[Path]]:
    from tools.experiments.subjects import subject_runs

    return subject_runs(OPEN_DATASET.path)


@cache
def open_splits(stage: str) -> tuple[Split, ...]:
    """Return the open-access splits of ``stage``, after checking no development split shares
    data with a test split."""
    develop = stage_splits(OPEN_DATASET, DEVELOP, LONGEST_WINDOW)
    test = stage_splits(OPEN_DATASET, TEST, LONGEST_WINDOW)
    check_no_leak(develop, test)
    return tuple(develop if stage == DEVELOP else test)


def unit_subjects(unit: Unit) -> list[str]:
    if unit.design is not None:
        return [unit.design.subject]
    return list(dict.fromkeys(split.subject for split in open_splits(unit.stage)))


def groups(configurations: Sequence[Configuration]) -> list[list[int]]:
    """Return the configurations' indices grouped by input (``cut_key``), groups in order of
    their first configuration, each cut into parts of at most ``JOB_CONFIGURATIONS`` so that no
    job holds up the end of a run."""
    found: dict[tuple[object, ...], list[int]] = {}
    for index, configuration in enumerate(configurations):
        found.setdefault(cut_key(configuration.setup), []).append(index)
    return [
        group[start : start + JOB_CONFIGURATIONS]
        for group in found.values()
        for start in range(0, len(group), JOB_CONFIGURATIONS)
    ]


@dataclass(frozen=True, slots=True)
class Job:
    """One subject under one input's configurations (indices into the unit's grid)."""

    unit: str
    subject: str
    indices: tuple[int, ...]

    @property
    def id(self) -> str:
        names = "|".join(unit_configurations(self.unit)[index].name for index in self.indices)
        return hashlib.sha256(names.encode()).hexdigest()[:JOB_ID_LENGTH]

    @property
    def key(self) -> str:
        """Return its name in a queue's store: ``<unit>/sub-<subject>/<id>.npz``."""
        return f"{self.unit}/sub-{self.subject}/{self.id}.npz"

    def path(self, out: Path) -> Path:
        return out / self.key

    def cost(self) -> float:
        """Return its estimated CPU seconds, from the calibration: per fit, a unit's base time
        growing with the features per window, times its fits."""
        configurations = unit_configurations(self.unit)
        setup = configurations[self.indices[0]].setup
        features = len(setup.features) * len(setup.measures)
        base, fits = COST_PER_FIT[self.unit], fits_per_configuration(self.unit)
        return base * (1 + features / COST_FEATURES) * fits * len(self.indices)


def fits_per_configuration(name: str) -> int:
    """Return a unit's fits per configuration and subject."""
    unit = UNITS[name]
    if unit.design is not None:
        return len(own_fits(unit.design.runs))
    return len(open_splits(unit.stage)) // len(unit_subjects(unit))


def jobs(unit: Unit) -> list[Job]:
    """Return every job of the unit, subject by subject."""
    found = groups(unit_configurations(unit.name))
    return [
        Job(unit.name, subject, tuple(indices))
        for subject in unit_subjects(unit)
        for indices in found
    ]


def replay_pairs(unit: Unit) -> frozenset[tuple[str, str, str]]:
    """Return the ``(subject, split, configuration name)`` triples a session replays: ``REPLAYS``
    chosen from ``SEED``; none on an own recording."""
    if unit.own:
        return frozenset()
    splits = open_splits(unit.stage)
    configurations = unit_configurations(unit.name)
    total = len(splits) * len(configurations)
    picks = np.random.default_rng(SEED).choice(total, size=REPLAYS, replace=False)
    return frozenset(
        (
            splits[int(pick) // len(configurations)].subject,
            splits[int(pick) // len(configurations)].name,
            configurations[int(pick) % len(configurations)].name,
        )
        for pick in picks
    )


# --- Running a job ----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class JobDone:
    path: Path
    seconds: float
    fits: int
    failed: int


def run_job(
    path: Path,
    configurations: Sequence[Configuration],
    splits: Sequence[Split],
    design: Design | None,
    replays: frozenset[tuple[str, str, str]],
    commit: str,
    dirty: bool,
) -> JobDone:
    """Run one job, its configurations on its subject's ``splits`` (open access) or on the
    ``design`` (an own recording), and write its file to ``path`` atomically; return what it
    took."""
    start = time.perf_counter()
    with warnings.catch_warnings():
        quiet_constant_features()
        warnings.filterwarnings("ignore", category=UserWarning, module=r"xgboost")
        if design is None:
            arrays, fits = _open_job(configurations, splits, replays)
        else:
            arrays, fits = _own_job(configurations, design)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".partial.npz")
    np.savez_compressed(
        temporary,
        names=np.array([item.name for item in configurations]),
        commit=np.array(commit),
        dirty=np.array(dirty),
        job_seconds=np.array(time.perf_counter() - start),
        **arrays,
    )
    os.replace(temporary, path)
    failed = int(sum(bool(text) for text in arrays["errors"].ravel()))
    return JobDone(path, time.perf_counter() - start, fits, failed)


def _open_job(
    configurations: Sequence[Configuration],
    splits: Sequence[Split],
    replays: frozenset[tuple[str, str, str]],
) -> tuple[dict[str, np.ndarray], int]:
    """Return the job's arrays: per split and configuration the curve at ``TIMES``, its trials
    per time, a fingerprint of the trials graded within 1–10 s, the seconds and any error."""
    signals = SignalCache()
    shape = (len(splits), len(configurations))
    curves = np.full((*shape, len(TIMES)), np.nan)
    trials = np.zeros((*shape, len(TIMES)), dtype=np.int32)
    prints = np.full(shape, "", dtype=object)
    seconds = np.zeros(shape)
    errors = np.full(shape, "", dtype=object)
    replayed = []
    with tempfile.TemporaryDirectory() as folder:
        for row, split in enumerate(splits):
            for column, configuration in enumerate(configurations):
                began = time.perf_counter()
                try:
                    # A replayed pair predicts as a session does, one window at a time, so its
                    # probabilities can be compared exactly; the others all at once.
                    exact = (split.subject, split.name, configuration.name) in replays
                    predict = predict_causal if exact else predict_causal_batched
                    output = predict(split, configuration, signals, SEED)
                except ValueError as error:
                    errors[row, column] = f"{type(error).__name__}: {error}"
                    seconds[row, column] = time.perf_counter() - began
                    continue
                curve = score_trials(
                    output.predictions,
                    configuration.setup.classes,
                    split.test_trials[ALL_TRIALS],
                    TIMES,
                    within_trial=False,
                )
                seconds[row, column] = time.perf_counter() - began
                curves[row, column] = curve.balanced_accuracy
                trials[row, column] = curve.n_trials
                prints[row, column] = fingerprint(curve.onsets, curve.predicted)
                if (split.subject, split.name, configuration.name) in replays:
                    replay_pair(split, configuration, output, signals, folder)
                    replayed.append(f"{split.subject} {split.name} {configuration.name}")
    arrays = {
        "kind": np.array("open"),
        "splits": np.array([split.name for split in splits]),
        "curves": curves,
        "trials": trials,
        "fingerprints": prints.astype(str),
        "seconds": seconds,
        "errors": errors.astype(str),
        "replayed": np.array(replayed, dtype=str),
    }
    return arrays, int(np.prod(shape))


def fingerprint(onsets: np.ndarray, predicted: np.ndarray) -> str:
    """Return a hash of which trials are graded at each time within 1–10 s: configurations are
    compared only when it is the same."""
    inside = (TIMES >= OBJECTIVE_SECONDS[0]) & (TIMES <= OBJECTIVE_SECONDS[1])
    counted = np.ascontiguousarray(predicted[:, inside] != NO_CLASS)
    digest = hashlib.sha1(np.ascontiguousarray(onsets, dtype=np.float64).tobytes())
    digest.update(counted.tobytes())
    return digest.hexdigest()[:16]


def own_fits(runs: Sequence[int]) -> list[tuple[tuple[int, ...], tuple[int, ...]]]:
    """Return each fit of the nested procedure as ``(runs left out, runs predicted)``: every run
    alone (the plain and outer fits), then every pair (the inner fits, predicting both)."""
    singles = [((run,), (run,)) for run in runs]
    pairs = [(pair, pair) for pair in combinations(runs, 2)]
    return [*singles, *pairs]


def _own_job(
    configurations: Sequence[Configuration], design: Design
) -> tuple[dict[str, np.ndarray], int]:
    """Return the job's arrays: per configuration, the class predicted at ``TIMES`` for every
    trial of every prediction of ``own_fits`` (``fit_rows`` says which rows are which), the
    seconds and any error per fit."""
    cache = design.cache()
    fits = own_fits(design.runs)
    paths = {run: recording(run, subject=design.subject) for run in design.runs}
    # The rows: each fit's predicted runs, their gradable trials in order.
    setup0 = configurations[0].setup
    rows_of: dict[tuple[int, int], slice] = {}
    expected, onsets, row_fit, row_run = [], [], [], []
    start = 0
    for number, (_, predicted) in enumerate(fits):
        for run in predicted:
            markers = gradable(cache.prepared(paths[run], setup0), LONGEST_WINDOW)
            trial_classes = [setup0.classes.index_of(marker.value) for marker in markers]
            kept = [
                (marker, index)
                for marker, index in zip(markers, trial_classes, strict=True)
                if index != NO_CLASS
            ]
            rows_of[number, run] = slice(start, start + len(kept))
            start += len(kept)
            expected += [index for _, index in kept]
            onsets += [marker.time for marker, _ in kept]
            row_fit += [number] * len(kept)
            row_run += [run] * len(kept)
    predicted_classes = np.full((len(configurations), start, len(TIMES)), NO_CLASS, dtype=np.int8)
    seconds = np.zeros((len(configurations), len(fits)))
    errors = np.full((len(configurations), len(fits)), "", dtype=object)
    for column, configuration in enumerate(configurations):
        setup = configuration.setup
        windows = {run: cache.windows(paths[run], setup) for run in design.runs}
        train = {
            run: windows_to_train_on(
                configuration,
                windows[run].used(),
                cache.prepared(paths[run], setup).translated_markers,
            )
            for run in design.runs
        }
        for number, (left_out, predicted) in enumerate(fits):
            began = time.perf_counter()
            try:
                model = fit(
                    [train[run] for run in design.runs if run not in left_out],
                    setup,
                    f"sub-{design.subject}-without-{'-'.join(map(str, left_out))}-"
                    f"{configuration.name}",
                    configuration.model,
                    _estimator(configuration),
                    SEED,
                )
            except ValueError as error:
                errors[column, number] = f"{type(error).__name__}: {error}"
                seconds[column, number] = time.perf_counter() - began
                continue
            for run in predicted:
                markers = gradable(cache.prepared(paths[run], setup), LONGEST_WINDOW)
                scores = score_trials(
                    held_out_predictions(model, windows[run], every_window=True, batched=True),
                    setup.classes,
                    markers,
                    TIMES,
                    within_trial=False,
                )
                rows = rows_of[number, run]
                if not np.array_equal(scores.onsets, np.array(onsets[rows], dtype=np.float64)):
                    raise RuntimeError(f"run {run}: the trials differ from the first setup's")
                predicted_classes[column, rows] = scores.predicted
            seconds[column, number] = time.perf_counter() - began
    arrays = {
        "kind": np.array("own"),
        "fits_left_out": np.array(["-".join(map(str, left)) for left, _ in fits]),
        "predicted": predicted_classes,
        "expected": np.array(expected, dtype=np.int8),
        "onsets": np.array(onsets, dtype=np.float64),
        "row_fit": np.array(row_fit, dtype=np.int16),
        "row_run": np.array(row_run, dtype=np.int16),
        "seconds": seconds,
        "errors": errors.astype(str),
    }
    return arrays, len(configurations) * len(fits)


def _estimator(configuration: Configuration):
    def build(seed: int) -> object:
        made = configuration.factory(seed)
        if configuration.parameters:
            made.set_params(**configuration.parameters)
        return made

    return build


def run_jobs(
    pending: Sequence[Job], out: Path, n_jobs: int, *, label: str = "", progress: bool = True
) -> list[JobDone]:
    """Run ``pending``, the costliest first, on ``n_jobs`` processes; return what each took."""
    from joblib import Parallel, delayed

    state = tree_state(REPO_ROOT)
    ordered = sorted(pending, key=lambda job: -job.cost())
    replays = {name: replay_pairs(UNITS[name]) for name in {job.unit for job in ordered}}
    tasks = []
    for job in ordered:
        unit = UNITS[job.unit]
        configurations = unit_configurations(job.unit)
        splits = (
            ()
            if unit.own
            else tuple(split for split in open_splits(unit.stage) if split.subject == job.subject)
        )
        tasks.append(
            delayed(run_job)(
                job.path(out),
                [configurations[index] for index in job.indices],
                splits,
                unit.design,
                replays[job.unit],
                state.commit,
                state.dirty,
            )
        )
    done: list[JobDone] = []
    start = time.perf_counter()
    every = max(1, len(tasks) // 200)
    results = Parallel(n_jobs=n_jobs, return_as="generator_unordered", batch_size=1)(tasks)
    for finished in results:
        done.append(finished)
        if progress and (len(done) % every == 0 or len(done) == len(tasks)):
            elapsed = time.perf_counter() - start
            left = elapsed / len(done) * (len(tasks) - len(done))
            print(
                f"{label}{len(done)} of {len(tasks)} jobs ({100 * len(done) / len(tasks):.1f} %), "
                f"{elapsed / 3600:.2f} h so far, about {left / 3600:.2f} h left",
                flush=True,
            )
    return done


# --- Collecting -------------------------------------------------------------------------------


def load_unit(unit: Unit, out: Path) -> tuple[list[Job], dict[str, dict[str, np.ndarray]]]:
    """Return the unit's jobs and each one's arrays by job file; raise unless every job is done
    at one commit."""
    found = jobs(unit)
    missing = [job for job in found if not job.path(out).exists()]
    if missing:
        raise SystemExit(f"{unit.name}: {len(missing)} of {len(found)} jobs aren't done; run first")
    arrays = {}
    commits = set()
    for job in found:
        with np.load(job.path(out), allow_pickle=False) as data:
            arrays[str(job.path(out))] = {key: data[key] for key in data.files}
        commits.add(
            (str(arrays[str(job.path(out))]["commit"]), bool(arrays[str(job.path(out))]["dirty"]))
        )
    if len(commits) != 1:
        raise SystemExit(f"{unit.name}: jobs ran at different commits: {sorted(commits)}")
    return found, arrays


def unit_delays(unit: Unit) -> dict[str, float | None]:
    """Return each configuration's total delay by name: its filter's group delay at 0.1 Hz on the
    unit's first recording plus half its window; None when the filter's isn't known."""
    configurations = unit_configurations(unit.name)
    if unit.design is None:
        path = next(iter(open_runs().values()))[0]
    else:
        path = recording(unit.design.runs[0], subject=unit.design.subject)
    setup = configurations[0].setup
    prepared = prepare_recording(path, setup.baseline_rule)
    context = PipelineContext.of(
        prepared.recording, prepared.baseline, setup.processing_sample_rate_hz
    )
    by_preset: dict[object, float | None] = {}
    found = {}
    for configuration in configurations:
        preset = configuration.setup.preset
        if preset not in by_preset:
            by_preset[preset] = group_delay_seconds(preset, context)
        found[configuration.name] = by_preset[preset]
    return found


def total_delays(unit: Unit) -> dict[str, float | None]:
    configurations = unit_configurations(unit.name)
    groups_ = unit_delays(unit)
    return {
        item.name: total_delay_seconds(groups_[item.name], item.setup.window.window_seconds)
        for item in configurations
    }


def objective_of(curve: np.ndarray) -> float:
    inside = (TIMES >= OBJECTIVE_SECONDS[0]) & (TIMES <= OBJECTIVE_SECONDS[1])
    return float(np.mean(curve[..., inside]))


def choose_from(
    unit: Unit,
    objectives: Mapping[str, float],
    delays: Mapping[str, float | None],
) -> list[Choice]:
    """Return the choice per model and overall among the configurations with an objective (NaN:
    can't be chosen), with the delay tie-breaker, in grid order."""
    configurations = unit_configurations(unit.name)
    candidates = [
        Objective(item.scheme, item.model, item.id, objectives[item.name], {})
        for item in configurations
        if not math.isnan(objectives[item.name])
    ]
    by_key = {(item.scheme, item.model, item.id): delays[item.name] for item in configurations}
    return choose(candidates, by_key)


def collect_open(unit: Unit, out: Path, record: Path) -> None:
    """Write the open-access unit's record: every split's objective under every configuration,
    each configuration's mean curve, and on development the choice; on test the committed
    choice's scores."""
    found, arrays = load_unit(unit, out)
    configurations = unit_configurations(unit.name)
    by_name = {item.name: item for item in configurations}
    rows, failures, replayed = [], [], []
    prints: dict[tuple[str, str], str] = {}
    per_config: dict[str, dict[str, list[np.ndarray]]] = {}
    for job in found:
        data = arrays[str(job.path(out))]
        replayed += [str(item) for item in data["replayed"]]
        for row, split in enumerate(data["splits"]):
            for column, name in enumerate(data["names"]):
                name, split = str(name), str(split)
                error = str(data["errors"][row, column])
                curve = data["curves"][row, column]
                if error:
                    failures.append(
                        {
                            "subject": job.subject,
                            "split": split,
                            "configuration": name,
                            "error": error,
                        }
                    )
                else:
                    seen = prints.setdefault(
                        (job.subject, split), str(data["fingerprints"][row, column])
                    )
                    if seen != str(data["fingerprints"][row, column]):
                        raise SystemExit(
                            f"{job.subject} {split}: {name} is graded on other trials within "
                            "1–10 s than the configurations before it"
                        )
                configuration = by_name[name]
                rows.append(
                    {
                        "subject": job.subject,
                        "split": split,
                        "dataset": OPEN_DATASET.name,
                        "scheme": configuration.scheme,
                        "model": configuration.model,
                        "configuration": configuration.id,
                        "objective": objective_of(curve) if not error else math.nan,
                    }
                )
                per_config.setdefault(name, {}).setdefault(job.subject, []).append(curve)
    if len(replayed) != REPLAYS:
        raise SystemExit(f"{unit.name}: {len(replayed)} replays, not {REPLAYS}")
    delays = total_delays(unit)
    means, curves = {}, {}
    for name, subjects in per_config.items():
        each = np.array([np.mean(values, axis=0) for values in subjects.values()])
        curves[name] = each.mean(axis=0)
        means[name] = objective_of(curves[name]) if np.isfinite(each).all() else math.nan
    record.mkdir(parents=True, exist_ok=True)
    write_csv(record / "objectives.csv", rows)
    write_csv(record / "failures.csv", failures, ("subject", "split", "configuration", "error"))
    write_csv(record / "configurations.csv", configuration_rows(unit, means, curves, delays))
    settings = unit_settings(unit, arrays, delays)
    settings["replayed"] = sorted(replayed)
    if unit.stage == DEVELOP:
        choices = choose_from(unit, means, delays)
        write_csv(record / "chosen.csv", choice_rows(unit, choices, delays))
        for choice in choices:
            print(
                f"  {choice.pool:<9} {choice.model:<9} {choice.configuration}  "
                f"{choice.objective_on_dev:.3f}"
            )
    else:
        develop = record.parent / OPEN_DEVELOP
        _check_committed(develop / "chosen.csv")
        _check_committed(develop / "settings.json")
        recorded = json.loads((develop / "settings.json").read_text(encoding="utf-8"))
        if [item["id"] for item in recorded["configurations"]] != [
            item.id for item in configurations
        ]:
            raise SystemExit(f"{develop}'s configurations aren't this grid's; the grid changed")
        chosen = read_rows(develop / "chosen.csv")
        settings["development"] = {
            "record": develop.relative_to(REPO_ROOT).as_posix(),
            "chosen_commit": _git("log", "-1", "--format=%H", "--", str(develop / "chosen.csv")),
        }
        selected = []
        for choice in chosen:
            name = f"{choice['scheme']}-{choice['model']}-{choice['configuration']}"
            subjects = per_config[name]
            for subject, values in subjects.items():
                selected.append(
                    {
                        "pool": choice["pool"],
                        "model": choice["model"],
                        "configuration": choice["configuration"],
                        "subject": subject,
                        "objective_on_dev": choice["objective_on_dev"],
                        "objective": objective_of(values[0]),
                        **{f"t{t:+g}": value for t, value in zip(TIMES, values[0], strict=True)},
                    }
                )
            print(
                f"  {choice['pool']:<9} {choice['model']:<9} {choice['configuration']}  "
                f"dev {float(choice['objective_on_dev']):.3f}  test {means[name]:.3f}"
            )
        write_csv(record / "selected.csv", selected)
    write_json_file(record / "settings.json", settings)
    print(f"{unit.name}: {len(rows)} scores, {len(failures)} failed; written to {record}")


def collect_own(unit: Unit, out: Path, record: Path) -> None:
    """Write the own recording's record: every configuration's plain leave-one-run-out score,
    each graded run's nested choice, and the nested result's trials."""
    design = unit.design
    assert design is not None
    found, arrays = load_unit(unit, out)
    fits = own_fits(design.runs)
    labels = ["-".join(map(str, left)) for left, _ in fits]
    predicted: dict[str, np.ndarray] = {}
    failed: dict[str, np.ndarray] = {}
    reference = None
    failures = []
    for job in found:
        data = arrays[str(job.path(out))]
        if list(data["fits_left_out"]) != labels:
            raise SystemExit(f"{job.path(out)}: other fits than this grid's")
        meta = (data["expected"], data["onsets"], data["row_fit"], data["row_run"])
        if reference is None:
            reference = meta
        elif not all(np.array_equal(a, b) for a, b in zip(meta, reference, strict=True)):
            raise SystemExit(f"{job.path(out)}: other trials than the first job's")
        for column, name in enumerate(data["names"]):
            predicted[str(name)] = data["predicted"][column]
            failed[str(name)] = np.array([bool(text) for text in data["errors"][column]])
            for number, text in enumerate(data["errors"][column]):
                if text:
                    failures.append(
                        {"configuration": str(name), "left_out": labels[number], "error": str(text)}
                    )
    expected, onsets, row_fit, row_run = reference
    classes = len(unit_grid(unit.name).setup.classes)

    def pooled_objective(name: str, rows: np.ndarray) -> tuple[float, np.ndarray]:
        curve = pooled_scores(
            predicted[name][rows].astype(np.int64),
            expected[rows].astype(np.int64),
            onsets[rows],
            classes,
        ).balanced_accuracy
        return objective_of(curve), curve

    def plain_rows(runs: Sequence[int]) -> np.ndarray:
        """Rows of the plain fits (each run left out alone) predicting ``runs``."""
        keep = np.zeros(len(expected), dtype=bool)
        for run in runs:
            keep |= (row_fit == labels.index(str(run))) & (row_run == run)
        return keep

    def inner_rows(graded: int) -> tuple[np.ndarray, list[int]]:
        """Rows of the inner fits of graded run k: each other run j predicted by the fit without
        j and k; and the fits read."""
        keep = np.zeros(len(expected), dtype=bool)
        read = []
        for run in design.runs:
            if run == graded:
                continue
            number = labels.index("-".join(map(str, sorted((run, graded)))))
            read.append(number)
            keep |= (row_fit == number) & (row_run == run)
        return keep, read

    delays = total_delays(unit)
    plain = {}
    curves = {}
    every = plain_rows(design.runs)
    plain_fits = [labels.index(str(run)) for run in design.runs]
    for name in predicted:
        if failed[name][plain_fits].any():
            plain[name], curves[name] = math.nan, np.full(len(TIMES), np.nan)
        else:
            plain[name], curves[name] = pooled_objective(name, every)
    nested_rows, choice_rows_ = [], []
    trial_rows = []
    for graded in design.runs:
        rows, read = inner_rows(graded)
        inner = {
            name: math.nan
            if failed[name][read].any() or failed[name][labels.index(str(graded))]
            else pooled_objective(name, rows)[0]
            for name in predicted
        }
        choices = choose_from(unit, inner, delays)
        overall = next(choice for choice in choices if choice.pool == OVERALL)
        name = f"{overall.scheme}-{overall.model}-{overall.configuration}"
        for choice in choices:
            choice_name = f"{choice.scheme}-{choice.model}-{choice.configuration}"
            choice_rows_.append(
                {
                    "graded_run": graded,
                    "pool": choice.pool,
                    "model": choice.model,
                    "configuration": choice.configuration,
                    "inner_objective": choice.objective_on_dev,
                    "total_delay_seconds": delays[choice_name],
                    "graded_run_objective": pooled_objective(choice_name, plain_rows([graded]))[0],
                }
            )
        keep = plain_rows([graded])
        nested_rows.append(keep)
        for index in np.flatnonzero(keep):
            trial_rows.append(
                {
                    "graded_run": graded,
                    "configuration": overall.configuration,
                    "model": overall.model,
                    "onset": float(onsets[index]),
                    "expected": int(expected[index]),
                    **{
                        f"t{t:+g}": int(value)
                        for t, value in zip(TIMES, predicted[name][index], strict=True)
                    },
                }
            )
    chosen_names = {
        row["graded_run"]: f"{L1.name}-{row['model']}-{row['configuration']}"
        for row in choice_rows_
        if row["pool"] == OVERALL
    }
    nested_predicted = np.concatenate(
        [
            predicted[chosen_names[run]][rows]
            for run, rows in zip(design.runs, nested_rows, strict=True)
        ]
    ).astype(np.int64)
    nested_expected = np.concatenate([expected[rows] for rows in nested_rows]).astype(np.int64)
    nested_onsets = np.concatenate([onsets[rows] for rows in nested_rows])
    nested_curve = pooled_scores(
        nested_predicted, nested_expected, nested_onsets, classes
    ).balanced_accuracy
    # A linear detrend's filter delay isn't known: its fold counts its W/2 only, so the mean is a
    # lower bound when ``folds_with_window_delay_only`` > 0.
    by_name = {item.name: item for item in unit_configurations(unit.name)}
    window_only = [run for run in design.runs if delays[chosen_names[run]] is None]
    mean_delay = float(
        np.mean(
            [
                by_name[chosen_names[run]].setup.window.window_seconds / 2
                if run in window_only
                else delays[chosen_names[run]]
                for run in design.runs
            ]
        )
    )
    record.mkdir(parents=True, exist_ok=True)
    write_csv(record / "configurations.csv", configuration_rows(unit, plain, curves, delays))
    write_csv(record / "nested-choices.csv", choice_rows_)
    write_csv(record / "nested-trials.csv", trial_rows)
    write_csv(
        record / "nested-curve.csv",
        [
            {"t_seconds": float(t), "balanced_accuracy": float(v)}
            for t, v in zip(TIMES, nested_curve, strict=True)
        ],
    )
    write_csv(record / "failures.csv", failures, ("configuration", "left_out", "error"))
    settings = unit_settings(unit, arrays, delays)
    settings["nested"] = {
        "objective": objective_of(nested_curve),
        "mean_total_delay_seconds": mean_delay,
        "folds_with_window_delay_only": len(window_only),
        "fits_per_configuration": labels,
    }
    write_json_file(record / "settings.json", settings)
    for row in choice_rows_:
        if row["pool"] == OVERALL:
            print(
                f"  run {row['graded_run']}: {row['model']:<9} {row['configuration']}  inner "
                f"{row['inner_objective']:.3f}  graded run {row['graded_run_objective']:.3f}"
            )
    print(
        f"{unit.name}: nested objective {objective_of(nested_curve):.3f} at a mean delay of "
        f"{mean_delay:.2f} s; best plain {np.nanmax(list(plain.values())):.3f}; "
        f"{len(failures)} fits failed; written to {record}"
    )


def configuration_rows(
    unit: Unit,
    objectives: Mapping[str, float],
    curves: Mapping[str, np.ndarray],
    delays: Mapping[str, float | None],
) -> list[dict[str, object]]:
    """Return a row per configuration: its values, block, features, total delay, objective and
    curve, for the figures."""
    rows = []
    for item in unit_configurations(unit.name):
        rows.append(
            {
                "model": item.model,
                "configuration": item.id,
                "block": rq4_grid.block_of(item),
                **{axis: item.values[axis] for axis in (*rq4_grid.AXIS_NAMES, "setting")},
                "features_per_window": len(item.setup.features) * len(item.setup.measures),
                "total_delay_seconds": delays[item.name],
                "objective": objectives[item.name],
                **{f"t{t:+g}": value for t, value in zip(TIMES, curves[item.name], strict=True)},
            }
        )
    return rows


def choice_rows(
    unit: Unit, choices: Sequence[Choice], delays: Mapping[str, float | None]
) -> list[dict[str, object]]:
    by_key = {(item.model, item.id): item for item in unit_configurations(unit.name)}
    return [
        {
            "scheme": choice.scheme,
            "pool": choice.pool,
            "model": choice.model,
            "configuration": choice.configuration,
            "objective_on_dev": choice.objective_on_dev,
            "delay_seconds": by_key[choice.model, choice.configuration].setup.window.delay_seconds,
            "total_delay_seconds": delays[by_key[choice.model, choice.configuration].name],
        }
        for choice in choices
    ]


def unit_settings(
    unit: Unit, arrays: Mapping[str, Mapping[str, np.ndarray]], delays: Mapping[str, float | None]
) -> dict[str, object]:
    first = next(iter(arrays.values()))
    groups_ = unit_delays(unit)
    configurations = unit_configurations(unit.name)
    settings: dict[str, object] = {
        "unit": unit.name,
        "commit": str(first["commit"]),
        "dirty": bool(first["dirty"]),
        "seed": SEED,
        "times_seconds": TIMES.tolist(),
        "longest_window_seconds": LONGEST_WINDOW,
        "grid": unit_grid(unit.name).record(),
        "factorial": {axis: list(values) for axis, values in rq4_grid.FACTORIAL.items()},
        "screen_sample": rq4_grid.SCREEN_SAMPLE,
        "grid_seed": rq4_grid.GRID_SEED,
        "configurations": [
            {
                **configuration_record(item, groups_[item.name]),
                "training_windows": item.training_windows,
            }
            for item in configurations
        ],
        "cpu_seconds": float(sum(float(data["job_seconds"]) for data in arrays.values())),
    }
    if unit.design is None:
        settings["splits"] = [
            {
                "subject": split.subject,
                "name": split.name,
                "train": split.train.path.name,
                "test": split.test.name,
            }
            for split in open_splits(unit.stage)
        ]
    else:
        settings["design"] = {
            "subject": unit.design.subject,
            "runs": list(unit.design.runs),
            **unit.design.rest_settings(),
        }
    return settings


def write_csv(
    path: Path, rows: Sequence[Mapping[str, object]], columns: Sequence[str] | None = None
) -> None:
    import csv

    names = list(columns or (rows[0].keys() if rows else ()))
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=names, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read_rows(path: Path) -> list[dict[str, str]]:
    import csv

    with open(path, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def write_json_file(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, indent=1, default=str) + "\n", encoding="utf-8")


def _check_committed(path: Path) -> None:
    if not _git("ls-files", str(path)) or _git("status", "--porcelain", "--", str(path)):
        raise SystemExit(f"{path} isn't committed as it is; commit the development record first")


def _git(*arguments: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(REPO_ROOT), *arguments], capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


# --- Calibration ------------------------------------------------------------------------------


@dataclass(slots=True)
class Timing:
    unit: str
    model: str
    n_features: int
    seconds: float  # per fit, scoring included
    job_overhead: float = 0.0


@dataclass(slots=True)
class Estimate:
    unit: str
    fits: int
    cpu_seconds: float
    lines: list[str] = field(default_factory=list)


def calibration_jobs(unit: Unit, count: int) -> list[Job]:
    """Return ``count`` jobs of the unit's first subject at evenly spaced quantiles of cost, so
    the sample spans the smallest inputs to per-second features of 10 s windows."""
    every = [job for job in jobs(unit) if job.subject == unit_subjects(unit)[0]]
    ordered = sorted(every, key=lambda job: job.cost())
    picks = np.unique(np.linspace(0, len(ordered) - 1, count).round().astype(int))
    return [ordered[pick] for pick in picks]


def calibrate(n_jobs: int, count: int) -> None:
    """Time ``count`` jobs per unit and print the estimated vCPU-hours of each unit and the
    whole sweep."""
    units = [UNITS[OPEN_DEVELOP], UNITS[OWN_BALANCED], UNITS[OWN_FIXED]]
    timings: list[Timing] = []
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder)
        sample = [job for unit in units for job in calibration_jobs(unit, count)]
        print(f"Calibrating on {len(sample)} jobs, {n_jobs} processes", flush=True)
        done = run_jobs(sample, out, n_jobs, label="  calibration: ")
        for finished in done:
            with np.load(finished.path, allow_pickle=False) as data:
                names = [str(name) for name in data["names"]]
                seconds = data["seconds"]
                errors = data["errors"]
                job_seconds = float(data["job_seconds"])
                kind = str(data["kind"])
            unit = finished.path.parent.parent.name
            by_name = {item.name: item for item in unit_configurations(unit)}
            per_config = seconds.sum(axis=0) if kind == "open" else seconds.sum(axis=1)
            fits_per = seconds.shape[0] if kind == "open" else seconds.shape[1]
            overhead = max(0.0, job_seconds - float(seconds.sum()))
            for index, name in enumerate(names):
                failed = errors[:, index] if kind == "open" else errors[index]
                if any(bool(text) for text in failed):
                    continue
                configuration = by_name[name]
                timings.append(
                    Timing(
                        unit,
                        configuration.model,
                        len(configuration.setup.features) * len(configuration.setup.measures),
                        float(per_config[index]) / fits_per,
                        overhead / len(names),
                    )
                )
    estimates = estimate(timings)
    total = sum(item.cpu_seconds for item in estimates)
    for item in estimates:
        print("\n".join(item.lines))
    print(f"Whole sweep: {total / 3600:.0f} vCPU-hours")
    for size in VCPU_SIZES:
        print(f"  on {size} vCPUs: about {total / 3600 / size:.1f} h wall time (perfect packing)")


def estimate(timings: Sequence[Timing]) -> list[Estimate]:
    """Return each unit's estimated CPU time: per model, seconds per fit as a line in the
    features per window, fitted to the timings, summed over every configuration, subject and fit;
    plus each job's measured overhead (processing and cutting)."""
    found = []
    plan = {
        OPEN_DEVELOP: (OPEN_DEVELOP, len(open_splits(DEVELOP))),
        OPEN_TEST: (OPEN_DEVELOP, len(open_splits(TEST))),
        OWN_BALANCED: (OWN_BALANCED, len(own_fits(UNITS[OWN_BALANCED].design.runs))),
        OWN_FIXED: (OWN_FIXED, len(own_fits(UNITS[OWN_FIXED].design.runs))),
    }
    for name, (timed, fits_per_configuration) in plan.items():
        unit = UNITS[name]
        configurations = unit_configurations(name)
        lines = [f"{name}: {fits_per_configuration} fits per configuration"]
        cpu = 0.0
        own = [item for item in timings if item.unit == timed]
        subjects = 1 if unit.own else len(unit_subjects(unit))
        for model in dict.fromkeys(item.model for item in configurations):
            points = [item for item in own if item.model == model]
            x = np.array([item.n_features for item in points], dtype=float)
            y = np.array([item.seconds for item in points])
            slope, intercept = np.polyfit(x, y, 1) if len(set(x)) > 1 else (0.0, float(y.mean()))
            slope = max(slope, 0.0)
            members = [item for item in configurations if item.model == model]
            features = np.array(
                [len(item.setup.features) * len(item.setup.measures) for item in members]
            )
            per_fit = np.maximum(intercept + slope * features, y.min())
            # The fits per configuration already count every subject's splits.
            seconds = float(per_fit.sum()) * fits_per_configuration
            cpu += seconds
            lines.append(
                f"  {model:<9} {len(points):>3} timed, {y.mean():6.2f} s per fit (mean), "
                f"{seconds / 3600:7.1f} vCPU-h"
            )
        overhead = np.mean([item.job_overhead for item in own]) if own else 0.0
        n_jobs = len(groups(configurations)) * subjects
        cpu += overhead * len(configurations) * subjects
        lines.append(f"  {n_jobs} jobs; total {cpu / 3600:.1f} vCPU-h")
        found.append(
            Estimate(name, fits_per_configuration * len(configurations) * subjects, cpu, lines)
        )
    return found


# --- Command line -----------------------------------------------------------------------------


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="run a unit's jobs not yet done")
    run.add_argument("--unit", required=True, choices=sorted(UNITS), action="append")
    run.add_argument("--out", type=Path, default=CHECKPOINTS)
    run.add_argument("--n-jobs", type=int, default=os.cpu_count())
    run.add_argument(
        "--bucket",
        help="share the jobs through this Cloud Storage bucket, or an Azure container's "
        "https:// URL (its SAS token in RQ4_SAS)",
    )
    run.add_argument("--prefix", default=BUCKET_PREFIX, help="the sweep's folder in the bucket")
    run.add_argument("--name", default=None, help="this machine's name in the queue")
    run.add_argument("--retry-failed", action="store_true", help="run this machine's failed jobs")
    fetch = commands.add_parser("fetch", help="copy every finished job from the bucket")
    fetch.add_argument("--bucket", required=True)
    fetch.add_argument("--prefix", default=BUCKET_PREFIX)
    fetch.add_argument("--out", type=Path, default=CHECKPOINTS)
    data = commands.add_parser("data", help="copy the two datasets from the bucket")
    data.add_argument("--bucket", required=True)
    collect = commands.add_parser("collect", help="write a unit's record from its jobs")
    collect.add_argument("--unit", required=True, choices=sorted(UNITS))
    collect.add_argument("--out", type=Path, default=CHECKPOINTS)
    collect.add_argument("--record", type=Path, default=RECORD)
    numbers = commands.add_parser(
        "numbers", help="write the record's tables and numbers.tex from the collected units"
    )
    numbers.add_argument("--record", type=Path, default=RECORD)
    calibration = commands.add_parser("calibrate", help="time a sample and estimate the sweep")
    calibration.add_argument("--n-jobs", type=int, default=os.cpu_count())
    calibration.add_argument("--jobs", type=int, default=CALIBRATION_JOBS)
    parsed = parser.parse_args(arguments)
    if parsed.command == "calibrate":
        calibrate(parsed.n_jobs, parsed.jobs)
        return 0
    if parsed.command == "numbers":
        from tools.experiments import rq4_report

        print(rq4_report.markdown(rq4_report.write_record(parsed.record)))
        return 0
    if parsed.command == "collect":
        unit = UNITS[parsed.unit]
        (collect_own if unit.own else collect_open)(unit, parsed.out, parsed.record / unit.name)
        return 0
    if parsed.command == "data":
        copied = download_data(parsed.bucket)
        print(f"{copied} files copied into {REPO_ROOT / 'data' / 'bids'}")
        return 0
    if parsed.command == "fetch":
        copied = queue.open_store(parsed.bucket, parsed.prefix).download_results(parsed.out)
        print(f"{copied} job files copied into {parsed.out}")
        return 0
    state = tree_state(REPO_ROOT)
    for name in parsed.unit:
        if name == OPEN_TEST:
            _check_committed(RECORD / OPEN_DEVELOP / "chosen.csv")
            if state.dirty:
                raise SystemExit("The test runs once, from a clean tree; commit or stash first")
    if parsed.bucket:
        if state.dirty:
            raise SystemExit("Machines share results of one commit; commit or stash first")
        store: queue.Store = queue.open_store(parsed.bucket, parsed.prefix)
    else:
        store = queue.FolderStore(parsed.out)
    found = store.commit(state.commit)
    if found != state.commit:
        raise SystemExit(f"The queue runs at commit {found[:10]}; check out that commit here")
    owner = parsed.name or queue.default_name()
    tasks = []
    for name in parsed.unit:
        unit = UNITS[name]
        configurations = unit_configurations(name)
        replays = replay_pairs(unit)
        for job in jobs(unit):
            splits = (
                ()
                if unit.own
                else tuple(
                    split for split in open_splits(unit.stage) if split.subject == job.subject
                )
            )
            tasks.append(
                queue.Task(
                    job.key,
                    job.cost(),
                    run_job,
                    (
                        job.path(parsed.out),
                        [configurations[index] for index in job.indices],
                        splits,
                        unit.design,
                        replays,
                        state.commit,
                        state.dirty,
                    ),
                    job.path(parsed.out),
                )
            )
    hours = sum(task.cost for task in tasks) / 3600
    print(
        f"[{owner}] {len(tasks)} jobs of {', '.join(parsed.unit)}, about {hours:.0f} CPU-hours in "
        f"all; {parsed.n_jobs} processes here",
        flush=True,
    )
    finished, failed = queue.run_queue(
        tasks, store, owner, parsed.n_jobs, retry_failed=parsed.retry_failed
    )
    print(f"[{owner}] finished: {finished} jobs here, {failed} failed here", flush=True)
    return 1 if failed else 0


def download_data(bucket: str) -> int:
    """Copy ``data/bids/<dataset>/`` of both datasets from the bucket; return the files copied."""
    from google.cloud import storage

    client = storage.Client().bucket(bucket)
    count = 0
    for name in DATA_FOLDERS:
        for blob in client.list_blobs(prefix=f"data/bids/{name}/"):
            target = REPO_ROOT / blob.name
            if target.exists() and target.stat().st_size == blob.size:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            blob.download_to_filename(str(target))
            count += 1
    return count


if __name__ == "__main__":
    raise SystemExit(main())
