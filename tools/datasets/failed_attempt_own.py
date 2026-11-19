"""The own NIRSport2 recording (reports/own-recording-protocol.md): its marker map, its run
designs, and the dataset they go in.

``main()`` creates ``data/bids/failed-attempt-own`` with ``nirsight.json`` (the marker map, the
baseline-markers rule) and ``stimulus.json`` (the designs), each only when absent, so a hand
edit stays. Then it prints, for ``SEED``, how often each condition follows each other one over a
session of ``RUNS`` random runs, how many of ``RATE_SEEDS`` seeds from ``SEED`` give a balanced
session, and the first of them. The Experiment tab reads the designs and draws the same runs from
the same seed.

The random run and the pilot use shuffled rounds (every condition once per round, never the same
cue twice in a row), so a balanced session has the 30 pairs of different conditions; the
fixed-order run and the resting state are listed orders.

Run with ``uv run python -m tools.datasets.failed_attempt_own``.
"""

from __future__ import annotations

from pathlib import Path

from fnirs_analyses.classify.model import Classes
from fnirs_analyses.core.baseline import BaselineMarkers
from fnirs_analyses.core.events import MarkerEntry, MarkerMap, Role
from fnirs_analyses.core.stimulus import (
    Gap,
    Phase,
    RunDesign,
    StimulusConfig,
    TrialOrder,
    balanced,
    balanced_seed,
    draw_run,
    pair_counts,
)
from fnirs_analyses.session.dataset import CONFIG_NAME, DatasetConfig, new_dataset, save_config
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.stimulus import STIMULUS_NAME, save_designs

REPO_ROOT = Path(__file__).resolve().parents[2]

# EDIT THESE CONSTANTS
ROOT = REPO_ROOT / "data" / "bids"
NAME = "failed-attempt-own"
TASK = "tapping"
SEED = 1
RUNS = 3
RATE_SEEDS = 1000

# The values of finger-tapping-2025, with 2 the rest between trials and 9 a cued rest trial,
# named "still" (its screen word: keep the hand still). The rest class is the cued trials
# (reports/paper-structure.md): a rest between trials follows a tap, so it is ignored.
MARKERS = MarkerMap(
    (
        MarkerEntry("1", "initial rest", Role.BASELINE),
        MarkerEntry("2", "rest", Role.IGNORE),
        MarkerEntry("3", "thumb", Role.TASK),
        MarkerEntry("4", "index", Role.TASK),
        MarkerEntry("5", "middle", Role.TASK),
        MarkerEntry("6", "ring", Role.TASK),
        MarkerEntry("7", "little", Role.TASK),
        MarkerEntry("8", "final rest", Role.IGNORE),
        MarkerEntry("9", "still", Role.REST),
    )
)

FINGERS = (3, 4, 5, 6, 7)
CUED_REST = 9

# Rest vs tapping on this dataset: rest is the cued rest trials only (``still``); the rests
# between trials follow a tap, so they are in no class.
REST_VS_TAPPING = Classes(
    (("rest", ("still",)), ("tapping", ("thumb", "index", "middle", "ring", "little")))
)
# An exploratory alternative: rest is the cued rest trials and the rests between trials. A rest
# between trials follows a tap, so its first seconds still carry the tap's response; the paper
# uses REST_VS_TAPPING.
ANY_REST_VS_TAPPING = Classes(
    (("rest", ("rest", "still")), ("tapping", ("thumb", "index", "middle", "ring", "little")))
)

RANDOM = RunDesign(
    "random",
    Phase(1, 30.0),
    tuple((value, 4) for value in (*FINGERS, CUED_REST)),
    10.0,
    Gap(2, 12.0, 20.0),
    order=TrialOrder.ROUNDS,
    max_in_a_row=1,
    end=Phase(8, 30.0),
)
PILOT = RunDesign(
    "pilot",
    RANDOM.start,
    tuple((value, 2) for value in RANDOM.values),
    RANDOM.trial_seconds,
    RANDOM.gap,
    order=TrialOrder.ROUNDS,
    max_in_a_row=1,
    end=RANDOM.end,
)
FIXED_ORDER = RunDesign(
    "fixed order",
    Phase(1, 20.0),
    tuple((value, 3) for value in FINGERS),
    10.0,
    Gap(2, 10.0, 10.0),
    order=TrialOrder.LISTED,
    gap_around=True,
    end=Phase(8, 20.0),
)
RESTING_STATE = RunDesign(
    "resting state", Phase(1, 300.0), (), 10.0, None, TrialOrder.LISTED, end=Phase(8, 2.0)
)
DESIGNS = StimulusConfig("Trigger", (RANDOM, PILOT, FIXED_ORDER, RESTING_STATE))


def create(root: Path, name: str = NAME) -> list[str]:
    """Create the dataset ``root/name`` and its two files, each only when absent; return a line
    per thing done or kept."""
    dataset = root / name
    lines = []
    if (dataset / "dataset_description.json").is_file():
        lines.append(f"{dataset} exists")
    else:
        new_dataset(root, name, TASK)
        save_config(dataset, DatasetConfig(TASK, SessionSettings(MARKERS, BaselineMarkers())))
        lines.append(f"Created {dataset} with {CONFIG_NAME}")
    if (dataset / STIMULUS_NAME).is_file():
        lines.append(f"Kept its {STIMULUS_NAME}")
    else:
        save_designs(dataset, DESIGNS)
        lines.append(f"Wrote {STIMULUS_NAME}: {', '.join(d.name for d in DESIGNS.designs)}")
    return lines


def pair_table(design: RunDesign, seed: int, runs: int) -> list[str]:
    """Return the table of how often each condition (row) is followed by each (column) over
    runs 1 to ``runs`` drawn with ``seed``, named by ``MARKERS``."""
    counts = pair_counts([draw_run(design, seed, run) for run in range(1, runs + 1)])
    names = [MARKERS.name(str(value)) for value in design.values]
    width = max(len(name) for name in names) + 2
    lines = [" " * width + "".join(f"{name:>{width}}" for name in names)]
    for row, before in zip(names, design.values, strict=True):
        cells = "".join(f"{counts.get((before, after), 0):>{width}}" for after in design.values)
        lines.append(f"{row:<{width}}{cells}")
    return lines


def main() -> int:
    """Create the dataset; print the pair table for ``SEED``, how often a session balances and
    the first balanced seed."""
    print("\n".join(create(ROOT)))
    print(f"\n{RANDOM.name}, seed {SEED}, runs 1–{RUNS}: row followed by column")
    print("\n".join(pair_table(RANDOM, SEED, RUNS)))
    found = sum(
        balanced(RANDOM, [draw_run(RANDOM, seed, run) for run in range(1, RUNS + 1)])
        for seed in range(SEED, SEED + RATE_SEEDS)
    )
    print(f"\nBalanced sessions: {found} of {RATE_SEEDS} seeds from {SEED}")
    seed = balanced_seed(RANDOM, RUNS, SEED)
    print(
        f"First seed from {SEED} with every pair: "
        + ("none in 10 000" if seed is None else str(seed))
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
