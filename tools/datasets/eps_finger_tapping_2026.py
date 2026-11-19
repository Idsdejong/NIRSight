"""The second own NIRSport2 dataset, a new subject recorded on 18 November 2026:
failed-attempt-own's marker map, with random runs whose cycles hold 3 still, 2 thumb and 1 of
each other finger.

A cycle gives 6 taps against 3 cued rests for rest vs tap, 2 thumb against 4 other fingers for
thumb vs other, and 2 index–middle against 2 ring–little. Every rest between trials stays
marker 2; the last 10 s of a rest after a still (at least 24 s after the last tap) is meant as an
extra rest sample, found afterwards from ``events.tsv``. The initial and final rests show their
names on the screen, not the cross. A rest follows the last trial too, so a still that ends a
run keeps its rest.

``main()`` gives ``data/bids/eps-finger-tapping-2026`` (created when absent) the marker map and the
baseline-markers rule when its marker map is empty, and writes ``stimulus.json`` when absent,
so a hand edit stays. Then it prints, for ``SEED``, how often each condition follows each other
one over ``RUNS`` random runs, how many of ``RATE_SEEDS`` seeds from ``SEED`` give a balanced
session, and the first of them.

Run with ``uv run python -m tools.datasets.eps_finger_tapping_2026``.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from fnirs_analyses.core.baseline import BaselineMarkers
from fnirs_analyses.core.stimulus import Phase, StimulusConfig, balanced, balanced_seed, draw_run
from fnirs_analyses.session.dataset import CONFIG_NAME, load_config, new_dataset, save_config
from fnirs_analyses.session.stimulus import STIMULUS_NAME, save_designs
from tools.datasets import failed_attempt_own
from tools.datasets.failed_attempt_own import MARKERS, pair_table

# EDIT THESE CONSTANTS
ROOT = failed_attempt_own.ROOT
NAME = "eps-finger-tapping-2026"
TASK = "motor"
SEED = 1
RUNS = 3
RATE_SEEDS = 1000

# One cycle, (marker value, trials): thumb twice, index, middle, ring and little once, still 3
# times. The rounds order shuffles each cycle on its own.
CYCLE = ((3, 2), (4, 1), (5, 1), (6, 1), (7, 1), (9, 3))
CYCLES = 3
# What the screen shows during the initial and the final rest, in place of the cross. The
# resting state keeps the cross: it is 300 s of fixation.
INITIAL_REST_TEXT = "INITIAL REST"
FINAL_REST_TEXT = "FINAL REST"

RANDOM = replace(
    failed_attempt_own.RANDOM,
    start=Phase(1, 30.0, INITIAL_REST_TEXT),
    conditions=tuple((value, n * CYCLES) for value, n in CYCLE),
    end=Phase(8, 30.0, FINAL_REST_TEXT),
    gap_after_last=True,
)
PILOT = replace(RANDOM, name="pilot", conditions=CYCLE)
FIXED_ORDER = replace(
    failed_attempt_own.FIXED_ORDER,
    start=Phase(1, 20.0, INITIAL_REST_TEXT),
    end=Phase(8, 20.0, FINAL_REST_TEXT),
)
DESIGNS = StimulusConfig("Trigger", (RANDOM, PILOT, FIXED_ORDER, failed_attempt_own.RESTING_STATE))


def configure(root: Path, name: str = NAME) -> list[str]:
    """Give the dataset ``root/name`` (created when absent) the marker map and the
    baseline-markers rule when its marker map is empty, and ``stimulus.json`` when absent;
    return a line per thing done or kept."""
    dataset = root / name
    lines = []
    if not (dataset / "dataset_description.json").is_file():
        new_dataset(root, name, TASK)
        lines.append(f"Created {dataset}")
    config = load_config(dataset)
    if config.settings.markers.entries:
        lines.append(f"Kept the marker map in its {CONFIG_NAME}")
    else:
        settings = replace(config.settings, markers=MARKERS, baseline_rule=BaselineMarkers())
        save_config(dataset, replace(config, settings=settings))
        lines.append(f"Wrote the marker map and the baseline-markers rule to its {CONFIG_NAME}")
    if (dataset / STIMULUS_NAME).is_file():
        lines.append(f"Kept its {STIMULUS_NAME}")
    else:
        save_designs(dataset, DESIGNS)
        lines.append(f"Wrote {STIMULUS_NAME}: {', '.join(d.name for d in DESIGNS.designs)}")
    return lines


def main() -> int:
    """Configure the dataset; print the pair table for ``SEED``, how often a session balances
    and the first balanced seed."""
    print("\n".join(configure(ROOT)))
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
