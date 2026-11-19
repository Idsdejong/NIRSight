"""Train rest vs tapping on eps-finger-tapping-2026 sub-01, runs 1–5, and save the model there.

Tapping is the five finger trials. Rest is the cued rest trials (``still``) and the last
``LATE_REST_SECONDS`` of each rest between trials that follows a still: at least 20 s after the
last tap, so a window there holds little of a tap's response. ``events.tsv`` has no marker for
that time, so ``with_late_rests`` adds one in memory, ``late rest``, before the windows are
labelled; the files stay as they are.

The configuration is train_failed_attempt_own's, the RQ4 sweep's choice: the Sweep preset, 4 s
windows, no label delay, the mean and slope of HbO and HbR, logistic regression (C = 1) with
balanced class weights. The baseline is the protocol's initial rest (baseline markers), whatever
``nirsight.json`` holds; the processing rate and quality thresholds come from ``nirsight.json``.
A session that predicts with the model needs the Sweep preset and the recordings' rate and pairs;
over LSL without the experiment it has no markers, so it needs a first-N-s baseline (it warns)
and Classify's Predict set to Always. Prints the late rests per run, the windows per class, the
trained spans and the saved files. Exits 0 once saved, 1 when the name is taken.

Run with ``uv run python -m tools.training.train_eps_finger_tapping_2026``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from fnirs_analyses.classify.model import Classes
from fnirs_analyses.classify.windows import WindowSpec
from fnirs_analyses.core.baseline import BaselineMarkers
from fnirs_analyses.core.events import Marker, MarkerMap
from fnirs_analyses.processing.presets import SWEEP
from fnirs_analyses.session.dataset import prepare_recording
from tools.training.training import (
    TrainingItem,
    TrainingSetup,
    balanced_logistic_regression,
    fit,
    prepared_windows,
    save_in_datasets,
    summary,
)

REPO_ROOT = Path(__file__).resolve().parents[2]

# EDIT THESE CONSTANTS
DATASET = REPO_ROOT / "data" / "bids" / "eps-finger-tapping-2026"
RUNS = (1, 2, 3, 4, 5)
LATE_REST_SECONDS = 10.0  # the end of a rest after a still that counts as rest
NAME = "sara-r1-5-still-latest-vs-tap-lr"
SEED = 0

STILL = "still"
REST = "rest"
LATE_REST = "late rest"
CLASSES = Classes(
    (
        ("rest", (STILL, LATE_REST)),
        ("tapping", ("thumb", "index", "middle", "ring", "little")),
    )
)


def recording(run: int) -> Path:
    """Return the file of sub-01's run ``run``."""
    return DATASET / "sub-01" / "nirs" / f"sub-01_task-motor_run-{run:02d}_nirs.snirf"


def with_late_rests(
    markers: Sequence[Marker], marker_map: MarkerMap, seconds: float
) -> tuple[Marker, ...]:
    """Return the raw ``markers`` (in time order) with a ``late rest`` marker ``seconds`` before
    the end of each rest that directly follows a still; at the rest's start when it is shorter.
    A rest with no marker after it keeps none."""
    names = [marker.value for marker in marker_map.translate(markers)]
    added = [
        Marker(max(markers[i].time, markers[i + 1].time - seconds), LATE_REST)
        for i in range(1, len(markers) - 1)
        if names[i] == REST and names[i - 1] == STILL
    ]
    return tuple(sorted([*markers, *added], key=lambda marker: marker.time))


def main() -> int:
    """Train on the configured runs and save the model; return 1 if the name is taken."""
    items = [TrainingItem(recording(run)) for run in RUNS]
    setup = TrainingSetup.from_dataset(DATASET, CLASSES, window=WindowSpec(4.0))
    setup = replace(setup, preset=SWEEP, baseline_rule=BaselineMarkers())
    windows = []
    for run, item in zip(RUNS, items, strict=True):
        prepared = prepare_recording(item.path, setup.baseline_rule, setup.thresholds)
        markers = with_late_rests(prepared.markers, prepared.settings.markers, LATE_REST_SECONDS)
        late = sum(marker.value == LATE_REST for marker in markers)
        print(f"run {run}: {late} late rests")
        windows.append(prepared_windows(replace(prepared, markers=markers), setup).used())
    model = fit(
        windows, setup, NAME, "logistic_regression (balanced)", balanced_logistic_regression, SEED
    )
    try:
        paths = save_in_datasets(model, items)
    except FileExistsError as error:
        print(f"error: {error}")
        return 1
    print(summary(model, windows, paths))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
