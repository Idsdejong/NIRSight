"""The four label schemes on the own recording, leaving one run out (step 5).

    PYTHONUTF8=1 uv run python -m tools.experiments.own_recording_schemes \\
        --out reports/experiments/data/own-recording-schemes

eps-finger-tapping-2026 sub-01, runs 1–5 (``reports/experiments/own-recording-schemes.md``). Each
run is held out once and scored by a model trained on the other four, so every trial is tested
once; the five held-out runs' trials are pooled into one curve per scheme.

- **Rest** is the cued rest ``still`` plus the late rest, the last 10 s of each rest after a
  still, added in memory by ``with_late_rests`` (``LateRestCache``), in training and in the
  held-out run alike: 18 rests against 18 taps per run (``check_late_rests``).
- **Schemes**: L1, L2b, L3b and L3 of ``tools/datasets/finger_tapping.py``, their rest class
  accepting ``still`` and ``late rest`` (``own_scheme``).
- **Configurations**: the sweep's choice C (``047b7c4010``) and the program's default D
  (``d97983d73e``), the same grid points built on this dataset's setup with the baseline from the
  markers, then given balanced classes (``balanced``): C's logistic regression
  ``class_weight="balanced"``, D's LDA uniform priors.
- **Scoring**: every window (``within_trial=False``), t = −5 to 10 s; the sweep's trial rule (a
  trial counts from W_max − ½ s after its run's baseline ends).
- **Statistics** over trials: a bootstrap within class for CIs; permutation of the labels within
  each held-out run for the mean over 1–10 s and the level before onset against chance; a
  per-trial sign flip for the rise and for C minus D. Holm over the four schemes under C.

Writes ``settings.json``, ``trials.csv``, ``curves-schemes.csv``, ``groups.csv``,
``comparisons.csv``, ``recall-L3.csv``, ``confusion-L3b.csv``, ``null.csv`` and ``numbers.tex``
(through ``paper_numbers``), and prints the record's tables.
"""

from __future__ import annotations

import argparse
import json
import warnings
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from fnirs_analyses.classify.model import NO_CLASS, Classes
from fnirs_analyses.classify.scoring import TrialScores, score_trials
from fnirs_analyses.core.baseline import BaselineMarkers
from fnirs_analyses.core.events import Marker
from fnirs_analyses.session.preparation import PreparedRun
from tools.datasets.finger_tapping import L1, L2B, L3, L3B, LabelScheme
from tools.experiments.batch_scoring import held_out_predictions
from tools.experiments.finger_schemes import confusion_over
from tools.experiments.grid import BASE, MODELS, SPACE, Grid
from tools.experiments.offline_regimes import write_csv
from tools.experiments.paper_numbers import NamedNumber, write_numbers
from tools.experiments.results import tree_state
from tools.experiments.signal_cache import SignalCache, prepared_key
from tools.experiments.splits import first_gradable_offset
from tools.experiments.subject_statistics import holm
from tools.experiments.sweep import Configuration, longest_window_seconds
from tools.experiments.sweep_dataset import pair_count, refined
from tools.training.train_eps_finger_tapping_2026 import (
    LATE_REST,
    LATE_REST_SECONDS,
    STILL,
    with_late_rests,
)
from tools.training.training import (
    EstimatorFactory,
    TrainingSetup,
    balanced_logistic_regression,
    fit,
    logistic_regression,
    shrinkage_lda,
)

REPO_ROOT = Path(__file__).resolve().parents[2]

# EDIT THESE CONSTANTS
DATASET = REPO_ROOT / "data" / "bids" / "eps-finger-tapping-2026"
SUBJECT = "01"
RUNS = (1, 2, 3, 4, 5)
SEED = 0  # estimators, the bootstrap and the permutations
DRAWS = 10_000  # bootstrap draws and permutations each
CHUNK = 1_000  # draws computed at once
CHOSEN, DEFAULT = "chosen", "default"
# (name, the grid's model, the point's id): C, the sweep's overall choice; D, the program's default
CONFIGURATIONS = ((CHOSEN, "logistic", "047b7c4010"), (DEFAULT, "lda", "d97983d73e"))
DIFFERENCE = f"{CHOSEN} minus {DEFAULT}"
REST_NAME = "rest"  # the rest class's name in the schemes
FINGERS = ("thumb", "index", "middle", "ring", "little")
TIMES = np.arange(-5.0, 11.0)  # scored and reported
OBJECTIVE_SECONDS = (1.0, 10.0)
BEFORE_SECONDS = (-5.0, -1.0)  # the level before onset
PEAK_SECONDS = (0.0, 10.0)
NULL_AT_SECONDS = 5.0  # the single t of the smallest detectable accuracy
AT = {"at_0s": 0.0, "at_3s": 3.0, "at_6s": 6.0}
QUANTITIES = ("objective", "before_onset", "at_0s", "rise", "at_3s", "at_6s", "peak")
# Groups by the previous cued trial (a tap or a still); a late rest always follows a still.
STILL_GROUP, LATE_REST_GROUP = "still", "late rest"
AFTER_TAP, AFTER_STILL = "tap after tap", "tap after still"
GROUPS = (STILL_GROUP, LATE_REST_GROUP, AFTER_TAP, AFTER_STILL)
MATCHED_GROUPS = (STILL_GROUP, AFTER_TAP)  # the same previous trial: a tap
MATCHED = "matched"
TRIALS_FILE = "trials.csv"
CURVES_FILE = "curves-schemes.csv"
GROUPS_FILE = "groups.csv"
COMPARISONS_FILE = "comparisons.csv"
RECALL_FILE = "recall-L3.csv"
CONFUSION_FILE = "confusion-L3b.csv"
NULL_FILE = "null.csv"


# --- Schemes and configurations ---------------------------------------------------------------


def own_scheme(scheme: LabelScheme) -> LabelScheme:
    """Return ``scheme`` with its rest class accepting the cued rest and the late rest."""
    classes = tuple(
        (name, (STILL, LATE_REST) if name == REST_NAME else labels)
        for name, labels in scheme.classes.classes
    )
    return LabelScheme(scheme.name, Classes(classes))


SCHEMES = tuple(own_scheme(scheme) for scheme in (L1, L2B, L3B, L3))
SCHEMES_BY_NAME = {scheme.name: scheme for scheme in SCHEMES}
WITH_REST = tuple(scheme.name for scheme in SCHEMES if REST_NAME in scheme.classes.names)
# The curves reported: each scheme, and the matched control of those with rest, after it.
CURVES = ("L1", f"L1 {MATCHED}", "L2b", "L3b", "L3", f"L3 {MATCHED}")


