"""Sanity run before the sweep: shrinkage LDA on the default input, every label scheme a dataset
can test. Not reported.

It checks the harness on real data before a sweep multiplies any bug:

- **The harness:** a one-configuration sweep runs end to end on each dataset's included subjects,
  and a seeded sample of subjects is replayed in a session, which must give exactly the same
  predictions and curves, or the run fails.
- **Onset alignment:** the trial-averaged HbO of the tapping trials, over the pairs the run doesn't
  flag bad, should peak about 5–7 s after onset.
- **Before onset:** L1 should fall below chance, since rest and tapping alternate, and Sport2's
  fixed finger order can push its finger schemes above it: the predecessor confound, not a bug.

Each dataset is one entry of ``DATASETS``: its folder, how its splits are cut and the schemes it can
test. The own recording becomes one more entry once it exists. Prints the results and writes
nothing. Results: ``docs/development/experiments/sanity-run.md``.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from fnirs_analyses.classify.scoring import TRIAL_TIMES_SECONDS, selection_objective
from tools.datasets import sport2
from tools.datasets.finger_tapping import L1, L2, L2B, L3, L4, TAPS_PER_GROUP, LabelScheme
from tools.experiments.signal_cache import SignalCache
from tools.experiments.splits import ALL_TRIALS, Split, between_runs_split, within_run_split
from tools.experiments.subject_statistics import summarize
from tools.experiments.subjects import apply_inclusion, first_runs, included_subjects
from tools.experiments.sweep import Configuration, SweepResults, sweep
from tools.experiments.trial_average import trial_average
from tools.training.training import TrainingSetup, shrinkage_lda

REPO_ROOT = Path(__file__).resolve().parents[2]
BIDS = REPO_ROOT / "data" / "bids"

SplitMaker = Callable[[str, Sequence[Path], float], Split]  # subject, its runs, W_max


@dataclass(frozen=True, slots=True)
class DatasetPlan:
    """A dataset of the sanity run: where it is, which runs a subject needs, how a subject's split
    is cut from them, and the label schemes it can test."""

    name: str
    path: Path
    runs_needed: int
    split: SplitMaker
    schemes: tuple[LabelScheme, ...]


def _within_sport2_run(subject: str, runs: Sequence[Path], longest: float) -> Split:
    return within_run_split(
        subject, runs[0], sport2.TAPS_PER_ROUND, sport2.CALIBRATION_ROUNDS, longest
    )


def _run_1_to_run_2(subject: str, runs: Sequence[Path], longest: float) -> Split:
    return between_runs_split(subject, runs[0], runs[1], TAPS_PER_GROUP)


# EDIT THESE CONSTANTS
DATASETS = (
    # One run of five rounds: rounds 1–3 calibrate, rounds 4 and 5 are the test.
    DatasetPlan("sport2", BIDS / "sport2", 1, _within_sport2_run, (L1, L2, L2B, L3, L4)),
    # Run 1 trains, run 2 tests. Every run has the same finger order, so only rest vs tapping.
    DatasetPlan("finger-tapping-2025", BIDS / "finger-tapping-2025", 2, _run_1_to_run_2, (L1,)),
    # The own recording: one more DatasetPlan once it is converted to BIDS.
)
SEED = 0
REPLAYS = 5  # subjects × schemes a session replays per dataset, chosen from the seed
REPORTED_SECONDS = (-5.0, -2.0, 0.0, 3.0, 6.0, 10.0)
PEAK_SECONDS = (0.0, 15.0)  # where the tapping HbO's peak is looked for
N_JOBS = 4


def configurations(dataset: Path, schemes: Sequence[LabelScheme]) -> list[Configuration]:
    """Return one configuration per scheme: shrinkage LDA on the dataset's signal settings and
    the default windows, label delay and features."""
    return [
        Configuration(
            "default",
            scheme.name,
            "lda",
            TrainingSetup.from_dataset(dataset, scheme.classes),
            shrinkage_lda,
        )
        for scheme in schemes
    ]


def splits(plan: DatasetPlan, longest: float) -> tuple[list[Split], list[str]]:
    """Return the included subjects' splits, and a line per subject on the inclusion rule."""
    inclusions = apply_inclusion(first_runs(plan.path, plan.runs_needed))
    lines = [
        f"  {item.subject}: bad pairs {list(item.bad_pairs)}"
        + ("" if item.included else ", excluded")
        for item in inclusions
    ]
    kept = included_subjects(inclusions)
    return [plan.split(item.subject, item.runs, longest) for item in kept], lines


