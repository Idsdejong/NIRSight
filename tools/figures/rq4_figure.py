"""RQ4's figure from the redone sweep's records (``reports/sweep-plan.md``, its figure section).

    PYTHONUTF8=1 uv run python -m tools.figures.rq4_figure

- **a**: every configuration's mean balanced accuracy over 1–10 s against its total delay (the
  filter's group delay at 0.1 Hz plus W/2), coloured by dataset as F2: the open-access test blue,
  the own fixed order pink, the own balanced order green. Filled markers per second, open markers
  whole window. The open-access spread is its test score; each own recording's is its plain
  leave-one-run-out score, descriptive only. The large marker per colour is that dataset's fair
  result: the open-access choice on its test, and each own recording's nested result at its folds'
  mean delay.
- **b**: per second minus whole window against the window length, one line per dataset: the mean
  over the input factorial's pairs that differ only in resolution, at each model's base point.

It reads ``reports/experiments/data/rq4-sweep/<unit>/`` (``rq4_sweep collect``) and writes
``reports/figures/f4-sweep.pdf`` and ``.png``.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from tools.figures.make_figures import (  # noqa: E402
    BALANCED_COLOUR,
    COLUMN_WIDTH_IN,
    FIGURES,
    FIXED_COLOUR,
    FT_COLOUR,
    GUIDE,
    INK,
    MUTED,
    STYLE,
    save,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
RECORD = REPO_ROOT / "reports" / "experiments" / "data" / "rq4-sweep"
OVERALL = "overall"
HEIGHT_IN = 4.2  # two panels at column width, one above the other
FACTORIAL = "factorial"
PER_SECOND, WHOLE_WINDOW = "second", "window"
# What each part of the figure reads: the unit, its label and its colour.
DATASETS = (
    ("open-test", "open-access (test)", FT_COLOUR),
    ("own-fixed", "own, fixed order", FIXED_COLOUR),
    ("own-balanced", "own, balanced order", BALANCED_COLOUR),
)
PAIRED = ("model", "window_seconds", "features", "kept", "common_average")


@dataclass(frozen=True, slots=True)
class Point:
    model: str
    configuration: str
    block: str
    values: Mapping[str, str]
    delay: float | None
    objective: float


def read_points(folder: Path) -> list[Point]:
    """Return the unit's configurations as ``configurations.csv`` holds them."""
    with open(folder / "configurations.csv", newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    return [
        Point(
            row["model"],
            row["configuration"],
            row["block"],
            row,
            float(row["total_delay_seconds"]) if row["total_delay_seconds"] else None,
            float(row["objective"]) if row["objective"] else math.nan,
        )
        for row in rows
    ]


def fair_result(unit: str, folder: Path, points: Sequence[Point]) -> tuple[float, float]:
    """Return the dataset's fair result as (delay, objective): the open-access overall choice on
    its test, or the own recording's nested result at its folds' mean delay."""
    if unit == "open-test":
        develop = folder.parent / "open-develop"
        with open(develop / "chosen.csv", newline="", encoding="utf-8") as file:
            (chosen,) = [row for row in csv.DictReader(file) if row["pool"] == OVERALL]
        (point,) = [
            item
            for item in points
            if (item.model, item.configuration) == (chosen["model"], chosen["configuration"])
        ]
        return float(point.delay), point.objective
    nested = json.loads((folder / "settings.json").read_text(encoding="utf-8"))["nested"]
    return float(nested["mean_total_delay_seconds"]), float(nested["objective"])


def resolution_gain(points: Sequence[Point]) -> dict[float, float]:
    """Return per window length the mean of per second minus whole window over the input
    factorial's pairs that differ only in resolution."""
    pairs: dict[tuple[str, ...], dict[str, float]] = {}
    for item in points:
        if item.block != FACTORIAL or math.isnan(item.objective):
            continue
        key = tuple(item.values[axis] for axis in PAIRED)
        pairs.setdefault(key, {})[item.values["resolution"]] = item.objective
    by_window: dict[float, list[float]] = {}
    for key, found in pairs.items():
        if PER_SECOND in found and WHOLE_WINDOW in found:
            window = float(key[PAIRED.index("window_seconds")])
            by_window.setdefault(window, []).append(found[PER_SECOND] - found[WHOLE_WINDOW])
    return {window: float(np.mean(values)) for window, values in sorted(by_window.items())}


def draw(record: Path = RECORD) -> plt.Figure:
    plt.rcParams.update(STYLE)
    fig, (top, bottom) = plt.subplots(
        2, 1, figsize=(COLUMN_WIDTH_IN, HEIGHT_IN), layout="constrained"
    )
    top.axhline(0.5, color=GUIDE, lw=0.6, ls=(0, (3, 2)), zorder=1)
    bottom.axhline(0.0, color=GUIDE, lw=0.6, zorder=1)
    for unit, label, colour in DATASETS:
        folder = record / unit
        points = [item for item in read_points(folder) if not math.isnan(item.objective)]
        for resolution, face in ((PER_SECOND, colour), (WHOLE_WINDOW, "none")):
            members = [
                item
                for item in points
                if item.values["resolution"] == resolution and item.delay is not None
            ]
            top.scatter(
                [item.delay for item in members],
                [item.objective for item in members],
                s=5,
                facecolor=face,
                edgecolor=colour,
                lw=0.4,
                alpha=0.45,
                zorder=2,
            )
        delay, objective = fair_result(unit, folder, points)
        top.scatter(
            [delay], [objective], s=46, color=colour, edgecolor=INK, lw=0.9, zorder=4, label=label
        )
        gain = resolution_gain(points)
        bottom.plot(
            list(gain), list(gain.values()), color=colour, lw=1.2, marker="o", ms=2.5, label=label
        )
    top.set_title("a  Every configuration", loc="left")
    top.set_xlabel("Total delay: filter at 0.1 Hz + $W/2$ (s)")
    top.set_ylabel("Balanced accuracy, mean over 1–10 s")
    top.set_xlim(left=0)
    top.text(
        0.99,
        0.02,
        "● per second   ○ whole window   large: the dataset's fair result",
        transform=top.transAxes,
        ha="right",
        va="bottom",
        color=MUTED,
        fontsize=7,
    )
    top.legend(loc="upper right", frameon=False, fontsize=7, handletextpad=0.3)
    bottom.set_title("b  Per second minus whole window", loc="left")
    bottom.set_xlabel("Window length $W$ (s)")
    bottom.set_ylabel("Difference (balanced accuracy)")
    bottom.set_xticks(range(2, 11))
    return fig


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--record", type=Path, default=RECORD)
    parser.add_argument("--figures", type=Path, default=FIGURES)
    parsed = parser.parse_args(arguments)
    for path in save(draw(parsed.record), parsed.figures, "f4-sweep"):
        print(f"Written {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