def scheme_of(curve: str) -> str:
    """Return the scheme a curve's name starts with."""
    return curve.split()[0]


def setup_for(classes: Classes) -> TrainingSetup:
    """Return the dataset's setup for ``classes``, with the baseline from the markers."""
    return replace(TrainingSetup.from_dataset(DATASET, classes), baseline_rule=BaselineMarkers())


def grid_for(scheme: LabelScheme, n_pairs: int) -> Grid:
    """Return the sweep's grid on this dataset's setup and ``scheme``'s classes."""
    rest = REST_NAME if REST_NAME in scheme.classes.names else None
    return Grid(scheme.name, setup_for(scheme.classes), SPACE, BASE, MODELS, n_pairs, rest)


def balanced(configuration: Configuration) -> Configuration:
    """Return ``configuration`` with classes that weigh the same: the logistic regression with
    ``class_weight="balanced"``, the LDA with uniform priors. Raise ``ValueError`` for another
    estimator or one tuned inside calibration."""
    if configuration.inner_grid:
        raise ValueError(f"{configuration.name} tunes itself; it isn't C or D")
    if configuration.factory is logistic_regression:
        return replace(configuration, factory=balanced_logistic_regression)
    if configuration.factory is shrinkage_lda:
        k = len(configuration.setup.classes)
        priors = tuple(1.0 / k for _ in range(k))
        parameters = {**configuration.parameters, "lineardiscriminantanalysis__priors": priors}
        return replace(configuration, parameters=parameters)
    raise ValueError(f"{configuration.name}: no balanced form of {configuration.factory.__name__}")


def configurations() -> tuple[dict[tuple[str, str], Configuration], float]:
    """Return each configuration by (name, scheme), balanced, and the grid's longest window.

    C and D are found by id in L1's grid (the sweep's refine grid, so the same points), then
    rebuilt on each scheme's classes. Raise ``ValueError`` when an id isn't found or a scheme's
    point differs from L1's in anything but its classes.
    """
    n_pairs = pair_count(recording(RUNS[0]))
    l1 = grid_for(SCHEMES_BY_NAME["L1"], n_pairs)
    every = refined(l1)
    found: dict[tuple[str, str], Configuration] = {}
    for name, model, point_id in CONFIGURATIONS:
        matches = [item for item in every if item.model == model and item.id == point_id]
        if len(matches) != 1:
            raise ValueError(f"L1's grid has {len(matches)} {model} points {point_id}; expected 1")
        (reference,) = matches
        (spec,) = [item for item in l1.models if item.name == model]
        for scheme in SCHEMES:
            built = grid_for(scheme, n_pairs).configuration(spec, reference.values)
            if built.id != point_id or built.parameters != reference.parameters:
                raise ValueError(f"{scheme.name}: the point gives {built.name}, not {point_id}")
            if replace(built.setup, classes=reference.setup.classes) != reference.setup:
                raise ValueError(f"{scheme.name}: {built.name}'s setup differs beyond classes")
            found[name, scheme.name] = balanced(built)
    return found, longest_window_seconds(every)


def estimator(configuration: Configuration) -> EstimatorFactory:
    """Return the factory ``fit`` calls: the configuration's estimator with its parameters."""

    def build(seed: int) -> object:
        made = configuration.factory(seed)
        if configuration.parameters:
            made.set_params(**configuration.parameters)
        return made

    return build


# --- Late rests -------------------------------------------------------------------------------


def recording(run: int) -> Path:
    """Return the file of the subject's run ``run``."""
    return (
        DATASET / f"sub-{SUBJECT}" / "nirs" / f"sub-{SUBJECT}_task-motor_run-{run:02d}_nirs.snirf"
    )


class LateRestCache(SignalCache):
    """A ``SignalCache`` whose prepared runs hold a ``late rest`` marker for each rest after a
    still (``with_late_rests``), so every window is labelled with the paper's rest class. The
    signal doesn't depend on the markers, only the labels do."""

    def __init__(self) -> None:
        super().__init__()
        self._late: dict[tuple[object, ...], PreparedRun] = {}

    def prepared(self, path: Path, setup: TrainingSetup) -> PreparedRun:
        key = (path, *prepared_key(setup))
        if key not in self._late:
            run = super().prepared(path, setup)
            markers = with_late_rests(run.markers, run.settings.markers, LATE_REST_SECONDS)
            self._late[key] = replace(run, markers=markers)
        return self._late[key]


def class_trials(markers: Sequence[Marker], classes: Classes) -> dict[str, int]:
    """Return the number of translated ``markers`` in each class, by class name."""
    counts = {name: 0 for name in classes.names}
    for marker in markers:
        index = classes.index_of(marker.value)
        if index != NO_CLASS:
            counts[classes.names[index]] += 1
    return counts


def check_late_rests(prepared: PreparedRun) -> dict[str, int]:
    """Return a prepared run's L1 trials by class; raise ``ValueError`` unless rest (still + late
    rest) and tap have 18 each, as the protocol gives."""
    counts = class_trials(prepared.translated_markers, SCHEMES_BY_NAME["L1"].classes)
    if set(counts.values()) != {18}:
        raise ValueError(f"{prepared.ref.describe()}: {counts}; expected 18 rests and 18 taps")
    return counts


def gradable(prepared: PreparedRun, longest: float) -> tuple[Marker, ...]:
    """Return the run's translated markers from the sweep's first gradable time on: W_max − ½ s
    after its baseline ends."""
    start = prepared.baseline.end + first_gradable_offset(longest)
    return tuple(marker for marker in prepared.translated_markers if marker.time >= start)


def trial_groups(markers: Sequence[Marker]) -> dict[float, str]:
    """Return each trial's group by its onset, from the translated ``markers``: a still, a late
    rest, or a tap by its previous cued trial (a tap or a still). The first tap has none ("")."""
    found: dict[float, str] = {}
    previous: str | None = None
    for marker in markers:
        name = marker.value
        if name == LATE_REST:
            found[marker.time] = LATE_REST_GROUP
            continue
        if name == STILL:
            found[marker.time] = STILL_GROUP
        elif name in FINGERS:
            if previous is None:
                found[marker.time] = ""
            else:
                found[marker.time] = AFTER_STILL if previous == STILL else AFTER_TAP
        else:
            continue
        previous = name
    return found


