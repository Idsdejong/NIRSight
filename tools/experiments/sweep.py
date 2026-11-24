"""Sweep harness: every configuration scored once per split, for a selection rule to choose from.

A configuration is a ``TrainingSetup`` plus an estimator factory and its parameters. For each
split and configuration, a *regime* produces the test predictions, and the program's trial-locked
scoring turns them into a curve per set of test trials. A selection rule (``selection.py``) then
chooses from the stored curves with no retraining; the launcher applies it.

- **Same budget:** every model of a label scheme needs the same number of configurations, or the
  sweep fails: otherwise the model with the biggest grid wins by searching more.
- **The label delay D** is part of a configuration, in its ``WindowSpec``. Training labels a window
  by the class at ``e − D``.
- **Training windows**: every window with a class (``ALL_WINDOWS``), or only those within one
  trial (``WITHIN_ONE_TRIAL``: no marker inside the window's span shifted by D). Training only:
  every window is still predicted and scored.
- **Tuning inside calibration:** ``inner_grid`` is searched by the model's own fitting, leaving out
  one group of trials at a time from the calibration data.
- **Several splits per subject:** a subject can have more than one split (development uses run
  1 → 3 and 3 → 1), each with its own name. One job scores all of a subject's splits.
- **Caching:** a subject's signals are processed once per preset and cut once per feature set
  (``SignalCache``), and kept for that subject's job only, so its splits share them.
- **Identity:** in every run, a seeded random sample of split × configuration pairs is replayed
  in a headless session; any prediction that differs fails the run.
- **Every window:** the sweep predicts on every window and scores from −5 s
  (``within_trial=False``), as when its record was committed: the pre-onset part is its
  fixed-timing check. A session with markers predicts only during trials, so the replay compares
  those; on rest vs tap the two scorings agree over t = 1–10 s.
- **Regimes:** ``CAUSAL`` is the program's own. Another way to produce test predictions is one more
  ``Regime``; one with no session to compare with sets ``replayable`` False.
"""

from __future__ import annotations

import re
import tempfile
import time
import warnings
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from joblib import Parallel, delayed
from sklearn.model_selection import GridSearchCV

from fnirs_analyses.classify.model import Model
from fnirs_analyses.classify.predictions import Predictions
from fnirs_analyses.classify.scoring import TRIAL_TIMES_SECONDS
from fnirs_analyses.core.events import Marker
from tools.experiments.batch_scoring import (
    check_against_session,
    held_out_predictions,
    replay,
    score_groups,
)
from tools.experiments.selection import ConfigurationScore
from tools.experiments.signal_cache import SignalCache
from tools.experiments.splits import Split, leave_one_group_out, window_groups
from tools.training.training import (
    EstimatorFactory,
    RecordingWindows,
    TrainingSetup,
    fit,
)

DEFAULT_REPLAYS = 5
ALL_WINDOWS = "all"  # train on every window with a class
WITHIN_ONE_TRIAL = "within-trial"  # train only on windows with no marker inside, shifted by D
TRAINING_WINDOWS = (ALL_WINDOWS, WITHIN_ONE_TRIAL)
PROGRESS_REPORTS = 20  # lines per subject's job with ``progress``
GRID_TOLERANCE_SECONDS = 1e-9
_ID = re.compile(r"[A-Za-z0-9_.-]+")


