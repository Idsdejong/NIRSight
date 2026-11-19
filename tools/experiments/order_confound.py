"""Rest vs tap on an own recording, scored by the previous trial: the order confound, measured.

In the random runs no still follows a still (``max_in_a_row=1``), so every still follows a tap,
while a tap follows a still about half the time. A model that reads the previous trial's response
then scores before onset. This tool trains leave-one-run-out on sub-01 (each run held out once,
the model fitted on the others), with the sweep's choice (Sweep preset, W = 4 s, mean and slope of
HbO and HbR, balanced logistic regression) and rest = the cued rest ``still``, as a session scores
it. It scores the held-out run's trials in three groups: still, tap after a tap, tap after a still.
A run's first trial has no previous trial and is left out.

The curve from −5 to −1 s is the paper's pre-onset control: every window predicted, any latest
prediction (``within_trial=False``). From 0 s it is what a session scores: predictions during
trials, from the onset. Each group's value is its share of trials predicted right; ``all`` is
the balanced accuracy of every trial, and ``matched`` of still against tap after a tap, the two
groups whose previous trial is the same.

Writes ``groups.csv`` (group, t, share right, trials) and ``settings.json`` to ``--out``, and
prints the table. Run with ``uv run python -m tools.experiments.order_confound --dataset
eps-finger-tapping-2026 --out <folder>``.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

import numpy as np

from fnirs_analyses.classify.model import NO_CLASS, Model
from fnirs_analyses.classify.scoring import TrialScores, score_trials
from fnirs_analyses.classify.windows import WindowSpec
from fnirs_analyses.core.baseline import BaselineMarkers
from fnirs_analyses.core.events import Marker
from fnirs_analyses.processing.presets import SWEEP
from fnirs_analyses.session.dataset import prepare_recording
from tools.datasets.failed_attempt_own import REST_VS_TAPPING
from tools.experiments.batch_scoring import held_out_predictions
from tools.experiments.results import tree_state
from tools.training.training import (
    RecordingWindows,
    TrainingSetup,
    balanced_logistic_regression,
    fit,
    prepared_windows,
)

REPO_ROOT = Path(__file__).resolve().parents[2]

# EDIT THESE CONSTANTS
BIDS = REPO_ROOT / "data" / "bids"
SUBJECT = "01"
SEED = 0
WINDOW = WindowSpec(4.0)
# No window ends exactly at an onset, so a session has nothing to score at 0 s.
TIMES_SECONDS = np.concatenate([np.arange(-5.0, 0.0), np.arange(1.0, 11.0)])

CLASSES = REST_VS_TAPPING
REST = 0  # the class index of rest in CLASSES
GROUPS = ("still", "tap after tap", "tap after still")


def recordings(dataset: Path) -> list[Path]:
    """Return the subject's recordings in ``dataset``, in run order."""
    return sorted((dataset / f"sub-{SUBJECT}" / "nirs").glob(f"sub-{SUBJECT}_*_nirs.snirf"))


def group_of(previous: str, current: str) -> str:
    """Return the group of a trial ``current`` whose previous trial is ``previous``; both are
    marker names in a class."""
    if CLASSES.index_of(current) == REST:
        return "still"
    return "tap after still" if CLASSES.index_of(previous) == REST else "tap after tap"


def grouped(markers: Sequence[Marker]) -> dict[str, list[Marker]]:
    """Return, per group, the markers to score that group alone: its trials and every marker in
    no class, so each trial still ends at the next marker."""
    trials = [marker for marker in markers if CLASSES.index_of(marker.value) != NO_CLASS]
    keep: dict[str, set[int]] = {group: set() for group in GROUPS}
    for previous, current in zip(trials, trials[1:], strict=False):
        keep[group_of(previous.value, current.value)].add(id(current))
    return {
        group: [
            marker
            for marker in markers
            if CLASSES.index_of(marker.value) == NO_CLASS or id(marker) in ids
        ]
        for group, ids in keep.items()
    }


def curve(windows: RecordingWindows, model: Model, markers: Sequence[Marker]) -> TrialScores:
    """Return the trial curve of ``markers``: the pre-onset control before 0 s, a session's
    scoring from 0 s."""
    before = TIMES_SECONDS < 0
    pre = score_trials(
        held_out_predictions(model, windows, every_window=True),
        CLASSES,
        markers,
        TIMES_SECONDS[before],
        within_trial=False,
    )
    live = score_trials(
        held_out_predictions(model, windows), CLASSES, markers, TIMES_SECONDS[~before]
    )
    return replace(
        live,
        times_seconds=TIMES_SECONDS,
        predicted=np.hstack([pre.predicted, live.predicted]),
        balanced_accuracy=np.concatenate([pre.balanced_accuracy, live.balanced_accuracy]),
        recall=np.vstack([pre.recall, live.recall]),
        n_trials=np.concatenate([pre.n_trials, live.n_trials]),
    )