# --- Scoring ----------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class Pooled:
    """One curve's trials, pooled over the held-out runs, in run and onset order.

    - ``predicted``: ``(n, m)`` class index at each of ``TIMES``; ``NO_CLASS`` where unscored.
    - ``expected``, ``runs``, ``onsets``: ``(n,)``; ``names``, ``groups``: each trial's marker
      name and group.
    """

    classes: Classes
    predicted: np.ndarray
    expected: np.ndarray
    runs: np.ndarray
    onsets: np.ndarray
    names: tuple[str, ...]
    groups: tuple[str, ...]

    @property
    def right(self) -> np.ndarray:
        return self.predicted == self.expected[:, None]

    @property
    def scored(self) -> np.ndarray:
        return self.predicted != NO_CLASS

    def subset(self, keep: np.ndarray) -> Pooled:
        """Return the trials where ``keep (n,)`` is true."""
        return Pooled(
            self.classes,
            self.predicted[keep],
            self.expected[keep],
            self.runs[keep],
            self.onsets[keep],
            tuple(n for n, k in zip(self.names, keep, strict=True) if k),
            tuple(g for g, k in zip(self.groups, keep, strict=True) if k),
        )

    def matched(self) -> Pooled:
        """Return the matched control: stills and taps after a tap."""
        return self.subset(np.array([group in MATCHED_GROUPS for group in self.groups]))

    def scores(self) -> TrialScores:
        """Return the pooled trials as ``score_trials`` would score them together."""
        return pooled_scores(self.predicted, self.expected, self.onsets, len(self.classes))


def pooled_scores(
    predicted: np.ndarray, expected: np.ndarray, onsets: np.ndarray, n_classes: int
) -> TrialScores:
    """Return trial scores of ``predicted (n, m)`` against ``expected (n,)`` at ``TIMES``, computed
    as ``score_trials`` does: each class's recall over its scored trials, their mean."""
    recall = np.stack(
        [
            _recall(predicted[expected == k] == k, predicted[expected == k] != NO_CLASS)
            for k in range(n_classes)
        ],
        axis=-1,
    )
    counted = (predicted != NO_CLASS).sum(axis=0)
    return TrialScores(
        TIMES,
        onsets,
        expected,
        predicted,
        _mean_over_classes(recall),
        recall,
        counted,
        1.0 / n_classes,
    )


def _recall(right: np.ndarray, scored: np.ndarray) -> np.ndarray:
    """Return the share right over the trials axis (−2) where scored; NaN without one."""
    n = scored.sum(axis=-2)
    hits = (right & scored).sum(axis=-2)
    return np.where(n > 0, hits / np.maximum(n, 1), np.nan)


def _mean_over_classes(recall: np.ndarray) -> np.ndarray:
    """Return the mean of ``recall (..., c)`` over the classes present (not NaN); NaN for none."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanmean(recall, axis=-1)


def score_runs(
    cache: LateRestCache,
    configuration: Configuration,
    longest: float,
    training: Mapping[int, Sequence[int]] | None = None,
) -> Pooled:
    """Return the configuration's trials over the held-out runs: each run scored by a model fitted
    on every window with a class of the other runs, every window predicted. ``training`` gives a
    held-out run's training runs instead (the twin-out check); a run it leaves out keeps the
    others."""
    setup = configuration.setup
    classes = setup.classes
    parts = []
    for held_out in RUNS:
        others = [run for run in RUNS if run != held_out]
        runs = others if training is None else training.get(held_out, others)
        if held_out in runs:
            raise ValueError(f"Run {held_out} can't train the model it is held out from")
        train = [cache.windows(recording(run), setup).used() for run in runs]
        model = fit(
            train,
            setup,
            f"sub-{SUBJECT}-run-{held_out}-held-out-{configuration.name}",
            configuration.model,
            estimator(configuration),
            SEED,
        )
        test = cache.windows(recording(held_out), setup)
        prepared = cache.prepared(recording(held_out), setup)
        scores = score_trials(
            held_out_predictions(model, test, every_window=True),
            classes,
            gradable(prepared, longest),
            TIMES,
            within_trial=False,
        )
        groups = trial_groups(prepared.translated_markers)
        names = {m.time: m.value for m in prepared.translated_markers}
        parts.append((held_out, scores, names, groups))
    return Pooled(
        classes,
        np.vstack([scores.predicted for _, scores, _, _ in parts]),
        np.concatenate([scores.expected for _, scores, _, _ in parts]),
        np.concatenate([np.full(len(s.onsets), run) for run, s, _, _ in parts]),
        np.concatenate([scores.onsets for _, scores, _, _ in parts]),
        tuple(names[float(t)] for _, s, names, _ in parts for t in s.onsets),
        tuple(groups[float(t)] for _, s, _, groups in parts for t in s.onsets),
    )


# --- Quantities -------------------------------------------------------------------------------


def within(seconds: tuple[float, float]) -> np.ndarray:
    """Return which of ``TIMES`` lie within ``seconds``, both inclusive."""
    return (TIMES >= seconds[0]) & (TIMES <= seconds[1])


def index_of(t: float) -> int:
    return int(np.flatnonzero(np.isclose(TIMES, t))[0])


def peak_time(curve: np.ndarray) -> float:
    """Return the time of the curve's highest value within ``PEAK_SECONDS``, the first on a tie."""
    inside = np.flatnonzero(within(PEAK_SECONDS))
    return float(TIMES[inside[int(np.nanargmax(curve[inside]))]])


def quantities(curves: np.ndarray, peak_at: float) -> dict[str, np.ndarray]:
    """Return each of ``QUANTITIES`` of ``curves (..., m)`` on ``TIMES``; the peak at
    ``peak_at``."""
    objective = curves[..., within(OBJECTIVE_SECONDS)].mean(axis=-1)
    before = curves[..., within(BEFORE_SECONDS)].mean(axis=-1)
    found = {"objective": objective, "before_onset": before, "rise": objective - before}
    for name, t in AT.items():
        found[name] = curves[..., index_of(t)]
    found["peak"] = curves[..., index_of(peak_at)]
    return found


# --- Bootstrap, permutations, sign flips ------------------------------------------------------