def curve_lines(results: SweepResults, schemes: Sequence[LabelScheme]) -> list[str]:
    """Return, per scheme and set of test trials, the subjects' mean, SD and CI of the objective
    and at each reported time, against the scheme's chance level."""
    times = list(results.times_seconds)
    lines = []
    for scheme in schemes:
        members = [score for score in results.scores if score.scheme == scheme.name]
        lines.append(f"{scheme.name} {list(scheme.classes.names)}, chance {scheme.chance:.3f}")
        for trials in members[0].curves:
            mean = [selection_objective(score.curves[trials]) for score in members]
            parts = [_summary("mean 1–10 s", mean)]
            for seconds in REPORTED_SECONDS:
                index = times.index(seconds)
                values = [score.curves[trials].balanced_accuracy[index] for score in members]
                parts.append(_summary(f"{seconds:g} s", values))
            lines.append(f"  {_trials_name(trials)}: " + "; ".join(parts))
    return lines


def alignment_lines(splits: Sequence[Split], dataset: Path) -> list[str]:
    """Return when the tapping trials' mean HbO over the good pairs peaks on each subject's test
    recording, and the group's mean curve, with the rest trials' for comparison."""
    setup = TrainingSetup.from_dataset(dataset, L1.classes)
    cache = SignalCache()
    tapping, rest, peaks = [], [], []
    for split in splits:
        average = trial_average(
            cache.prepared(split.test, setup), cache.signal(split.test, setup), setup.classes
        )
        hbo = [index for index, channel in enumerate(average.channels) if channel.measure == "hbo"]
        by_class = np.nanmean(average.mean[:, :, hbo], axis=2)
        tap_curve = by_class[:, average.classes.index("tapping")]
        tapping.append(tap_curve)
        rest.append(by_class[:, average.classes.index("rest")])
        window = (average.times_seconds >= PEAK_SECONDS[0]) & (
            average.times_seconds <= PEAK_SECONDS[1]
        )
        peaks.append(float(average.times_seconds[window][np.nanargmax(tap_curve[window])]))
    times = average.times_seconds
    group_tap = np.nanmean(tapping, axis=0)
    group_rest = np.nanmean(rest, axis=0)
    window = (times >= PEAK_SECONDS[0]) & (times <= PEAK_SECONDS[1])
    peak = float(times[window][np.nanargmax(group_tap[window])])
    lines = [
        f"  Peak of each subject's tapping HbO: median {np.median(peaks):.1f} s, range "
        f"{min(peaks):.1f}–{max(peaks):.1f} s ({', '.join(f'{p:.1f}' for p in peaks)})",
        f"  Peak of the group's mean: {peak:.1f} s",
        "  Group mean HbO (µM) by time since onset, tapping / rest:",
    ]
    for seconds in (-5, -2, 0, 2, 4, 5, 6, 7, 8, 10, 12, 15, 20):
        index = int(np.argmin(np.abs(times - seconds)))
        lines.append(
            f"    {seconds:>3} s: {_micromolar(group_tap[index], average.unit)} / "
            f"{_micromolar(group_rest[index], average.unit)}"
        )
    return lines


def main() -> int:
    """Run every dataset and print what it shows."""
    for plan in DATASETS:
        grid = configurations(plan.path, plan.schemes)
        longest = max(configuration.setup.window.window_seconds for configuration in grid)
        subject_splits, inclusion = splits(plan, longest)
        print(f"== {plan.name}: {len(subject_splits)} of {len(inclusion)} subjects included")
        print("\n".join(inclusion))
        results = sweep(
            subject_splits,
            grid,
            seed=SEED,
            times_seconds=TRIAL_TIMES_SECONDS,
            replays=REPLAYS,
            n_jobs=N_JOBS,
        )
        print(f"Replayed in a session, identical: {list(results.replayed)}")
        print("\n".join(curve_lines(results, plan.schemes)))
        print("Onset alignment")
        print("\n".join(alignment_lines(subject_splits, plan.path)))
        print()
    return 0


def _summary(label: str, values: Sequence[float]) -> str:
    summary = summarize(values)
    return f"{label} {summary.mean:.3f} ({summary.ci_low:.3f}–{summary.ci_high:.3f})"


def _trials_name(trials: str) -> str:
    return "all test trials" if trials == ALL_TRIALS else f"round {trials}"


def _micromolar(value: float, unit: str) -> str:
    scale = {"M": 1e6, "mM": 1e3, "µM": 1.0, "uM": 1.0}.get(unit, 1.0)
    suffix = "" if unit in ("M", "mM", "µM", "uM") else f" [{unit}]"
    return f"{value * scale:+.3f}{suffix}"


if __name__ == "__main__":
    raise SystemExit(main())
