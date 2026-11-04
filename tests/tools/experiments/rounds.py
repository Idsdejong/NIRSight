"""A synthetic dataset for the experiment tools: runs of five rounds of tapping, as Sport2's."""

from __future__ import annotations

from collections.abc import Collection
from pathlib import Path

import numpy as np

from fnirs_analyses.core.baseline import BaselineMarkers
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.formats.bids.paths import recording_path
from fnirs_analyses.formats.bids.write import create_dataset, import_recording
from fnirs_analyses.session.dataset import DatasetConfig, save_config
from fnirs_analyses.session.settings import SessionSettings
from tests.fnirs_analyses import helpers
from tools.datasets.finger_tapping import MARKERS
from tools.datasets.sport2 import ROUNDS

VALUES = {entry.name: int(entry.value) for entry in MARKERS.entries}
TASK_VALUES = tuple(VALUES[name] for name in ("thumb", "index", "middle", "ring", "little"))
BASELINE_SECONDS = 30.0
TRIAL_SECONDS = 10.0
FINAL_REST_SECONDS = 30.0


def new_dataset(root: Path, name: str = "study") -> Path:
    """Return a new dataset with the finger-tapping marker map and the marker baseline."""
    folder = create_dataset(root / name, name)
    save_config(folder, DatasetConfig("motor", SessionSettings(MARKERS, BaselineMarkers())))
    return folder


def tap_blocks(rounds: tuple[tuple[str, ...], ...] = ROUNDS) -> tuple[tuple[int, float], ...]:
    """Return the blocks of a run: a baseline, each tap followed by a rest, a final rest."""
    trials = []
    for names in rounds:
        for name in names:
            trials += [(VALUES[name], TRIAL_SECONDS), (VALUES["rest"], TRIAL_SECONDS)]
    return (
        (VALUES["initial rest"], BASELINE_SECONDS),
        *trials,
        (VALUES["final rest"], FINAL_REST_SECONDS),
    )


def tap_recording(
    rng: np.random.Generator,
    *,
    rounds: tuple[tuple[str, ...], ...] = ROUNDS,
    uncoupled_pairs: Collection[int] = (),
) -> Recording:
    """Return a run of ``rounds``: every tap gets a response, and pairs pass the flags except for
    ``uncoupled_pairs``."""
    synthetic = helpers.synthetic_recording(
        blocks=tap_blocks(rounds),
        task_values=TASK_VALUES,
        noise=0.002,
        pulse_amplitude=0.01,
        rng=rng,
        uncoupled_pairs=uncoupled_pairs,
    )
    return helpers.as_recording(synthetic)


def add_run(folder: Path, subject: str, run: int, recording: Recording) -> Path:
    """Import ``recording`` as run ``run`` of ``subject`` and return its file."""
    source = helpers.write_snirf(recording, folder.parent / f"{subject}-{run}.snirf")
    target = recording_path(folder, subject, "motor", run)
    import_recording(source, target)
    return target