def bootstrap_indices(expected: np.ndarray, n_classes: int, seed: int) -> list[np.ndarray]:
    """Return per class ``(DRAWS, n_k)`` trial indices drawn with replacement from that class's
    trials; an empty array for a class without one."""
    rng = np.random.default_rng(seed)
    found = []
    for k in range(n_classes):
        members = np.flatnonzero(expected == k)
        found.append(
            members[rng.integers(0, len(members), (DRAWS, len(members)))]
            if len(members)
            else np.empty((DRAWS, 0), dtype=np.int64)
        )
    return found


def bootstrap_recall(pooled: Pooled, draws: Sequence[np.ndarray]) -> np.ndarray:
    """Return each class's recall curve in every draw, ``(DRAWS, m, c)``."""
    right, scored = pooled.right, pooled.scored
    return np.stack([_recall(right[idx], scored[idx]) for idx in draws], axis=-1)


def bootstrap_curves(pooled: Pooled, draws: Sequence[np.ndarray]) -> np.ndarray:
    """Return the balanced-accuracy curve of every draw, ``(DRAWS, m)``."""
    return _mean_over_classes(bootstrap_recall(pooled, draws))


def permuted_labels(expected: np.ndarray, runs: np.ndarray, seed: int) -> np.ndarray:
    """Return ``(DRAWS, n)`` labels, each draw ``expected`` shuffled within each run."""
    rng = np.random.default_rng(seed)
    found = np.empty((DRAWS, len(expected)), dtype=expected.dtype)
    for run in np.unique(runs):
        members = np.flatnonzero(runs == run)
        found[:, members] = rng.permuted(np.tile(expected[members], (DRAWS, 1)), axis=1)
    return found


def null_curves(pooled: Pooled, labels: np.ndarray) -> np.ndarray:
    """Return the balanced-accuracy curve under each row of ``labels (DRAWS, n)``, the predictions
    kept, ``(DRAWS, m)``."""
    predicted, scored = pooled.predicted, pooled.scored
    out = np.empty((len(labels), len(TIMES)))
    for start in range(0, len(labels), CHUNK):
        chunk = labels[start : start + CHUNK]
        recall = []
        for k in range(len(pooled.classes)):
            of_class = (chunk == k)[:, :, None] & scored[None]
            right = of_class & (predicted[None] == k)
            n = of_class.sum(axis=1)
            recall.append(np.where(n > 0, right.sum(axis=1) / np.maximum(n, 1), np.nan))
        out[start : start + CHUNK] = _mean_over_classes(np.stack(recall, axis=-1))
    return out


def two_sided_p(observed: float, null: np.ndarray, centre: float) -> float:
    """Return the permutation p: (1 + draws at least as far from ``centre``) / (1 + draws)."""
    extreme = np.abs(null - centre) >= abs(observed - centre) - 1e-12
    return float((1 + extreme.sum()) / (1 + len(null)))


def per_trial_share(pooled: Pooled, seconds: tuple[float, float]) -> np.ndarray:
    """Return each trial's share right over its scored times within ``seconds``; NaN for none."""
    columns = within(seconds)
    right, scored = pooled.right[:, columns], pooled.scored[:, columns]
    n = scored.sum(axis=1)
    return np.where(n > 0, (right & scored).sum(axis=1) / np.maximum(n, 1), np.nan)


def class_weights(expected: np.ndarray, n_classes: int) -> np.ndarray:
    """Return each trial's weight 1 / (c · n_class), so that the weighted sum of per-trial values
    is their balanced mean."""
    counts = np.bincount(expected, minlength=n_classes)
    present = int((counts > 0).sum())
    return 1.0 / (present * counts[expected])


def sign_flip_p(values: np.ndarray, expected: np.ndarray, n_classes: int, seed: int) -> float:
    """Return the two-sided sign-flip p of the balanced mean of per-trial ``values`` against 0;
    trials with a NaN value are left out."""
    keep = np.isfinite(values)
    values, expected = values[keep], expected[keep]
    weighted = values * class_weights(expected, n_classes)
    rng = np.random.default_rng(seed)
    signs = rng.choice(np.array([-1.0, 1.0]), size=(DRAWS, len(values)))
    return two_sided_p(float(weighted.sum()), signs @ weighted, 0.0)


# --- One curve's analysis ---------------------------------------------------------------------


@dataclass(frozen=True, slots=True, eq=False)
class CurveResult:
    """A curve's observed values with their bootstrap draws, and, when tested, the nulls.

    - ``curve``: ``(m,)``; ``draws``: ``(DRAWS, m)``; ``recall``: ``(m, c)``, ``recall_draws``:
      ``(DRAWS, m, c)``; ``n_trials``: per class.
    - ``null``: ``(DRAWS, m)`` under the labels permuted within run; ``rise_p``: the sign flip's.
    """

    name: str
    configuration: str
    pooled: Pooled
    curve: np.ndarray
    draws: np.ndarray
    recall: np.ndarray
    recall_draws: np.ndarray
    peak_at: float
    null: np.ndarray | None = None
    rise_p: float | None = None

    @property
    def chance(self) -> float:
        return 1.0 / len(self.pooled.classes)

    def observed(self) -> dict[str, float]:
        return {k: float(v) for k, v in quantities(self.curve, self.peak_at).items()}

    def intervals(self) -> dict[str, tuple[float, float]]:
        found = quantities(self.draws, self.peak_at)
        return {k: _interval(v) for k, v in found.items()}

    def p_values(self) -> dict[str, float]:
        """Return (a) the mean over 1–10 s and (b) the level before onset against chance, and (c)
        the rise against 0; empty when not tested."""
        if self.null is None or self.rise_p is None:
            return {}
        observed = self.observed()
        null = quantities(self.null, self.peak_at)
        return {
            "objective": two_sided_p(observed["objective"], null["objective"], self.chance),
            "before_onset": two_sided_p(
                observed["before_onset"], null["before_onset"], self.chance
            ),
            "rise": self.rise_p,
        }


def _interval(values: np.ndarray) -> tuple[float, float]:
    low, high = np.nanpercentile(values, [2.5, 97.5])
    return float(low), float(high)


def analyse(name: str, configuration: str, pooled: Pooled, *, tested: bool) -> CurveResult:
    """Return a curve's analysis: bootstrap always, the permutation nulls when ``tested``."""
    scores = pooled.scores()
    draws = bootstrap_indices(pooled.expected, len(pooled.classes), SEED)
    recall_draws = bootstrap_recall(pooled, draws)
    curve = scores.balanced_accuracy
    null = rise_p = None
    if tested:
        null = null_curves(pooled, permuted_labels(pooled.expected, pooled.runs, SEED))
        rise = per_trial_share(pooled, OBJECTIVE_SECONDS) - per_trial_share(pooled, BEFORE_SECONDS)
        rise_p = sign_flip_p(rise, pooled.expected, len(pooled.classes), SEED)
    return CurveResult(
        name,
        configuration,
        pooled,
        curve,
        _mean_over_classes(recall_draws),
        scores.recall,
        recall_draws,
        peak_time(curve),
        null,
        rise_p,
    )