@dataclass(frozen=True, slots=True, eq=False)
class Configuration:
    """One point of a sweep's grid.

    - ``id``: unique within its label scheme and model; letters, digits, ``_``, ``.`` and ``-``.
    - ``scheme``, ``model``: what selection chooses a configuration for.
    - ``setup``: the preset, windows with their label delay, measures, features and classes.
    - ``factory``, ``parameters``: the estimator, with ``set_params(**parameters)``.
    - ``inner_grid``: hyperparameters the model tunes itself inside the calibration data
      (``GridSearchCV``'s ``param_grid``), by leaving out one group of trials at a time. They are
      part of its fitting, so they don't count towards its budget.
    - ``values``: the grid's axis values it was made from (``grid.py``), by axis name, for the
      record and the figures. They describe it but aren't part of its identity.
    - ``training_windows``: which windows it trains on, one of ``TRAINING_WINDOWS``.
    """

    id: str
    scheme: str
    model: str
    setup: TrainingSetup
    factory: EstimatorFactory
    parameters: Mapping[str, object] = field(default_factory=dict)
    inner_grid: Mapping[str, Sequence[object]] = field(default_factory=dict)
    values: Mapping[str, object] = field(default_factory=dict)
    training_windows: str = ALL_WINDOWS

    def __post_init__(self) -> None:
        if self.training_windows not in TRAINING_WINDOWS:
            raise ValueError(
                f"Training windows {self.training_windows!r}; use one of "
                f"{', '.join(TRAINING_WINDOWS)}"
            )
        for what, value in (("id", self.id), ("scheme", self.scheme), ("model", self.model)):
            if not _ID.fullmatch(value):
                raise ValueError(
                    f"A configuration's {what} {value!r} needs letters, digits, _, . or -: it "
                    "names files and table rows"
                )

    @property
    def name(self) -> str:
        """Return ``"<scheme>-<model>-<id>"``, unique in a valid grid."""
        return f"{self.scheme}-{self.model}-{self.id}"

    @property
    def identity(self) -> tuple[object, ...]:
        """Return what makes it this configuration: everything but its id and its values. The
        setup's ``WindowSpec`` is in it, so two configurations differing only in the label delay
        differ."""
        return (
            self.scheme,
            self.model,
            self.setup,
            self.factory,
            repr(sorted(self.parameters.items())),
            repr(sorted(self.inner_grid.items())),
            self.training_windows,
        )


@dataclass(frozen=True, slots=True)
class RegimeOutput:
    """A regime's test predictions, and the model a session can replay; None when there is none."""

    predictions: Predictions
    model: Model | None = None


@dataclass(frozen=True, slots=True)
class Regime:
    """One way to produce the test predictions of a subject under a configuration.

    ``predict`` takes ``(split, configuration, signals, seed)``. ``replayable`` says that a
    session must reproduce the predictions exactly, so the sweep checks a sample of them.
    """

    name: str
    predict: Callable[[Split, Configuration, SignalCache, int], RegimeOutput]
    replayable: bool = False


def predict_causal(
    split: Split,
    configuration: Configuration,
    signals: SignalCache,
    seed: int,
    batched: bool = False,
) -> RegimeOutput:
    """Return what the program computes: a model fitted on the split's calibration windows, and
    its predictions over the test recording, after the trained span when it trained on it."""
    setup = configuration.setup
    train = windows_to_train_on(
        configuration,
        signals.windows(split.train.path, setup).used(split.train.until_seconds),
        signals.prepared(split.train.path, setup).translated_markers,
    )
    model = fit(
        [train],
        setup,
        f"sub-{split.subject}-{split.name}-{configuration.name}",
        configuration.model,
        _estimator_factory(configuration, train, split),
        seed,
    )
    test = signals.windows(split.test, setup)
    return RegimeOutput(
        held_out_predictions(model, test, every_window=True, batched=batched), model
    )


def predict_causal_batched(
    split: Split, configuration: Configuration, signals: SignalCache, seed: int
) -> RegimeOutput:
    """Return ``predict_causal``'s output with every window predicted at once: each window's
    predicted class, all that is scored, is the session's
    (``batch_scoring.batched_probabilities``)."""
    return predict_causal(split, configuration, signals, seed, batched=True)


CAUSAL = Regime("causal", predict_causal, replayable=True)


def windows_to_train_on(
    configuration: Configuration, windows: RecordingWindows, markers: Sequence[Marker]
) -> RecordingWindows:
    """Return the windows of ``windows`` (one recording's, with a class) the configuration trains
    on: all of them, or with ``WITHIN_ONE_TRIAL`` those whose span shifted by the label delay,
    ``[e − D − W, e − D)``, holds no marker of the translated ``markers`` (in time order), so no
    class change or pause falls inside them."""
    if configuration.training_windows == ALL_WINDOWS:
        return windows
    window = configuration.setup.window
    times = np.array([marker.time for marker in markers], dtype=np.float64)
    labels = windows.ends - window.delay_seconds
    inside = np.searchsorted(times, labels, side="left") - np.searchsorted(
        times, labels - window.window_seconds, side="left"
    )
    return windows.subset(inside == 0)


