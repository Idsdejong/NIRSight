"""The four label schemes on one subject of the own recording, leaving one run out.

    PYTHONUTF8=1 uv run python -m tools.experiments.own_recording_schemes \\
        --subject 01 --prefix pred --out reports/experiments/data/own-recording-predictable
    PYTHONUTF8=1 uv run python -m tools.experiments.own_recording_schemes \\
        --subject 02 --prefix bal --stills N --nested own-balanced \\
        --out reports/experiments/data/own-recording-balanced
    PYTHONUTF8=1 uv run python -m tools.experiments.own_recording_schemes \\
        --subject 03 --prefix fix --fixed-order --runs 1 2 3 4 --nested own-fixed \\
        --out reports/experiments/data/own-recording-fixed-order

The first gives ``reports/experiments/own-recording-predictable.md`` (sub-01, the predictable
order: 9 cued rests per run and no condition twice in a row, so every cued rest follows a tap),
the second ``reports/experiments/own-recording-balanced.md`` (sub-02, the balanced order: a
condition may come twice in a row, so a cued rest can follow a cued rest), with N its cued rests
per run as ``reports/own-recording-protocol-fixed.md`` gives. Both read eps-finger-tapping-2026,
runs 1–5 unless ``--runs`` names others. The third gives
``reports/experiments/own-recording-fixed-order.md`` (sub-03, the open-access dataset's fixed
design: 20 s initial rest, a 10 s rest, then thumb to little three times, each 10 s tap followed
by a 10 s rest, and a 20 s final rest), runs 1–3 unless ``--runs`` names others; ``--stills``
and ``--fixed-order`` exclude each other. Each run is held out once and scored by a model trained
on the other runs, so every trial is tested once; the held-out runs' trials are pooled into one
curve per scheme. ``Design.fixed_order`` is the one switch between the modes.

- **Rest** is the cued rest ``still`` plus the late rest, the last 10 s of each rest after a
  still, added in memory by ``with_late_rests`` (``LateRestCache``), in training and in the
  held-out run alike: 2 × ``--stills`` rests against 18 taps per run (``check_trials``). With
  ``--fixed-order`` it is the 10 s rest (marker 2, ``rest``; classes match marker names, so the
  marker map's role ``ignore`` doesn't keep it out), without late rests: 16 rests against 15 taps
  per run.
- **Schemes**: L1, L2b, L3b and L3 of ``tools/datasets/finger_tapping.py``, their rest class
  accepting the design's rest (``own_scheme``).
- **Configuration** (``configurations``), from RQ4's sweep (``reports/sweep-plan.md``,
  ``tools/experiments/rq4_sweep.py``), its grid built on this dataset's setup with the baseline
  from the markers; every model of that grid weighs the classes the same. With ``--nested UNIT``
  (``own-balanced``, ``own-fixed``: the sweep's unit of this design) each held-out run is scored
  by the configuration the sweep chose for it, nested, in the unit's ``nested-choices.csv`` (pool
  ``overall``), and L1's predictions must equal the unit's ``nested-trials.csv``
  (``check_nested``). Without it every run is scored by the open-access development choice (the
  ``overall`` row of ``open-develop/chosen.csv``), plain leave one run out. L2b, L3b and L3 use
  each run's L1 configuration rebuilt on their classes (``rebuilt``).
- **Training** as the sweep's: on the windows the configuration trains on
  (``windows_to_train_on``), every window of the held-out run predicted at once.
- **Scoring**: every window (``within_trial=False``), t = −5 to 10 s; the sweep's trial rule (a
  trial counts from W_max − ½ s after its run's baseline ends; in the fixed order this leaves
  out each run's first rest).
- **Statistics** over trials: a bootstrap within class for CIs; permutation of the labels within
  each held-out run for the mean over 1–10 s and the level before onset against chance; a
  per-trial sign flip for the rise. Holm over the four schemes.
- **Matched control**: the cued rests after a tap with the taps after a tap, the same previous
  cued trial; late rests and trials after a still are left out. None with ``--fixed-order``:
  every rest follows a tap and every tap a rest.
- **Bad pairs**: each run's pairs flagged bad, under the good-signal subgroup's rule
  (``tools/experiments/subjects.py``).

Writes ``settings.json``, ``trials.csv``, ``curves-schemes.csv``, ``groups.csv`` (not with
``--fixed-order``), ``comparisons.csv``, ``recall-L3.csv``, ``confusion-L3b.csv``, ``null.csv``,
``quality.csv`` and ``numbers.tex`` (through ``paper_numbers``, every name starting with
``--prefix``), and prints the record's tables.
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

from fnirs_analyses.classify.model import NO_CLASS, Classes
from fnirs_analyses.classify.scoring import TrialScores, score_trials
from fnirs_analyses.core.baseline import BaselineMarkers
from fnirs_analyses.core.events import Marker
from fnirs_analyses.session.preparation import PreparedRun
from tools.datasets.finger_tapping import L1, L2B, L3, L3B, LabelScheme
from tools.experiments import rq4_grid
from tools.experiments.batch_scoring import held_out_predictions
from tools.experiments.finger_schemes import confusion_over
from tools.experiments.grid import BASE, MODELS, SPACE, Grid
from tools.experiments.offline_regimes import write_csv
from tools.experiments.paper_numbers import NamedNumber, write_numbers
from tools.experiments.results import tree_state
from tools.experiments.selection import OVERALL
from tools.experiments.signal_cache import SignalCache, prepared_key
from tools.experiments.splits import first_gradable_offset
from tools.experiments.subject_statistics import holm
from tools.experiments.subjects import MAX_BAD_PAIRS, SubjectInclusion, apply_inclusion
from tools.experiments.sweep import Configuration, longest_window_seconds, windows_to_train_on
from tools.experiments.sweep_dataset import pair_count
from tools.training.train_eps_finger_tapping_2026 import (
    LATE_REST,
    LATE_REST_SECONDS,
    REST,
    STILL,
    with_late_rests,
)
from tools.training.training import EstimatorFactory, TrainingSetup, fit

REPO_ROOT = Path(__file__).resolve().parents[2]

# EDIT THESE CONSTANTS
DATASET = REPO_ROOT / "data" / "bids" / "eps-finger-tapping-2026"
DEFAULT_RUNS = (1, 2, 3, 4, 5)  # the runs used unless --runs names others
FIXED_ORDER_RUNS = (1, 2, 3)  # the same with --fixed-order
SEED = 0  # estimators, the bootstrap and the permutations
DRAWS = 10_000  # bootstrap draws and permutations each
CHUNK = 1_000  # draws computed at once
CHOSEN = "chosen"  # the configuration column's value
SWEEP_RECORD = REPO_ROOT / "reports" / "experiments" / "data" / "rq4-sweep"
OPEN_CHOICE = SWEEP_RECORD / "open-develop" / "chosen.csv"  # its overall row, without --nested
NESTED_UNITS = ("own-balanced", "own-fixed")  # the sweep's units with a nested choice
NESTED_CHOICES, NESTED_TRIALS = "nested-choices.csv", "nested-trials.csv"
DEFAULT_STILLS = 9  # cued rests per run unless --stills says otherwise (sub-01's protocol)
TAPS = 18  # taps per run
FIXED_ORDER_RESTS, FIXED_ORDER_TAPS = 16, 15  # per run in the fixed order, before the trial rule
REST_NAME, TAP_NAME = "rest", "tapping"  # L1's class names
FINGERS = ("thumb", "index", "middle", "ring", "little")
TIMES = np.arange(-5.0, 11.0)  # scored and reported
OBJECTIVE_SECONDS = (1.0, 10.0)
BEFORE_SECONDS = (-5.0, -1.0)  # the level before onset
PEAK_SECONDS = (0.0, 10.0)
NULL_AT_SECONDS = 5.0  # the single t of the smallest detectable accuracy
AT = {"at_0s": 0.0, "at_3s": 3.0, "at_6s": 6.0}
QUANTITIES = ("objective", "before_onset", "at_0s", "rise", "at_3s", "at_6s", "peak")
# Groups by the previous cued trial (a tap or a still); a late rest always follows a still.
STILL_AFTER_TAP, STILL_AFTER_STILL = "still after tap", "still after still"
LATE_REST_GROUP = "late rest"
AFTER_TAP, AFTER_STILL = "tap after tap", "tap after still"
GROUPS = (STILL_AFTER_TAP, STILL_AFTER_STILL, LATE_REST_GROUP, AFTER_TAP, AFTER_STILL)
MATCHED_GROUPS = (STILL_AFTER_TAP, AFTER_TAP)  # the same previous cued trial: a tap
MATCHED = "matched"
TRIALS_FILE = "trials.csv"
CURVES_FILE = "curves-schemes.csv"
GROUPS_FILE = "groups.csv"
COMPARISONS_FILE = "comparisons.csv"
RECALL_FILE = "recall-L3.csv"
CONFUSION_FILE = "confusion-L3b.csv"
NULL_FILE = "null.csv"
QUALITY_FILE = "quality.csv"


@dataclass(frozen=True, slots=True)
class Design:
    """The recording analysed: the subject's label, the prefix of its macro names (letters only),
    the runs, each held out once, and the cued rests (``still``) per run.

    ``fixed_order`` is the one switch between the two kinds of recording. Off (sub-01, sub-02):
    rest is the cued rest plus the late rest, and the matched control is scored. On (sub-03,
    the open-access dataset's fixed design): rest is the 10 s rest (marker 2) between taps,
    ``stills`` isn't read, and there is no matched control, since every rest follows a tap and
    every tap a rest.
    """

    subject: str
    prefix: str
    runs: tuple[int, ...]
    stills: int = DEFAULT_STILLS
    fixed_order: bool = False

    def __post_init__(self) -> None:
        if not self.prefix.isascii() or not self.prefix.isalpha():
            raise ValueError(
                f"The prefix names LaTeX commands, so letters only; got {self.prefix!r}"
            )
        if len(set(self.runs)) != len(self.runs) or len(self.runs) < 2:
            raise ValueError(
                f"Leaving one run out needs two or more distinct runs; got {self.runs}"
            )
        if self.stills < 1:
            raise ValueError(f"A run needs one or more cued rests; got {self.stills}")

    def recordings(self) -> tuple[Path, ...]:
        return tuple(recording(run, subject=self.subject) for run in self.runs)

    @property
    def matched(self) -> bool:
        """Whether the design has a matched control (and trial groups): not in the fixed order."""
        return not self.fixed_order

    @property
    def rest_labels(self) -> tuple[str, ...]:
        """The marker names of the rest class."""
        return (REST,) if self.fixed_order else (STILL, LATE_REST)

    @property
    def schemes(self) -> tuple[LabelScheme, ...]:
        """L1, L2b, L3b and L3, their rest class accepting ``rest_labels``."""
        return tuple(own_scheme(scheme, self.rest_labels) for scheme in (L1, L2B, L3B, L3))

    @property
    def curves(self) -> tuple[str, ...]:
        """The curves reported: each scheme, with the matched control where there is one."""
        return CURVES if self.matched else tuple(scheme.name for scheme in self.schemes)

    @property
    def expected_trials(self) -> dict[str, int]:
        """A run's L1 trials by class before the trial rule, as the protocol gives."""
        if self.fixed_order:
            return {REST_NAME: FIXED_ORDER_RESTS, TAP_NAME: FIXED_ORDER_TAPS}
        return {REST_NAME: 2 * self.stills, TAP_NAME: TAPS}

    @property
    def late_rests(self) -> int:
        """A run's late rests: one per still, none in the fixed order."""
        return 0 if self.fixed_order else self.stills

    def cache(self) -> SignalCache:
        """Return the cache the runs are read through: with the late rests unless fixed order."""
        return SignalCache() if self.fixed_order else LateRestCache()

    def rest_settings(self) -> dict[str, object]:
        """Return the design's entries of ``settings.json``: what the rest class is."""
        if self.fixed_order:
            return {
                "design": "fixed order",
                "rest": f"{REST} (marker 2): the 10 s rest before each tap and after the last, "
                "uncued; no late rests, no stills",
            }
        return {
            "stills_per_run": self.stills,
            "rest": f"{STILL} + {LATE_REST}: the last {LATE_REST_SECONDS:g} s of each rest after "
            f"a {STILL}",
        }

    def describe_trials(self) -> str:
        """Return a run's trials before the trial rule, in words."""
        if self.fixed_order:
            return f"{FIXED_ORDER_RESTS} rests and {FIXED_ORDER_TAPS} taps (fixed order)"
        return f"{self.stills} stills, {self.stills} late rests and {TAPS} taps"


# --- Schemes and the configuration ------------------------------------------------------------


def own_scheme(scheme: LabelScheme, rest: tuple[str, ...] = (STILL, LATE_REST)) -> LabelScheme:
    """Return ``scheme`` with its rest class accepting the marker names ``rest``: by default the
    cued rest and the late rest."""
    classes = tuple(
        (name, rest if name == REST_NAME else labels) for name, labels in scheme.classes.classes
    )
    return LabelScheme(scheme.name, Classes(classes))


# The schemes with the cued and the late rest; scheme and class names are the same in each design.
SCHEMES = Design("01", "own", DEFAULT_RUNS).schemes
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


def read_rows(path: Path) -> list[dict[str, str]]:
    """Return a CSV's rows as text by column."""
    with open(path, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def find(every: Sequence[Configuration], model: str, point: str) -> Configuration:
    """Return the one configuration of ``every`` with ``model`` and id ``point``; raise
    ``ValueError`` unless there is exactly one."""
    matches = [item for item in every if item.model == model and item.id == point]
    if len(matches) != 1:
        raise ValueError(f"The grid has {len(matches)} {model} points {point}; expected 1")
    return matches[0]


def check_nested_unit(design: Design, nested: str) -> None:
    """Raise ``ValueError`` unless ``nested`` is a sweep unit with a nested choice whose recording
    is ``design``'s: the same subject, runs, cued rests and order."""
    from tools.experiments.rq4_sweep import UNITS  # rq4_sweep imports this module

    if nested not in NESTED_UNITS:
        raise ValueError(f"{nested!r} has no nested choice; use one of {', '.join(NESTED_UNITS)}")
    unit = UNITS[nested].design
    assert unit is not None
    fields = ("subject", "runs", "stills", "fixed_order")
    if any(getattr(design, name) != getattr(unit, name) for name in fields):
        raise ValueError(f"{nested} is sub-{unit.subject} runs {unit.runs}, not this design")


def l1_choices(design: Design, nested: str | None) -> tuple[dict[int, Configuration], float]:
    """Return L1's configuration for each held-out run, and W_max of the grid it comes from.

    With ``nested`` (a sweep unit), each run's nested choice: the ``overall`` row of the unit's
    ``nested-choices.csv`` for that graded run, found by model and id in the unit's grid. Without
    it, the open-access development choice (the ``overall`` row of ``OPEN_CHOICE``) on this
    design's own grid, for every run. Raise ``ValueError`` when a run has no choice or a choice
    isn't in the grid.
    """
    if nested is not None:
        from tools.experiments.rq4_sweep import unit_configurations

        check_nested_unit(design, nested)
        every = unit_configurations(nested)
        rows = [
            r for r in read_rows(SWEEP_RECORD / nested / NESTED_CHOICES) if r["pool"] == OVERALL
        ]
        by_run = {int(r["graded_run"]): (r["model"], r["configuration"]) for r in rows}
        if len(rows) != len(by_run) or set(by_run) != set(design.runs):
            raise ValueError(f"{nested}: choices for runs {sorted(by_run)}, not {design.runs}")
        found = {run: find(every, *by_run[run]) for run in design.runs}
        return found, longest_window_seconds(every)
    (row,) = [r for r in read_rows(OPEN_CHOICE) if r["scheme"] == L1.name and r["pool"] == OVERALL]
    l1 = design.schemes[0]
    n_pairs = pair_count(recording(design.runs[0], subject=design.subject))
    every = rq4_grid.configurations(
        rq4_grid.grid(l1.name, setup_for(l1.classes), n_pairs, REST_NAME)
    )
    choice = find(every, row["model"], row["configuration"])
    return dict.fromkeys(design.runs, choice), longest_window_seconds(every)


def rebuilt(reference: Configuration, scheme: LabelScheme, n_pairs: int) -> Configuration:
    """Return L1's ``reference`` rebuilt on ``scheme``'s classes in RQ4's grid. Raise
    ``ValueError`` when it differs from ``reference`` in anything but its classes: the id, the
    parameters, the training windows or the setup."""
    rest = REST_NAME if REST_NAME in scheme.classes.names else None
    found = rq4_grid.grid(scheme.name, setup_for(scheme.classes), n_pairs, rest)
    (spec,) = [item for item in found.models if item.name == reference.model]
    built = found.configuration(spec, reference.values)
    if (
        built.id != reference.id
        or built.parameters != reference.parameters
        or built.training_windows != reference.training_windows
    ):
        raise ValueError(f"{scheme.name}: the point gives {built.name}, not {reference.id}")
    if replace(built.setup, classes=reference.setup.classes) != reference.setup:
        raise ValueError(f"{scheme.name}: {built.name}'s setup differs beyond classes")
    return built


def configurations(
    design: Design, nested: str | None = None
) -> tuple[dict[str, dict[int, Configuration]], float]:
    """Return each scheme's configuration per held-out run, by scheme name, and W_max: L1's
    choices (``l1_choices``), each rebuilt on the other schemes' classes."""
    choices, longest = l1_choices(design, nested)
    n_pairs = pair_count(recording(design.runs[0], subject=design.subject))
    found = {}
    for scheme in design.schemes:
        found[scheme.name] = {
            run: item if scheme.name == L1.name else rebuilt(item, scheme, n_pairs)
            for run, item in choices.items()
        }
    return found, longest


def check_nested(pooled: Pooled, by_run: Mapping[int, Configuration], nested: str) -> None:
    """Raise ``RuntimeError`` unless L1's trials, ``pooled``, are the sweep's nested result of
    ``nested``: its ``nested-trials.csv``, row for row (run, configuration, model, onset, class and
    the class predicted at every t)."""
    rows = read_rows(SWEEP_RECORD / nested / NESTED_TRIALS)
    columns = [f"t{t:+g}" for t in TIMES]
    runs = np.array([int(r["graded_run"]) for r in rows])
    named = {(int(r["graded_run"]), r["model"], r["configuration"]) for r in rows}
    expected_names = {(run, item.model, item.id) for run, item in by_run.items()}
    same = (
        named == expected_names
        and np.array_equal(runs, pooled.runs)
        and np.array_equal(np.array([float(r["onset"]) for r in rows]), pooled.onsets)
        and np.array_equal(np.array([int(r["expected"]) for r in rows]), pooled.expected)
        and np.array_equal(
            np.array([[int(r[c]) for c in columns] for r in rows]).reshape(pooled.predicted.shape),
            pooled.predicted,
        )
    )
    if not same:
        raise RuntimeError(f"L1's trials differ from {nested}'s {NESTED_TRIALS}")


def estimator(configuration: Configuration) -> EstimatorFactory:
    """Return the factory ``fit`` calls: the configuration's estimator with its parameters."""

    def build(seed: int) -> object:
        made = configuration.factory(seed)
        if configuration.parameters:
            made.set_params(**configuration.parameters)
        return made

    return build


# --- Runs and trials --------------------------------------------------------------------------


def recording(run: int, *, subject: str) -> Path:
    """Return the file of ``subject``'s run ``run``."""
    name = f"sub-{subject}_task-motor_run-{run:02d}_nirs.snirf"
    return DATASET / f"sub-{subject}" / "nirs" / name


class LateRestCache(SignalCache):
    """A ``SignalCache`` whose prepared runs hold a ``late rest`` marker for each rest after a
    still (``with_late_rests``), so every window is labelled with the rest class. The signal
    doesn't depend on the markers, only the labels do."""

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


def check_trials(prepared: PreparedRun, design: Design) -> dict[str, int]:
    """Return a prepared run's L1 trials by class, before the trial rule; raise ``ValueError``
    unless they are the design's ``expected_trials`` with its ``late_rests``, as the protocol
    gives: rest (still + late rest) 2 × the stills, of which one late rest per still, and tap
    18; or in the fixed order, rest (marker 2) 16 and tap 15, no late rests."""
    l1 = design.schemes[0]
    counts = class_trials(prepared.translated_markers, l1.classes)
    late = sum(marker.value == LATE_REST for marker in prepared.translated_markers)
    expected = design.expected_trials
    if counts != expected or late != design.late_rests:
        raise ValueError(
            f"{prepared.ref.describe()}: {counts} with {late} late rests; expected {expected} "
            f"with {design.late_rests} late rests"
        )
    return counts


def bad_pairs(design: Design) -> SubjectInclusion:
    """Return each run's pairs flagged bad under the good-signal subgroup's rule, with the
    baseline from the markers as in training."""
    (found,) = apply_inclusion(
        {design.subject: design.recordings()}, baseline_rule=BaselineMarkers()
    )
    return found


def quality_rows(design: Design, inclusion: SubjectInclusion) -> list[dict[str, object]]:
    """Return a row per run: its pairs flagged bad."""
    return [
        {"run": run, "bad_pairs": count}
        for run, count in zip(design.runs, inclusion.bad_pairs, strict=True)
    ]


def quality_settings(design: Design, inclusion: SubjectInclusion) -> dict[str, object]:
    """Return the bad pairs for ``settings.json``: per run, the rule's maximum and whether every
    run is within it."""
    return {
        "per_run": {
            str(run): count for run, count in zip(design.runs, inclusion.bad_pairs, strict=True)
        },
        "max_bad_pairs": MAX_BAD_PAIRS,
        "included": all(count <= MAX_BAD_PAIRS for count in inclusion.bad_pairs),
    }


def gradable(prepared: PreparedRun, longest: float) -> tuple[Marker, ...]:
    """Return the run's translated markers from the sweep's first gradable time on: W_max − ½ s
    after its baseline ends."""
    start = prepared.baseline.end + first_gradable_offset(longest)
    return tuple(marker for marker in prepared.translated_markers if marker.time >= start)


def trial_groups(markers: Sequence[Marker]) -> dict[float, str]:
    """Return each trial's group by its onset, from the translated ``markers``: a late rest, or a
    still or tap by its previous cued trial (a tap or a still). The first cued trial has none
    ("")."""
    found: dict[float, str] = {}
    previous: str | None = None
    for marker in markers:
        name = marker.value
        if name == LATE_REST:
            found[marker.time] = LATE_REST_GROUP
            continue
        if name != STILL and name not in FINGERS:
            continue
        if previous is None:
            found[marker.time] = ""
        elif name == STILL:
            found[marker.time] = STILL_AFTER_STILL if previous == STILL else STILL_AFTER_TAP
        else:
            found[marker.time] = AFTER_STILL if previous == STILL else AFTER_TAP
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
        """Return the matched control: the stills and the taps after a tap."""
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
    cache: SignalCache, by_run: Mapping[int, Configuration], longest: float, design: Design
) -> Pooled:
    """Return a scheme's trials over the design's held-out runs: each run scored by a model of
    its configuration in ``by_run``, fitted, as the sweep fits, on the windows with a class that
    the configuration trains on (``windows_to_train_on``) of the design's other runs; every
    window predicted. Without a matched control every trial's group is ""."""
    (classes,) = {item.setup.classes for item in by_run.values()}
    parts = []
    for held_out in design.runs:
        configuration = by_run[held_out]
        setup = configuration.setup
        train = []
        for run in design.runs:
            if run != held_out:
                path = recording(run, subject=design.subject)
                train.append(
                    windows_to_train_on(
                        configuration,
                        cache.windows(path, setup).used(),
                        cache.prepared(path, setup).translated_markers,
                    )
                )
        model = fit(
            train,
            setup,
            f"sub-{design.subject}-run-{held_out}-held-out-{configuration.name}",
            configuration.model,
            estimator(configuration),
            SEED,
        )
        path = recording(held_out, subject=design.subject)
        test = cache.windows(path, setup)
        prepared = cache.prepared(path, setup)
        scores = score_trials(
            held_out_predictions(model, test, every_window=True, batched=True),
            classes,
            gradable(prepared, longest),
            TIMES,
            within_trial=False,
        )
        names = {m.time: m.value for m in prepared.translated_markers}
        groups = (
            trial_groups(prepared.translated_markers)
            if design.matched
            else dict.fromkeys(names, "")
        )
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


# --- Rows -------------------------------------------------------------------------------------


def _class_name(classes: Classes, index: int) -> str:
    return "" if index == NO_CLASS else classes.names[index]


def trial_rows(results: Mapping[str, CurveResult], design: Design) -> list[dict[str, object]]:
    """Return a row per scheme, trial and t: its class, group, whether it is in the matched
    control (both only where the design has one), the prediction and whether it is right."""
    rows = []
    for curve, result in results.items():
        if curve not in SCHEMES_BY_NAME:
            continue
        pooled = result.pooled
        for i in range(len(pooled.expected)):
            for j, t in enumerate(TIMES):
                predicted = int(pooled.predicted[i, j])
                row: dict[str, object] = {
                    "configuration": result.configuration,
                    "scheme": curve,
                    "run": int(pooled.runs[i]),
                    "onset_seconds": round(float(pooled.onsets[i]), 6),
                    "marker": pooled.names[i],
                    "class": _class_name(pooled.classes, int(pooled.expected[i])),
                }
                if design.matched:
                    row["group"] = pooled.groups[i]
                    row["matched"] = "yes" if pooled.groups[i] in MATCHED_GROUPS else "no"
                row.update(
                    t_seconds=float(t),
                    predicted=_class_name(pooled.classes, predicted),
                    right="" if predicted == NO_CLASS else int(predicted == pooled.expected[i]),
                )
                rows.append(row)
    return rows


def curve_rows(results: Mapping[str, CurveResult]) -> list[dict[str, object]]:
    """Return a row per curve and t: balanced accuracy, bootstrap CI, trials."""
    rows = []
    for curve, result in results.items():
        low, high = np.nanpercentile(result.draws, [2.5, 97.5], axis=0)
        counted = result.pooled.scored.sum(axis=0)
        for j, t in enumerate(TIMES):
            rows.append(
                {
                    "configuration": result.configuration,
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


def group_rows(results: Mapping[str, CurveResult]) -> list[dict[str, object]]:
    """Return L1's share right per group and t, with the trials counted; and the balanced accuracy
    of all trials and of the matched ones."""
    rows = []
    pooled = results["L1"].pooled
    for group in (*GROUPS, "all", MATCHED):
        if group == "all":
            share, n = results["L1"].curve, pooled.scored.sum(axis=0)
        elif group == MATCHED:
            share, n = results[f"L1 {MATCHED}"].curve, pooled.matched().scored.sum(axis=0)
        else:
            members = pooled.subset(np.array([g == group for g in pooled.groups]))
            share = _recall(members.right, members.scored)
            n = members.scored.sum(axis=0)
        for j, t in enumerate(TIMES):
            rows.append(
                {
                    "configuration": results["L1"].configuration,
                    "group": group,
                    "t_seconds": float(t),
                    "right": float(share[j]),
                    "trials": int(n[j]),
                }
            )
    return rows


FAMILY_TESTS = {"objective": "a", "before_onset": "b", "rise": "c"}


def comparison_rows(results: Mapping[str, CurveResult]) -> list[dict[str, object]]:
    """Return per curve and quantity its value and bootstrap CI, with (a)–(c) where tested,
    Holm-corrected over the four schemes."""
    rows: list[dict[str, object]] = []
    family: dict[str, dict[str, float]] = {}
    for curve, result in results.items():
        observed, intervals, p_values = result.observed(), result.intervals(), result.p_values()
        n = np.bincount(result.pooled.expected, minlength=len(result.pooled.classes))
        for quantity in QUANTITIES:
            row: dict[str, object] = {
                "configuration": result.configuration,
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
    return rows


def null_rows(results: Mapping[str, CurveResult]) -> list[dict[str, object]]:
    """Return per tested curve the 95th percentile of the permutation null for the mean over
    1–10 s and for t = ``NULL_AT_SECONDS``: the smallest accuracy that differs from chance."""
    rows = []
    for curve, result in results.items():
        if result.null is None:
            continue
        for quantity, values in (
            ("objective", result.null[:, within(OBJECTIVE_SECONDS)].mean(axis=1)),
            (f"at_{NULL_AT_SECONDS:g}s", result.null[:, index_of(NULL_AT_SECONDS)]),
        ):
            rows.append(
                {
                    "configuration": result.configuration,
                    "curve": curve,
                    "quantity": quantity,
                    "chance": result.chance,
                    "null_mean": float(np.nanmean(values)),
                    "null_p95": float(np.nanpercentile(values, 95)),
                }
            )
    return rows


def recall_rows(results: Mapping[str, CurveResult]) -> list[dict[str, object]]:
    """Return L3's recall per class, averaged over 1–10 s, with its CI."""
    rows = []
    result = results["L3"]
    columns = within(OBJECTIVE_SECONDS)
    observed = result.recall[columns].mean(axis=0)
    draws = result.recall_draws[:, columns].mean(axis=1)
    n = np.bincount(result.pooled.expected, minlength=len(result.pooled.classes))
    for k, name in enumerate(result.pooled.classes.names):
        low, high = _interval(draws[:, k])
        rows.append(
            {
                "configuration": result.configuration,
                "class": name,
                "recall": float(observed[k]),
                "ci_low": low,
                "ci_high": high,
                "trials": int(n[k]),
            }
        )
    return rows


def confusion_rows(results: Mapping[str, CurveResult]) -> list[dict[str, object]]:
    """Return L3b's confusion over 1–10 s, rows true (each sums to 1)."""
    rows = []
    result = results["L3b"]
    matrix = confusion_over(result.pooled.scores(), OBJECTIVE_SECONDS)
    names = result.pooled.classes.names
    for i, true in enumerate(names):
        for j, predicted in enumerate(names):
            rows.append(
                {
                    "configuration": result.configuration,
                    "true": true,
                    "predicted": predicted,
                    "proportion": float(matrix[i, j]),
                }
            )
    return rows


# --- Numbers ----------------------------------------------------------------------------------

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
INTERVAL_WORDS = (("ci_low", "CiLow"), ("ci_high", "CiHigh"))


def numbers(design: Design) -> list[NamedNumber]:
    """Return the record's numbers for the paper, every name starting with the design's
    prefix: each curve's quantities with CIs and p values, the smallest detectable accuracies,
    L3's recall, L3b's confusion and the bad pairs."""
    p = design.prefix
    found = []
    for curve in design.curves:
        for quantity in QUANTITIES:
            stem = f"{p}{CURVE_WORDS[curve]}{QUANTITY_WORDS[quantity]}"
            where = {"configuration": CHOSEN, "curve": curve, "quantity": quantity}
            for column, word in (("value", "Mean"), *INTERVAL_WORDS):
                found.append(NamedNumber(f"{stem}{word}", COMPARISONS_FILE, where, column))
            if quantity == "peak":
                found.append(
                    NamedNumber(
                        f"{stem}Time", COMPARISONS_FILE, where, "t_seconds", number_format=".0f"
                    )
                )
            if quantity in FAMILY_TESTS:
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
    for curve in design.curves:
        for quantity, word in (("objective", "Objective"), (f"at_{NULL_AT_SECONDS:g}s", "AtFive")):
            where = {"configuration": CHOSEN, "curve": curve, "quantity": quantity}
            found.append(
                NamedNumber(
                    f"{p}{CURVE_WORDS[curve]}Detectable{word}", NULL_FILE, where, "null_p95"
                )
            )
    for name in SCHEMES_BY_NAME["L3"].classes.names:
        where = {"configuration": CHOSEN, "class": name}
        for column, word in (("recall", "Mean"), *INTERVAL_WORDS):
            found.append(
                NamedNumber(f"{p}LThreeRecall{CLASS_WORDS[name]}{word}", RECALL_FILE, where, column)
            )
    names = SCHEMES_BY_NAME["L3b"].classes.names
    for true in names:
        for predicted in names:
            found.append(
                NamedNumber(
                    f"{p}LThreeBConfusion{CLASS_WORDS[true]}As{CLASS_WORDS[predicted]}",
                    CONFUSION_FILE,
                    {"configuration": CHOSEN, "true": true, "predicted": predicted},
                    "proportion",
                )
            )
    for statistic, word in (("min", "Min"), ("max", "Max")):
        found.append(
            NamedNumber(
                f"{p}BadPairs{word}",
                QUALITY_FILE,
                {},
                "bad_pairs",
                statistic,
                number_format=".0f",
            )
        )
    return found


# --- The record's tables ----------------------------------------------------------------------


def _ci(value: float, low: float, high: float, sign: str = "") -> str:
    return f"{value:{sign}.3f} ({low:{sign}.3f} to {high:{sign}.3f})"


def _p(value: object) -> str:
    return "" if value == "" else f"{float(value):.2g}"


def report(
    curve_names: Sequence[str],
    comparisons: Sequence[Mapping[str, object]],
    curves: Sequence[Mapping[str, object]],
    groups: Sequence[Mapping[str, object]],
    nulls: Sequence[Mapping[str, object]],
    recall: Sequence[Mapping[str, object]],
    confusion: Sequence[Mapping[str, object]],
    quality: Sequence[Mapping[str, object]],
) -> str:
    """Return the record's tables as Markdown for ``curve_names``; the groups' table only when
    there are ``groups``."""
    by = {(r["curve"], r["quantity"]): r for r in comparisons}
    columns = ("before_onset", "at_0s", "objective", "rise", "at_3s", "at_6s")
    lines = [
        "Value (bootstrap 95 % CI):",
        "",
        "| Curve | Chance | Before onset (−5 to −1 s) | t = 0 s | Mean over 1–10 s | Rise | "
        "t = 3 s | t = 6 s | Peak (time) |",
        "|---|---:|---|---|---|---|---|---|---|",
    ]
    matched = bool(groups)  # groups exist only with a matched control
    for curve in curve_names:
        cells = []
        for quantity in columns:
            row = by[curve, quantity]
            sign = "+" if quantity == "rise" else ""
            cells.append(
                _ci(float(row["value"]), float(row["ci_low"]), float(row["ci_high"]), sign)
            )
        top = by[curve, "peak"]
        cells.append(
            f"{_ci(float(top['value']), float(top['ci_low']), float(top['ci_high']))} "
            f"({float(top['t_seconds']):g} s)"
        )
        chance = float(by[curve, "objective"]["chance"])
        lines.append(f"| {curve} | {chance:.3f} | " + " | ".join(cells) + " |")
    lines += [
        "",
        "Tests: (a), (b) permutation within run; (c) sign flip; Holm over the four schemes"
        + (" (matched curves uncorrected):" if matched else ":"),
        "",
        "| Curve | (a) mean over 1–10 s vs chance | (b) before onset vs chance | (c) rise vs 0 |",
        "|---|---|---|---|",
    ]
    for curve in curve_names:
        cells = []
        for quantity in FAMILY_TESTS:
            row = by[curve, quantity]
            holm_p = f", Holm {_p(row['p_holm'])}" if row["p_holm"] != "" else ""
            cells.append(f"p = {_p(row['p'])}{holm_p}")
        lines.append(f"| {curve} | " + " | ".join(cells) + " |")
    shown = (-5.0, -3.0, -1.0, 0.0, 1.0, 3.0, 5.0, 7.0, 10.0)
    values = {(r["curve"], r["t_seconds"]): r for r in curves}
    lines += [
        "",
        "Balanced accuracy:",
        "",
        "| Curve | " + " | ".join(f"{t:g} s" for t in shown) + " |",
        "|---|" + "---:|" * len(shown),
    ]
    for curve in curve_names:
        cells = [f"{float(values[curve, t]['balanced_accuracy']):.3f}" for t in shown]
        lines.append(f"| {curve} | " + " | ".join(cells) + " |")
    if groups:
        lines += group_table(groups)
    lines += [
        "",
        "Smallest detectable accuracy (95th percentile of the permutation null):",
        "",
        "| Curve | Chance | Mean over 1–10 s | t = 5 s |",
        "|---|---:|---:|---:|",
    ]
    for curve in curve_names:
        of = {r["quantity"]: r for r in nulls if r["curve"] == curve}
        lines.append(
            f"| {curve} | {float(of['objective']['chance']):.3f} | "
            f"{float(of['objective']['null_p95']):.3f} | "
            f"{float(of[f'at_{NULL_AT_SECONDS:g}s']['null_p95']):.3f} |"
        )
    lines += ["", "L3 recall over 1–10 s:", ""]
    for r in recall:
        lines.append(
            f"- {r['class']} ({r['trials']}): "
            f"{_ci(float(r['recall']), float(r['ci_low']), float(r['ci_high']))}"
        )
    names = SCHEMES_BY_NAME["L3b"].classes.names
    cells = {(r["true"], r["predicted"]): float(r["proportion"]) for r in confusion}
    lines += [
        "",
        "L3b confusion over 1–10 s, rows true:",
        "",
        "| True \\ predicted | " + " | ".join(names) + " |",
        "|---|" + "---:|" * len(names),
    ]
    for true in names:
        lines.append(f"| {true} | " + " | ".join(f"{cells[true, p]:.3f}" for p in names) + " |")
    lines += [
        "",
        f"Bad pairs per run (the rule's maximum: {MAX_BAD_PAIRS}): "
        + ", ".join(f"run {r['run']}: {r['bad_pairs']}" for r in quality),
    ]
    return "\n".join(lines)


def group_table(groups: Sequence[Mapping[str, object]]) -> list[str]:
    """Return the lines of L1's groups' table."""
    at = (-3.0, 0.0, 3.0, 6.0, 9.0)
    shares = {(r["group"], r["t_seconds"]): r for r in groups}
    lines = [
        "",
        "L1 groups: share right (all and matched: balanced accuracy):",
        "",
        "| Group | Trials | " + " | ".join(f"{t:g} s" for t in at) + " |",
        "|---|---:|" + "---:|" * len(at),
    ]
    for name in dict.fromkeys(r["group"] for r in groups):
        trials = max(int(shares[name, t]["trials"]) for t in TIMES)
        cells = [f"{float(shares[name, t]['right']):.2f}" for t in at]
        lines.append(f"| {name} | {trials} | " + " | ".join(cells) + " |")
    return lines


# --- Main -------------------------------------------------------------------------------------


def parse_arguments(arguments: Sequence[str] | None = None) -> tuple[Design, Path, str | None]:
    """Return the design, the output folder and the sweep unit whose nested choice scores it
    (None: the open-access choice) the command line names. ``--stills`` and ``--fixed-order``
    exclude each other; the runs default to 1–5, or 1–3 in the fixed order."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--subject", required=True, help="the subject's label, as 01")
    parser.add_argument("--prefix", required=True, help="the macro names' prefix: pred, bal or fix")
    parser.add_argument(
        "--runs", type=int, nargs="+", help="default: 1 2 3 4 5, or 1 2 3 with --fixed-order"
    )
    design = parser.add_mutually_exclusive_group()
    design.add_argument("--stills", type=int, default=DEFAULT_STILLS, help="the cued rests per run")
    design.add_argument(
        "--fixed-order",
        action="store_true",
        help="the open-access dataset's fixed design: rest is marker 2, no matched control",
    )
    parser.add_argument(
        "--nested",
        choices=NESTED_UNITS,
        help="score each held-out run by the sweep unit's nested choice for it; default: the "
        "open-access development choice for every run",
    )
    parser.add_argument("--out", required=True, type=Path)
    options = parser.parse_args(arguments)
    runs = options.runs or (FIXED_ORDER_RUNS if options.fixed_order else DEFAULT_RUNS)
    found = Design(
        options.subject, options.prefix, tuple(runs), options.stills, options.fixed_order
    )
    return found, options.out, options.nested


def describe_choice(nested: str | None) -> str:
    """Return where the configurations come from, in words, for ``settings.json``."""
    if nested is None:
        return (
            f"the open-access development choice (the {OVERALL} row of "
            f"{OPEN_CHOICE.relative_to(REPO_ROOT).as_posix()}) on this dataset's grid, every run"
        )
    path = (SWEEP_RECORD / nested / NESTED_CHOICES).relative_to(REPO_ROOT).as_posix()
    return (
        f"nested: each held-out run by the configuration chosen for it in {path} "
        f"(pool {OVERALL}); L1 equals {NESTED_TRIALS}"
    )


def main(arguments: Sequence[str] | None = None) -> int:
    """Score the schemes leaving one run out under the sweep's choices; write and print the
    record."""
    design, out, nested = parse_arguments(arguments)
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"{out} isn't empty; a record is never overwritten")
    state = tree_state(REPO_ROOT)  # before the run: what it writes must not count
    found, longest = configurations(design, nested)
    cache = design.cache()
    l1_setup = found["L1"][design.runs[0]].setup
    trials_per_run = {
        str(run): check_trials(cache.prepared(path, l1_setup), design)
        for run, path in zip(design.runs, design.recordings(), strict=True)
    }
    print(
        f"{DATASET.name} sub-{design.subject}: {design.describe_trials()} in each of runs "
        f"{design.runs}"
    )
    inclusion = bad_pairs(design)
    quality = quality_rows(design, inclusion)
    print(f"Bad pairs per run: {dict(zip(design.runs, inclusion.bad_pairs, strict=True))}")
    print("Configuration per held-out run: " + describe_choice(nested))
    for run, item in found["L1"].items():
        print(f"  run {run}: {item.model} {item.id}")
    results: dict[str, CurveResult] = {}
    for scheme, by_run in found.items():
        print(f"{scheme} ...", flush=True)
        pooled = score_runs(cache, by_run, longest, design)
        if nested is not None and scheme == L1.name:
            check_nested(pooled, by_run, nested)
            print(f"L1 equals {nested}'s {NESTED_TRIALS}", flush=True)
        results[scheme] = analyse(scheme, CHOSEN, pooled, tested=True)
        if design.matched and scheme in WITH_REST:
            name = f"{scheme} {MATCHED}"
            results[name] = analyse(name, CHOSEN, pooled.matched(), tested=True)
    results = {curve: results[curve] for curve in design.curves}
    comparisons = comparison_rows(results)
    curves = curve_rows(results)
    groups = group_rows(results) if design.matched else []
    nulls = null_rows(results)
    recall = recall_rows(results)
    confusion = confusion_rows(results)
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / TRIALS_FILE, trial_rows(results, design))
    write_csv(out / CURVES_FILE, curves)
    if groups:
        write_csv(out / GROUPS_FILE, groups)
    write_csv(out / COMPARISONS_FILE, comparisons)
    write_csv(out / RECALL_FILE, recall)
    write_csv(out / CONFUSION_FILE, confusion)
    write_csv(out / NULL_FILE, nulls)
    write_csv(out / QUALITY_FILE, quality)
    l1 = results["L1"].pooled
    settings = {
        "dataset": DATASET.name,
        "subject": design.subject,
        "prefix": design.prefix,
        "runs": list(design.runs),
        "recordings": [path.name for path in design.recordings()],
        "split": "leave one run out: each run scored by a model fitted on the other runs",
        **design.rest_settings(),
        "trials_per_run_before_the_rule": trials_per_run,
        "bad_pairs": quality_settings(design, inclusion),
        "choice": describe_choice(nested),
        "nested_unit": nested,
        "configurations": [
            {
                "name": CHOSEN,
                "scheme": scheme,
                "held_out_run": run,
                "configuration": item.name,
                "model": item.model,
                "id": item.id,
                "values": dict(item.values),
                "training_windows": item.training_windows,
                "estimator": getattr(item.factory, "__name__", repr(item.factory)),
                "parameters": {k: repr(v) for k, v in item.parameters.items()},
                "classes": item.setup.classes.to_dict(),
                "preset": item.setup.preset.name,
                "baseline_rule": repr(item.setup.baseline_rule),
                "thresholds": repr(item.setup.thresholds),
            }
            for scheme, by_run in found.items()
            for run, item in by_run.items()
        ],
        "scoring": "every window (within_trial=False), t = -5 to 10 s, 1 s steps, runs pooled",
        "first_trial_offset_seconds": first_gradable_offset(longest),
        "trials": {
            curve: {
                name: int(count)
                for name, count in zip(
                    results[curve].pooled.classes.names,
                    np.bincount(
                        results[curve].pooled.expected,
                        minlength=len(results[curve].pooled.classes),
                    ),
                    strict=True,
                )
            }
            for curve in design.curves
        },
    }
    if design.matched:
        settings["groups"] = {group: int(sum(g == group for g in l1.groups)) for group in GROUPS}
    settings |= {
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
    write_numbers(out / "numbers.tex", out, numbers(design))
    print(report(design.curves, comparisons, curves, groups, nulls, recall, confusion, quality))
    print(f"Written to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