def onset(result: CurveResult) -> float | None:
    """Return the first t ≥ 1 s whose bootstrap interval lies above the curve's level before
    onset; None when there is none."""
    level = result.observed()["before_onset"]
    lows = np.nanpercentile(result.draws, 2.5, axis=0)
    for index in np.flatnonzero(TIMES >= 1.0):
        if lows[index] > level:
            return float(TIMES[index])
    return None


def difference(chosen: CurveResult, default: CurveResult) -> dict[str, float]:
    """Return R8: C minus D in the mean over 1–10 s on the same trials, its bootstrap interval
    (the same resampled trials for both) and the sign-flip p of the per-trial differences."""
    a, b = chosen.pooled, default.pooled
    if not (np.array_equal(a.onsets, b.onsets) and np.array_equal(a.expected, b.expected)):
        raise ValueError(f"{chosen.name}: C and D don't score the same trials")
    value = chosen.observed()["objective"] - default.observed()["objective"]
    low, high = _interval(
        quantities(chosen.draws, chosen.peak_at)["objective"]
        - quantities(default.draws, default.peak_at)["objective"]
    )
    per_trial = per_trial_share(a, OBJECTIVE_SECONDS) - per_trial_share(b, OBJECTIVE_SECONDS)
    p = sign_flip_p(per_trial, a.expected, len(a.classes), SEED)
    return {"value": value, "ci_low": low, "ci_high": high, "p": p}


# --- Rows -------------------------------------------------------------------------------------


def _class_name(classes: Classes, index: int) -> str:
    return "" if index == NO_CLASS else classes.names[index]


def trial_rows(results: Mapping[tuple[str, str], CurveResult]) -> list[dict[str, object]]:
    """Return a row per configuration, scheme, trial and t: its class, group, whether it is in
    the matched control, the prediction and whether it is right."""
    rows = []
    for (configuration, curve), result in results.items():
        if curve not in SCHEMES_BY_NAME:
            continue
        pooled = result.pooled
        for i in range(len(pooled.expected)):
            for j, t in enumerate(TIMES):
                predicted = int(pooled.predicted[i, j])
                rows.append(
                    {
                        "configuration": configuration,
                        "scheme": curve,
                        "run": int(pooled.runs[i]),
                        "onset_seconds": round(float(pooled.onsets[i]), 6),
                        "marker": pooled.names[i],
                        "class": _class_name(pooled.classes, int(pooled.expected[i])),
                        "group": pooled.groups[i],
                        "matched": "yes" if pooled.groups[i] in MATCHED_GROUPS else "no",
                        "t_seconds": float(t),
                        "predicted": _class_name(pooled.classes, predicted),
                        "right": ""
                        if predicted == NO_CLASS
                        else int(predicted == pooled.expected[i]),
                    }
                )
    return rows


def curve_rows(results: Mapping[tuple[str, str], CurveResult]) -> list[dict[str, object]]:
    """Return a row per configuration, curve and t: balanced accuracy, bootstrap CI, trials."""
    rows = []
    for (configuration, curve), result in results.items():
        low, high = np.nanpercentile(result.draws, [2.5, 97.5], axis=0)
        counted = result.pooled.scored.sum(axis=0)
        for j, t in enumerate(TIMES):
            rows.append(
                {
                    "configuration": configuration,
                    "curve": curve,
                    "chance": result.chance,
                    "t_seconds": float(t),
                    "balanced_accuracy": float(result.curve[j]),
                    "ci_low": float(low[j]),
                    "ci_high": float(high[j]),
                    "trials": int(counted[j]),
                }
            )
    return rows


def group_rows(results: Mapping[tuple[str, str], CurveResult]) -> list[dict[str, object]]:
    """Return L1's share right per group and t, with the trials counted, per configuration; and
    the balanced accuracy of all trials and of the matched ones."""
    rows = []
    for name, _, _ in CONFIGURATIONS:
        pooled = results[name, "L1"].pooled
        for group in (*GROUPS, "all", MATCHED):
            if group == "all":
                share, n = results[name, "L1"].curve, pooled.scored.sum(axis=0)
            elif group == MATCHED:
                share, n = results[name, f"L1 {MATCHED}"].curve, pooled.matched().scored.sum(axis=0)
            else:
                members = pooled.subset(np.array([g == group for g in pooled.groups]))
                share = _recall(members.right, members.scored)
                n = members.scored.sum(axis=0)
            for j, t in enumerate(TIMES):
                rows.append(
                    {
                        "configuration": name,
                        "group": group,
                        "t_seconds": float(t),
                        "right": float(share[j]),
                        "trials": int(n[j]),
                    }
                )
    return rows


FAMILY_TESTS = {"objective": "a", "before_onset": "b", "rise": "c"}