@dataclass(frozen=True, slots=True, eq=False)
class SweepResults:
    """What a sweep found.

    - ``dataset``, ``regime``, ``seed``, ``times_seconds``: what it ran with.
    - ``configurations``: the grid; ``splits``: what each subject trained and was tested on, by
      subject in the order given.
    - ``scores``: each split under each configuration, by subject, then split, then
      configuration.
    - ``replayed``: the ``(subject, split, configuration name)`` triples a session reproduced
      exactly.
    - ``longest_window_seconds``: W_max, the grid's longest window.
    - ``calibration_end_rule``: how calibration ends were set, in words; each split's end is its
      ``train.until_seconds``.
    """

    dataset: str
    regime: str
    seed: int
    times_seconds: np.ndarray
    configurations: tuple[Configuration, ...]
    splits: tuple[Split, ...]
    scores: tuple[ConfigurationScore, ...]
    replayed: tuple[tuple[str, str, str], ...]
    longest_window_seconds: float
    calibration_end_rule: str


def longest_window_seconds(configurations: Sequence[Configuration]) -> float:
    """Return W_max, the grid's longest window in s: what a split within a run ends its calibration
    before the test by (``within_run_split``). Raise ``ValueError`` for an empty grid."""
    if not configurations:
        raise ValueError("A sweep needs one or more configurations")
    return max(configuration.setup.window.window_seconds for configuration in configurations)


def check_calibration(splits: Sequence[Split], configurations: Sequence[Configuration]) -> None:
    """Raise ``ValueError`` unless every split within a run ends its calibration W_max of this
    grid before its test, so that every configuration trains on the same data and is graded on the
    same trials, or when splits of different kinds are mixed."""
    if len({split.calibration_end_rule for split in splits}) > 1:
        raise ValueError("A sweep's splits need one calibration end rule; don't mix their kinds")
    longest = longest_window_seconds(configurations)
    for split in splits:
        if split.test_start_seconds is None:
            continue
        expected = split.test_start_seconds - longest
        if split.train.until_seconds != expected:
            raise ValueError(
                f"{split.subject}: calibration ends at {split.train.until_seconds:g} s, but this "
                f"grid's longest window of {longest:g} s needs {expected:g} s; cut the split with "
                "longest_window_seconds(configurations)"
            )


def check_budget(configurations: Sequence[Configuration]) -> None:
    """Raise ``ValueError`` for an empty grid, a name used twice, one configuration listed under
    two ids, which would count towards the budget and search nothing new, or when the models of a
    label scheme have different numbers of configurations."""
    if not configurations:
        raise ValueError("A sweep needs one or more configurations")
    names = [configuration.name for configuration in configurations]
    twice = sorted({name for name in names if names.count(name) > 1})
    if twice:
        raise ValueError(f"Configurations {twice} are named twice; give each its own id")
    seen: dict[tuple[object, ...], str] = {}
    for configuration in configurations:
        other = seen.setdefault(configuration.identity, configuration.name)
        if other != configuration.name:
            raise ValueError(f"{other} and {configuration.name} are the same configuration")
    budgets: dict[str, dict[str, int]] = {}
    for configuration in configurations:
        models = budgets.setdefault(configuration.scheme, {})
        models[configuration.model] = models.get(configuration.model, 0) + 1
    for scheme, models in budgets.items():
        if len(set(models.values())) > 1:
            raise ValueError(
                f"{scheme}: models have different search budgets, {models}: give each the same "
                "number of configurations"
            )


def check_window_grids(configurations: Sequence[Configuration]) -> None:
    """Raise ``ValueError`` when configurations with one step cut their windows on different grids.

    The program's grid depends on the label delay (``WindowSpec.first_end`` keeps label times half a
    step off the baseline's end), so a delay that isn't a whole number of steps from another moves
    the windows by part of a step. It would then change more than the training labels: the features,
    and how much data a prediction has at a given time since onset.
    """
    grids: dict[float, tuple[str, float]] = {}
    for configuration in configurations:
        window = configuration.setup.window
        phase = window.first_end(0.0) % window.step_seconds
        name, known = grids.setdefault(window.step_seconds, (configuration.name, phase))
        apart = abs(phase - known)
        if min(apart, window.step_seconds - apart) > GRID_TOLERANCE_SECONDS:
            raise ValueError(
                f"{name} and {configuration.name} cut their windows on different grids; give "
                f"label delays a whole number of steps ({window.step_seconds:g} s) apart"
            )