def pooled(curves: Sequence[TrialScores]) -> tuple[np.ndarray, np.ndarray]:
    """Return the share of trials predicted right at each time over ``curves``, and the trials
    that count."""
    predicted = np.vstack([c.predicted for c in curves])
    expected = np.concatenate([c.expected for c in curves])[:, None]
    counted = predicted != NO_CLASS
    n = counted.sum(axis=0)
    right = ((predicted == expected) & counted).sum(axis=0)
    return np.where(n > 0, right / np.maximum(n, 1), np.nan), n


def balanced(curves: Sequence[TrialScores]) -> tuple[np.ndarray, np.ndarray]:
    """Return the balanced accuracy over ``curves`` pooled: the mean of each class's share."""
    predicted = np.vstack([c.predicted for c in curves])
    expected = np.concatenate([c.expected for c in curves])
    shares, total = [], np.zeros(len(TIMES_SECONDS), dtype=np.int64)
    for index in range(len(CLASSES)):
        of_class = predicted[expected == index]
        counted = of_class != NO_CLASS
        n = counted.sum(axis=0)
        total += n
        shares.append(
            np.where(n > 0, ((of_class == index) & counted).sum(axis=0) / np.maximum(n, 1), np.nan)
        )
    return np.nanmean(shares, axis=0), total


def main(arguments: Sequence[str] | None = None) -> int:
    """Score the dataset's runs leave-one-run-out by group; write and print the table."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dataset", required=True, help="a folder in data/bids")
    parser.add_argument("--out", required=True, type=Path)
    options = parser.parse_args(arguments)
    state = tree_state(REPO_ROOT)
    dataset = BIDS / options.dataset
    setup = TrainingSetup.from_dataset(dataset, CLASSES, window=WINDOW)
    setup = replace(setup, preset=SWEEP, baseline_rule=BaselineMarkers())
    runs = []
    for path in recordings(dataset):
        prepared = prepare_recording(path, setup.baseline_rule, setup.thresholds)
        runs.append((path, prepared.translated_markers, prepared_windows(prepared, setup)))
    by_group: dict[str, list[TrialScores]] = {name: [] for name in (*GROUPS, "all", "matched")}
    for held_out, (_, markers, windows) in enumerate(runs):
        training = [w.used() for i, (_, _, w) in enumerate(runs) if i != held_out]
        model = fit(
            training,
            setup,
            "order-confound",
            "logistic_regression (balanced)",
            balanced_logistic_regression,
            SEED,
        )
        groups = grouped(markers)
        for name, group_markers in groups.items():
            by_group[name].append(curve(windows, model, group_markers))
        by_group["all"].append(curve(windows, model, markers))
        matched = [m for m in markers if m in groups["still"] or m in groups["tap after tap"]]
        by_group["matched"].append(curve(windows, model, matched))
    rows = []
    for name, curves in by_group.items():
        share, n = balanced(curves) if name in ("all", "matched") else pooled(curves)
        rows += [
            {"group": name, "t_seconds": int(t), "right": round(float(s), 4), "trials": int(k)}
            for t, s, k in zip(TIMES_SECONDS, share, n, strict=True)
        ]
    options.out.mkdir(parents=True, exist_ok=True)
    with open(options.out / "groups.csv", "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["group", "t_seconds", "right", "trials"])
        writer.writeheader()
        writer.writerows(rows)
    settings = {
        "dataset": options.dataset,
        "subject": SUBJECT,
        "recordings": [path.name for path, _, _ in runs],
        "classes": CLASSES.to_dict(),
        "preset": SWEEP.name,
        "window_seconds": WINDOW.window_seconds,
        "features": list(setup.features),
        "measures": list(setup.measures),
        "algorithm": "logistic_regression (balanced)",
        "seed": SEED,
        "commit": state.commit,
        "dirty": state.dirty,
    }
    (options.out / "settings.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")
    print(table(rows))
    return 0


def table(rows: Sequence[dict[str, object]]) -> str:
    """Return the rows as a Markdown table: a row per group, a column per time."""
    times = sorted({int(row["t_seconds"]) for row in rows})
    names = list(dict.fromkeys(str(row["group"]) for row in rows))
    lines = [
        "| group | trials | " + " | ".join(f"{t} s" for t in times) + " |",
        "|---|---|" + "---|" * len(times),
    ]
    for name in names:
        of = {int(r["t_seconds"]): r for r in rows if r["group"] == name}
        trials = max(int(r["trials"]) for r in of.values())
        cells = " | ".join(f"{float(of[t]['right']):.2f}".lstrip("0") for t in times)
        lines.append(f"| {name} | {trials} | {cells} |")
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