def comparison_rows(
    results: Mapping[tuple[str, str], CurveResult],
    differences: Mapping[str, Mapping[str, float]],
    onsets: Mapping[str, float | None],
) -> list[dict[str, object]]:
    """Return per configuration, curve and quantity its value and bootstrap CI, with (a)–(c) for
    the chosen configuration's curves, Holm-corrected over the four schemes; R8; the onsets."""
    rows: list[dict[str, object]] = []
    family: dict[str, dict[str, float]] = {}
    for (configuration, curve), result in results.items():
        observed, intervals, p_values = result.observed(), result.intervals(), result.p_values()
        n = np.bincount(result.pooled.expected, minlength=len(result.pooled.classes))
        for quantity in QUANTITIES:
            row: dict[str, object] = {
                "configuration": configuration,
                "curve": curve,
                "quantity": quantity,
                "chance": result.chance,
                "value": observed[quantity],
                "ci_low": intervals[quantity][0],
                "ci_high": intervals[quantity][1],
                "t_seconds": result.peak_at if quantity == "peak" else "",
                "trials": int(n.sum()),
                "test": "",
                "against": "",
                "p": "",
                "p_holm": "",
            }
            if quantity in p_values:
                test = FAMILY_TESTS[quantity]
                row.update(
                    test=test,
                    against=0.0 if quantity == "rise" else result.chance,
                    p=p_values[quantity],
                )
                if curve in SCHEMES_BY_NAME:
                    family.setdefault(test, {})[curve] = p_values[quantity]
            rows.append(row)
    for test, tests in family.items():
        adjusted = holm(tests)
        for row in rows:
            if row["test"] == test and row["curve"] in adjusted:
                row["p_holm"] = adjusted[str(row["curve"])]
    for curve, found in differences.items():
        rows.append(
            {
                "configuration": DIFFERENCE,
                "curve": curve,
                "quantity": "objective",
                "chance": 0.0,
                "value": found["value"],
                "ci_low": found["ci_low"],
                "ci_high": found["ci_high"],
                "t_seconds": "",
                "trials": int(len(results[CHOSEN, curve].pooled.expected)),
                "test": "paired sign flip",
                "against": 0.0,
                "p": found["p"],
                "p_holm": "",
            }
        )
    for configuration, found in onsets.items():
        rows.append(
            {
                "configuration": configuration,
                "curve": f"L1 {MATCHED}",
                "quantity": "onset",
                "chance": 0.5,
                "value": "",
                "ci_low": "",
                "ci_high": "",
                "t_seconds": "none" if found is None else found,
                "trials": int(len(results[configuration, f"L1 {MATCHED}"].pooled.expected)),
                "test": "",
                "against": "",
                "p": "",
                "p_holm": "",
            }
        )
    return rows


def null_rows(results: Mapping[tuple[str, str], CurveResult]) -> list[dict[str, object]]:
    """Return per tested curve the 95th percentile of the permutation null for the mean over
    1–10 s and for t = ``NULL_AT_SECONDS``: the smallest accuracy that differs from chance."""
    rows = []
    for (configuration, curve), result in results.items():
        if result.null is None:
            continue
        for quantity, values in (
            ("objective", result.null[:, within(OBJECTIVE_SECONDS)].mean(axis=1)),
            (f"at_{NULL_AT_SECONDS:g}s", result.null[:, index_of(NULL_AT_SECONDS)]),
        ):
            rows.append(
                {
                    "configuration": configuration,
                    "curve": curve,
                    "quantity": quantity,
                    "chance": result.chance,
                    "null_mean": float(np.nanmean(values)),
                    "null_p95": float(np.nanpercentile(values, 95)),
                }
            )
    return rows


def recall_rows(results: Mapping[tuple[str, str], CurveResult]) -> list[dict[str, object]]:
    """Return L3's recall per configuration and class, averaged over 1–10 s, with its CI."""
    rows = []
    for configuration, _, _ in CONFIGURATIONS:
        result = results[configuration, "L3"]
        columns = within(OBJECTIVE_SECONDS)
        observed = result.recall[columns].mean(axis=0)
        draws = result.recall_draws[:, columns].mean(axis=1)
        n = np.bincount(result.pooled.expected, minlength=len(result.pooled.classes))
        for k, name in enumerate(result.pooled.classes.names):
            low, high = _interval(draws[:, k])
            rows.append(
                {
                    "configuration": configuration,
                    "class": name,
                    "recall": float(observed[k]),
                    "ci_low": low,
                    "ci_high": high,
                    "trials": int(n[k]),
                }
            )
    return rows


def confusion_rows(results: Mapping[tuple[str, str], CurveResult]) -> list[dict[str, object]]:
    """Return L3b's confusion over 1–10 s per configuration, rows true (each sums to 1)."""
    rows = []
    for configuration, _, _ in CONFIGURATIONS:
        result = results[configuration, "L3b"]
        matrix = confusion_over(result.pooled.scores(), OBJECTIVE_SECONDS)
        names = result.pooled.classes.names
        for i, true in enumerate(names):
            for j, predicted in enumerate(names):
                rows.append(
                    {
                        "configuration": configuration,
                        "true": true,
                        "predicted": predicted,
                        "proportion": float(matrix[i, j]),
                    }
                )
    return rows


# --- Numbers ----------------------------------------------------------------------------------