def sweep(
    splits: Sequence[Split],
    configurations: Sequence[Configuration],
    *,
    seed: int = 0,
    times_seconds: np.ndarray = TRIAL_TIMES_SECONDS,
    replays: int = DEFAULT_REPLAYS,
    regime: Regime = CAUSAL,
    n_jobs: int = 1,
    progress: bool = False,
) -> SweepResults:
    """Return every split's curves under every configuration.

    ``splits`` are one dataset's, one or more per subject, each named. ``replays`` split ×
    configuration pairs, chosen from ``seed``, are replayed in a session (at most all of them); a
    replayable regime needs at least one, so no run goes unchecked. Subjects run in parallel on
    ``n_jobs`` processes, one job per subject for all of its splits, with ``seed`` passed to every
    estimator. With ``progress``, each job prints how far it is, about every 5 % of its
    configurations, and sklearn's warnings about constant features (``SelectKBest`` on a pair
    filled with one value; it ranks them last) are silenced so the lines stay readable.
    Raise ``ValueError`` for a grid that breaks the budget or cuts windows on different
    grids, and for splits not cut for this grid, of several datasets or named twice for a subject;
    ``SessionMismatch`` when a session differs.
    """
    check_budget(configurations)
    check_window_grids(configurations)
    check_calibration(splits, configurations)
    datasets = {split.dataset for split in splits}
    if len(datasets) != 1:
        raise ValueError(f"A sweep runs on the subjects of one dataset; got {sorted(datasets)}")
    named = [(split.subject, split.name) for split in splits]
    twice = sorted({pair for pair in named if named.count(pair) > 1})
    if twice:
        raise ValueError(f"Splits {twice} are given twice; name each split of a subject apart")
    if regime.replayable and replays < 1:
        raise ValueError("Every run replays at least one pair in a session; set replays ≥ 1")
    subjects = list(dict.fromkeys(split.subject for split in splits))
    ordered = sorted(splits, key=lambda split: subjects.index(split.subject))
    chosen = _replay_sample(len(ordered), len(configurations), replays, seed)
    replayed = [
        (ordered[split].subject, ordered[split].name, configurations[configuration].name)
        for split, configuration in sorted(chosen)
    ]
    jobs = (
        delayed(_score_subject)(
            [split for split in ordered if split.subject == subject],
            configurations,
            frozenset(
                (ordered[index].name, pick)
                for index, pick in chosen
                if ordered[index].subject == subject
            ),
            seed,
            times_seconds,
            regime,
            progress,
        )
        for subject in subjects
    )
    if progress:
        print(
            f"Scoring {len(subjects)} subjects, {len(ordered)} splits × {len(configurations)} "
            f"configurations, on {n_jobs} processes",
            flush=True,
        )
    per_subject = Parallel(n_jobs=n_jobs, verbose=10 if progress else 0)(jobs)
    return SweepResults(
        datasets.pop(),
        regime.name,
        seed,
        np.array(times_seconds, dtype=np.float64),
        tuple(configurations),
        tuple(ordered),
        tuple(score for subject in per_subject for score in subject),
        tuple(replayed) if regime.replayable else (),
        longest_window_seconds(configurations),
        splits[0].calibration_end_rule,
    )


def replay_pair(
    split: Split,
    configuration: Configuration,
    output: RegimeOutput,
    signals: SignalCache,
    folder: str | Path,
) -> None:
    """Raise ``SessionMismatch`` unless a session reproduces ``output`` for this subject and
    configuration exactly."""
    setup = configuration.setup
    status = replay(output.model, split.test, setup, folder)
    windows = signals.windows(split.test, setup)
    predictions = output.predictions
    issued = np.isin(predictions.ends, windows.ends[windows.in_trial])  # what a session issues
    check_against_session(
        Predictions(
            predictions.ends[issued],
            predictions.probabilities[issued],
            predictions.issued_times[issued],
            predictions.lag_seconds[issued],
        ),
        status,
        setup.classes,
        signals.prepared(split.test, setup).translated_markers,
    )


def _replay_sample(
    n_splits: int, n_configurations: int, replays: int, seed: int
) -> set[tuple[int, int]]:
    """Return ``replays`` (split, configuration) index pairs chosen from ``seed``."""
    total = n_splits * n_configurations
    picks = np.random.default_rng(seed).choice(total, size=min(replays, total), replace=False)
    return {(int(pick) // n_configurations, int(pick) % n_configurations) for pick in picks}


def quiet_constant_features() -> None:
    """Ignore sklearn's warnings about constant features from here on (``SelectKBest`` on a pair
    filled with one value; it ranks them last); call it inside ``warnings.catch_warnings``.

    The message lists the features as a numpy array, which wraps onto several lines when there
    are many, so its pattern must match across newlines."""
    for message in (r"(?s)Features .* are constant", "invalid value encountered in divide"):
        warnings.filterwarnings("ignore", message=message, module=r"sklearn\.feature_selection")


def _score_subject(
    splits: Sequence[Split],
    configurations: Sequence[Configuration],
    replayed: frozenset[tuple[str, int]],
    seed: int,
    times_seconds: np.ndarray,
    regime: Regime,
    progress: bool = False,
) -> list[ConfigurationScore]:
    """Return one subject's score on each of its splits under every configuration; one job of a
    sweep. ``replayed`` holds the (split name, configuration index) pairs to replay."""
    with warnings.catch_warnings():
        if progress:
            quiet_constant_features()
        return _score_subject_splits(
            splits, configurations, replayed, seed, times_seconds, regime, progress
        )


def _score_subject_splits(
    splits: Sequence[Split],
    configurations: Sequence[Configuration],
    replayed: frozenset[tuple[str, int]],
    seed: int,
    times_seconds: np.ndarray,
    regime: Regime,
    progress: bool,
) -> list[ConfigurationScore]:
    signals = SignalCache()
    scores = []
    total = len(splits) * len(configurations)
    every = max(1, total // PROGRESS_REPORTS)
    start = time.perf_counter()
    with tempfile.TemporaryDirectory() as folder:
        for split in splits:
            for index, configuration in enumerate(configurations):
                done = len(scores)
                if progress and done and done % every == 0:
                    elapsed = time.perf_counter() - start
                    left = elapsed / done * (total - done)
                    print(
                        f"  sub-{split.subject} {split.name}: {done} of {total} scored "
                        f"({100 * done / total:.0f} %), {elapsed / 60:.0f} min so far, about "
                        f"{left / 60:.0f} min left for this subject",
                        flush=True,
                    )
                try:
                    output = regime.predict(split, configuration, signals, seed)
                except ValueError as error:
                    raise ValueError(
                        f"{split.subject} {split.name} {configuration.name}: {error}"
                    ) from error
                if regime.replayable and (split.name, index) in replayed:
                    replay_pair(split, configuration, output, signals, folder)
                curves = score_groups(
                    output.predictions,
                    configuration.setup.classes,
                    split.test_trials,
                    times_seconds,
                    within_trial=False,
                )
                scores.append(
                    ConfigurationScore(
                        split.subject,
                        split.name,
                        configuration.scheme,
                        configuration.model,
                        configuration.id,
                        curves,
                    )
                )
    return scores


def _estimator_factory(
    configuration: Configuration, train: RecordingWindows, split: Split
) -> EstimatorFactory:
    """Return the factory ``fit`` calls: the configuration's estimator with its parameters,
    tuning ``inner_grid`` on ``train``'s windows by leaving out one group of trials at a time."""
    setup = configuration.setup

    def build(seed: int) -> object:
        estimator = configuration.factory(seed)
        if configuration.parameters:
            estimator.set_params(**configuration.parameters)
        if not configuration.inner_grid:
            return estimator
        groups = window_groups(train.ends, setup.window.delay_seconds, split.train_group_starts)
        folds = leave_one_group_out(train.ends, groups, setup.window.window_seconds)
        return GridSearchCV(
            estimator,
            {name: list(values) for name, values in configuration.inner_grid.items()},
            scoring="balanced_accuracy",
            cv=folds,
            error_score="raise",
        )

    return build