CONFIGURATION_WORDS = {CHOSEN: "Chosen", DEFAULT: "Default", DIFFERENCE: "ChosenMinusDefault"}
CURVE_WORDS = {
    "L1": "LOne",
    f"L1 {MATCHED}": "LOneMatched",
    "L2b": "LTwoB",
    "L3b": "LThreeB",
    "L3": "LThree",
    f"L3 {MATCHED}": "LThreeMatched",
}
QUANTITY_WORDS = {
    "objective": "Objective",
    "before_onset": "BeforeOnset",
    "at_0s": "AtZero",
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
P_FORMAT = ".2g"


def numbers(comparisons: Sequence[Mapping[str, object]]) -> list[NamedNumber]:
    """Return F2's own-recording numbers, R8's and the smallest detectable accuracies, all prefixed
    ``own``."""
    found = []
    for configuration, _, _ in CONFIGURATIONS:
        for curve in CURVES:
            for quantity in QUANTITIES:
                stem = (
                    f"own{CONFIGURATION_WORDS[configuration]}{CURVE_WORDS[curve]}"
                    f"{QUANTITY_WORDS[quantity]}"
                )
                where = {"configuration": configuration, "curve": curve, "quantity": quantity}
                for column, word in (("value", "Mean"), ("ci_low", "CiLow"), ("ci_high", "CiHigh")):
                    found.append(NamedNumber(f"{stem}{word}", COMPARISONS_FILE, where, column))
                if quantity == "peak":
                    found.append(
                        NamedNumber(
                            f"{stem}Time", COMPARISONS_FILE, where, "t_seconds", number_format=".0f"
                        )
                    )
                if configuration == CHOSEN and quantity in FAMILY_TESTS:
                    columns = [("p", "P")]
                    if curve in SCHEMES_BY_NAME:
                        columns.append(("p_holm", "HolmP"))
                    for column, word in columns:
                        found.append(
                            NamedNumber(
                                f"{stem}{word}",
                                COMPARISONS_FILE,
                                where,
                                column,
                                number_format=P_FORMAT,
                            )
                        )
    for curve in ("L1", f"L1 {MATCHED}"):
        stem = f"ownChosenMinusDefault{CURVE_WORDS[curve]}Objective"
        where = {"configuration": DIFFERENCE, "curve": curve, "quantity": "objective"}
        for column, word in (("value", "Mean"), ("ci_low", "CiLow"), ("ci_high", "CiHigh")):
            found.append(NamedNumber(f"{stem}{word}", COMPARISONS_FILE, where, column))
        found.append(NamedNumber(f"{stem}P", COMPARISONS_FILE, where, "p", number_format=P_FORMAT))
    for row in comparisons:
        if row["quantity"] == "onset" and row["t_seconds"] != "none":
            word = CONFIGURATION_WORDS[str(row["configuration"])]
            where = {"configuration": str(row["configuration"]), "quantity": "onset"}
            found.append(
                NamedNumber(
                    f"own{word}LOneMatchedOnsetTime",
                    COMPARISONS_FILE,
                    where,
                    "t_seconds",
                    number_format=".0f",
                )
            )
    for curve in CURVES:
        for quantity, word in (("objective", "Objective"), (f"at_{NULL_AT_SECONDS:g}s", "AtFive")):
            where = {"configuration": CHOSEN, "curve": curve, "quantity": quantity}
            found.append(
                NamedNumber(
                    f"ownChosen{CURVE_WORDS[curve]}Detectable{word}", NULL_FILE, where, "null_p95"
                )
            )
    for configuration, _, _ in CONFIGURATIONS:
        prefix = f"own{CONFIGURATION_WORDS[configuration]}"
        for name in SCHEMES_BY_NAME["L3"].classes.names:
            where = {"configuration": configuration, "class": name}
            for column, word in (("recall", "Mean"), ("ci_low", "CiLow"), ("ci_high", "CiHigh")):
                found.append(
                    NamedNumber(
                        f"{prefix}LThreeRecall{CLASS_WORDS[name]}{word}", RECALL_FILE, where, column
                    )
                )
        names = SCHEMES_BY_NAME["L3b"].classes.names
        for true in names:
            for predicted in names:
                found.append(
                    NamedNumber(
                        f"{prefix}LThreeBConfusion{CLASS_WORDS[true]}As{CLASS_WORDS[predicted]}",
                        CONFUSION_FILE,
                        {"configuration": configuration, "true": true, "predicted": predicted},
                        "proportion",
                    )
                )
    return found


# --- The record's tables ----------------------------------------------------------------------


def _ci(value: float, low: float, high: float, sign: str = "") -> str:
    return f"{value:{sign}.3f} ({low:{sign}.3f} to {high:{sign}.3f})"


def _p(value: object) -> str:
    return "" if value == "" else f"{float(value):.2g}"


def report(
    comparisons: Sequence[Mapping[str, object]],
    curves: Sequence[Mapping[str, object]],
    groups: Sequence[Mapping[str, object]],
    nulls: Sequence[Mapping[str, object]],
    recall: Sequence[Mapping[str, object]],
    confusion: Sequence[Mapping[str, object]],
) -> str:
    """Return the record's tables as Markdown."""
    by = {(r["configuration"], r["curve"], r["quantity"]): r for r in comparisons}
    columns = ("before_onset", "at_0s", "objective", "rise", "at_3s", "at_6s")
    lines = []
    for configuration, _, _ in CONFIGURATIONS:
        lines += [
            f"{configuration}, value (bootstrap 95 % CI):",
            "",
            "| Curve | Chance | Before onset (−5 to −1 s) | t = 0 s | Mean over 1–10 s | Rise | "
            "t = 3 s | t = 6 s | Peak (time) |",
            "|---|---:|---|---|---|---|---|---|---|",
        ]
        for curve in CURVES:
            cells = []
            for quantity in columns:
                row = by[configuration, curve, quantity]
                sign = "+" if quantity == "rise" else ""
                cells.append(
                    _ci(float(row["value"]), float(row["ci_low"]), float(row["ci_high"]), sign)
                )
            top = by[configuration, curve, "peak"]
            cells.append(
                f"{_ci(float(top['value']), float(top['ci_low']), float(top['ci_high']))} "
                f"({float(top['t_seconds']):g} s)"
            )
            chance = float(by[configuration, curve, "objective"]["chance"])
            lines.append(f"| {curve} | {chance:.3f} | " + " | ".join(cells) + " |")
        lines.append("")
    lines += [
        "Tests, chosen: (a), (b) permutation within run; (c) sign flip; Holm over the four "
        "schemes (matched curves uncorrected):",
        "",
        "| Curve | (a) mean over 1–10 s vs chance | (b) before onset vs chance | (c) rise vs 0 |",
        "|---|---|---|---|",
    ]
    for curve in CURVES:
        cells = []
        for quantity in FAMILY_TESTS:
            row = by[CHOSEN, curve, quantity]
            holm_p = f", Holm {_p(row['p_holm'])}" if row["p_holm"] != "" else ""
            cells.append(f"p = {_p(row['p'])}{holm_p}")
        lines.append(f"| {curve} | " + " | ".join(cells) + " |")
    shown = (-5.0, -3.0, -1.0, 0.0, 1.0, 3.0, 5.0, 7.0, 10.0)
    for configuration, _, _ in CONFIGURATIONS:
        values = {
            (r["curve"], r["t_seconds"]): r for r in curves if r["configuration"] == configuration
        }
        lines += [
            "",
            f"Balanced accuracy, {configuration}:",
            "",
            "| Curve | " + " | ".join(f"{t:g} s" for t in shown) + " |",
            "|---|" + "---:|" * len(shown),
        ]
        for curve in CURVES:
            cells = [f"{float(values[curve, t]['balanced_accuracy']):.3f}" for t in shown]
            lines.append(f"| {curve} | " + " | ".join(cells) + " |")
    at = (-3.0, 0.0, 3.0, 6.0, 9.0)
    for configuration, _, _ in CONFIGURATIONS:
        values = {
            (r["group"], r["t_seconds"]): r for r in groups if r["configuration"] == configuration
        }
        names = list(dict.fromkeys(r["group"] for r in groups))
        lines += [
            "",
            f"L1 groups, {configuration}: share right (all and matched: balanced accuracy):",
            "",
            "| Group | Trials | " + " | ".join(f"{t:g} s" for t in at) + " |",
            "|---|---:|" + "---:|" * len(at),
        ]
        for name in names:
            trials = max(int(values[name, t]["trials"]) for t in TIMES)
            cells = [f"{float(values[name, t]['right']):.2f}" for t in at]
            lines.append(f"| {name} | {trials} | " + " | ".join(cells) + " |")
    lines += ["", "Onset (L1 matched) and R8:", ""]
    for row in comparisons:
        if row["quantity"] == "onset":
            lines.append(f"- onset, {row['configuration']}: {row['t_seconds']}")
    for curve in ("L1", f"L1 {MATCHED}"):
        row = by[DIFFERENCE, curve, "objective"]
        lines.append(
            f"- {DIFFERENCE}, {curve}: "
            f"{_ci(float(row['value']), float(row['ci_low']), float(row['ci_high']), '+')}, "
            f"p = {_p(row['p'])}"
        )
    lines += [
        "",
        "Smallest detectable accuracy (95th percentile of the permutation null), chosen:",
        "",
        "| Curve | Chance | Mean over 1–10 s | t = 5 s |",
        "|---|---:|---:|---:|",
    ]
    for curve in CURVES:
        of = {r["quantity"]: r for r in nulls if r["curve"] == curve}
        lines.append(
            f"| {curve} | {float(of['objective']['chance']):.3f} | "
            f"{float(of['objective']['null_p95']):.3f} | "
            f"{float(of[f'at_{NULL_AT_SECONDS:g}s']['null_p95']):.3f} |"
        )
    for configuration, _, _ in CONFIGURATIONS:
        lines += ["", f"L3 recall over 1–10 s, {configuration}:", ""]
        for r in recall:
            if r["configuration"] == configuration:
                lines.append(
                    f"- {r['class']} ({r['trials']}): "
                    f"{_ci(float(r['recall']), float(r['ci_low']), float(r['ci_high']))}"
                )
        names = SCHEMES_BY_NAME["L3b"].classes.names
        cells = {
            (r["true"], r["predicted"]): float(r["proportion"])
            for r in confusion
            if r["configuration"] == configuration
        }
        lines += [
            "",
            f"L3b confusion over 1–10 s, rows true, {configuration}:",
            "",
            "| True \\ predicted | " + " | ".join(names) + " |",
            "|---|" + "---:|" * len(names),
        ]
        for true in names:
            lines.append(f"| {true} | " + " | ".join(f"{cells[true, p]:.3f}" for p in names) + " |")
    return "\n".join(lines)


# --- Main -------------------------------------------------------------------------------------


def main(arguments: Sequence[str] | None = None) -> int:
    """Score the schemes leaving one run out under C and D; write and print the record."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", required=True, type=Path)
    options = parser.parse_args(arguments)
    out = options.out
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"{out} isn't empty; a record is never overwritten")
    state = tree_state(REPO_ROOT)  # before the run: what it writes must not count
    found, longest = configurations()
    cache = LateRestCache()
    l1_setup = found[CHOSEN, "L1"].setup
    late_rests = {}
    for run in RUNS:
        prepared = cache.prepared(recording(run), l1_setup)
        late_rests[str(run)] = check_late_rests(prepared)
    print(f"{DATASET.name}: 18 rests and 18 taps in each of runs {RUNS}", flush=True)
    results: dict[tuple[str, str], CurveResult] = {}
    for (configuration, scheme), item in found.items():
        print(f"{configuration} {scheme}: {item.name}", flush=True)
        pooled = score_runs(cache, item, longest)
        tested = configuration == CHOSEN
        results[configuration, scheme] = analyse(scheme, configuration, pooled, tested=tested)
        if scheme in WITH_REST:
            name = f"{scheme} {MATCHED}"
            results[configuration, name] = analyse(
                name, configuration, pooled.matched(), tested=tested
            )
    results = {(c, curve): results[c, curve] for c, _, _ in CONFIGURATIONS for curve in CURVES}
    differences = {
        curve: difference(results[CHOSEN, curve], results[DEFAULT, curve])
        for curve in ("L1", f"L1 {MATCHED}")
    }
    onsets = {c: onset(results[c, f"L1 {MATCHED}"]) for c, _, _ in CONFIGURATIONS}
    comparisons = comparison_rows(results, differences, onsets)
    curves = curve_rows(results)
    groups = group_rows(results)
    nulls = null_rows(results)
    recall = recall_rows(results)
    confusion = confusion_rows(results)
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / TRIALS_FILE, trial_rows(results))
    write_csv(out / CURVES_FILE, curves)
    write_csv(out / GROUPS_FILE, groups)
    write_csv(out / COMPARISONS_FILE, comparisons)
    write_csv(out / RECALL_FILE, recall)
    write_csv(out / CONFUSION_FILE, confusion)
    write_csv(out / NULL_FILE, nulls)
    l1 = results[CHOSEN, "L1"].pooled
    settings = {
        "dataset": DATASET.name,
        "subject": SUBJECT,
        "recordings": [recording(run).name for run in RUNS],
        "split": "leave one run out: each run scored by a model fitted on the other four",
        "rest": f"{STILL} + {LATE_REST}: the last {LATE_REST_SECONDS:g} s of a rest after a still",
        "trials_per_run_before_the_rule": late_rests,
        "configurations": [
            {
                "name": configuration,
                "scheme": scheme,
                "configuration": item.name,
                "values": dict(item.values),
                "estimator": item.factory.__name__,
                "parameters": {k: repr(v) for k, v in item.parameters.items()},
                "classes": item.setup.classes.to_dict(),
                "preset": item.setup.preset.name,
                "baseline_rule": repr(item.setup.baseline_rule),
                "thresholds": repr(item.setup.thresholds),
            }
            for (configuration, scheme), item in found.items()
        ],
        "scoring": "every window (within_trial=False), t = -5 to 10 s, 1 s steps, runs pooled",
        "first_trial_offset_seconds": first_gradable_offset(longest),
        "trials": {
            curve: {
                name: int(count)
                for name, count in zip(
                    results[CHOSEN, curve].pooled.classes.names,
                    np.bincount(
                        results[CHOSEN, curve].pooled.expected,
                        minlength=len(results[CHOSEN, curve].pooled.classes),
                    ),
                    strict=True,
                )
            }
            for curve in CURVES
        },
        "groups": {group: int(sum(g == group for g in l1.groups)) for group in GROUPS},
        "objective_seconds": list(OBJECTIVE_SECONDS),
        "before_onset_seconds": list(BEFORE_SECONDS),
        "peak_seconds": list(PEAK_SECONDS),
        "null_at_seconds": NULL_AT_SECONDS,
        "draws": DRAWS,
        "seed": SEED,
        "commit": state.commit,
        "dirty": state.dirty,
    }
    (out / "settings.json").write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    write_numbers(out / "numbers.tex", out, numbers(comparisons))
    print(report(comparisons, curves, groups, nulls, recall, confusion))
    print(f"Written to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
