"""RQ4's figure from the redone sweep's records (``reports/sweep-plan.md``, its figure section).

    PYTHONUTF8=1 uv run python -m tools.figures.rq4_figure

- **a**: every configuration's mean balanced accuracy over 1–10 s against its filter's group delay
  at 0.1 Hz, coloured by dataset as F2: the open-access test blue, the own fixed order pink, the
  own balanced order green. Filled markers per second, open markers whole window. The open-access
  spread is its test score; each own recording's is its plain leave-one-run-out score,
  descriptive only. The large marker per colour is that dataset's fair result: the open-access
  choice on its test, and each own recording's nested result at its folds' mean filter delay.
  The key sits above the panel, the colours' legend in b.
- **b**: per second minus whole window against the window length, one line per dataset: the mean
  over the input factorial's pairs that differ only in resolution, at each model's base point.

The delay is the filter's alone: the window's W/2 isn't added, so a model's real delay can be
larger, depending on its features. It is the ``group_delay_seconds`` the sweep computed for each
configuration on the unit's first recording (``<unit>/settings.json``), the value its
``total_delay_seconds`` adds W/2 to (``make_figures.check_f4`` checks that they agree). A few
filters' is negative at 0.1 Hz; a line marks 0. A linear detrend's (as the filter or as its high
pass) isn't known: those configurations stay out of panel a (180 of each dataset's 4048 scored).
A nested fold whose choice has a detrend counts a filter delay of 0, as the record's
``mean_total_delay_seconds`` counts its W/2 only, so that mean is then a lower bound
(``folds_with_window_delay_only`` in the record's ``settings.json``; one fold of the balanced
order's five).

Most configurations share the base point's filter, so the small markers would stack in a few
vertical columns: each is shifted by a fixed horizontal jitter of at most ±``JITTER_SECONDS``,
taken from a hash of its model and id (the same on every run and in any order). The three
datasets' small markers are drawn interleaved, ``ROUNDS`` slices each in an order fixed by
another hash, so that no colour's column hides another's. The large markers aren't jittered.

It reads ``reports/experiments/data/rq4-sweep/<unit>/`` (``rq4_sweep collect``) and writes
``reports/figures/f4-sweep.pdf`` and ``.png``.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import zlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import cache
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
JITTER_SECONDS = 0.2  # the small markers' largest horizontal shift in panel a
SMALL_ALPHA = 0.45  # the small markers' opacity in panel a
ROUNDS = 20  # the slices each dataset's small markers are drawn in, interleaved
# What each part of the figure reads: the unit, its label and its colour.
DATASETS = (
    ("open-test", "open-access (test)", FT_COLOUR),
    ("own-fixed", "own, fixed order", FIXED_COLOUR),
    ("own-balanced", "own, balanced random order", BALANCED_COLOUR),
)
PAIRED = ("model", "window_seconds", "features", "kept", "common_average")


@dataclass(frozen=True, slots=True)
class Point:
    model: str
    configuration: str
    block: str
    values: Mapping[str, str]
    delay: float | None  # the filter's group delay at 0.1 Hz; None when it isn't known
    objective: float


@cache
def unit_settings(folder: Path) -> Mapping[str, object]:
    """Return the unit's ``settings.json`` (read once: it is large)."""
    return json.loads((folder / "settings.json").read_text(encoding="utf-8"))


def filter_delays(folder: Path) -> dict[tuple[str, str], float | None]:
    """Return each configuration's filter group delay at 0.1 Hz by (model, id), as the sweep
    computed it (``settings.json``); None when it isn't known (a linear detrend)."""
    return {
        (item["model"], item["id"]): item["group_delay_seconds"]
        for item in unit_settings(folder)["configurations"]
    }


def read_points(folder: Path) -> list[Point]:
    """Return the unit's configurations as ``configurations.csv`` holds them, each with its
    filter's group delay."""
    delays = filter_delays(folder)
    with open(folder / "configurations.csv", newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    return [
        Point(
            row["model"],
            row["configuration"],
            row["block"],
            row,
            delays[row["model"], row["configuration"]],
            float(row["objective"]) if row["objective"] else math.nan,
        )
        for row in rows
    ]


def nested_choices(folder: Path) -> list[dict[str, str]]:
    """Return an own recording's nested choice per graded run (``nested-choices.csv``)."""
    with open(folder / "nested-choices.csv", newline="", encoding="utf-8") as file:
        return [row for row in csv.DictReader(file) if row["pool"] == OVERALL]


def nested_filter_delay(folder: Path) -> tuple[float, int]:
    """Return an own recording's folds' mean filter delay and how many folds' choices have none
    known. Such a fold counts 0, as the record's mean total delay counts its W/2 only: the mean
    is then a lower bound."""
    delays = filter_delays(folder)
    found = [delays[row["model"], row["configuration"]] for row in nested_choices(folder)]
    unknown = sum(delay is None for delay in found)
    return float(np.mean([0.0 if delay is None else delay for delay in found])), unknown


def fair_result(unit: str, folder: Path, points: Sequence[Point]) -> tuple[float, float]:
    """Return the dataset's fair result as (filter delay, objective): the open-access overall
    choice on its test, or the own recording's nested result at its folds' mean filter delay."""
    if unit == "open-test":
        develop = folder.parent / "open-develop"
        with open(develop / "chosen.csv", newline="", encoding="utf-8") as file:
            (chosen,) = [row for row in csv.DictReader(file) if row["pool"] == OVERALL]
        (point,) = [
            item
            for item in points
            if (item.model, item.configuration) == (chosen["model"], chosen["configuration"])
        ]
        assert point.delay is not None, "the open-access choice's filter delay is known"
        return point.delay, point.objective
    nested = unit_settings(folder)["nested"]
    return nested_filter_delay(folder)[0], float(nested["objective"])


def _hash(text: str) -> float:
    """Return a fraction in [0, 1] fixed by the text: the same on every run."""
    return zlib.crc32(text.encode()) / 0xFFFFFFFF


def jitter(point: Point) -> float:
    """Return the point's horizontal shift in panel a: within ±``JITTER_SECONDS``, fixed by a
    hash of its model and id."""
    return (2 * _hash(f"{point.model}/{point.configuration}") - 1) * JITTER_SECONDS


def adds_up(point: Point) -> bool:
    """Whether the configuration's filter delay plus W/2 is the record's total delay (both
    unknown for a detrend)."""
    total = point.values["total_delay_seconds"]
    if point.delay is None or total == "":
        return point.delay is None and total == ""
    return abs(point.delay + float(point.values["window_seconds"]) / 2 - float(total)) <= 1e-9


def left_out(points: Sequence[Point]) -> int:
    """Return how many scored configurations panel a leaves out: those without a known filter
    delay."""
    return sum(item.delay is None and not math.isnan(item.objective) for item in points)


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
    top.axvline(0.0, color=GUIDE, lw=0.6, zorder=1)
    bottom.axhline(0.0, color=GUIDE, lw=0.6, zorder=1)
    # The small markers per dataset and resolution, each group in an order fixed by a hash and
    # cut into ROUNDS slices, drawn round by round: no dataset's column hides another's, and each
    # slice is one colour (one marker in the PDF, not one per point).
    groups: list[tuple[list[Point], str, str]] = []
    for unit, label, colour in DATASETS:
        folder = record / unit
        points = [item for item in read_points(folder) if not math.isnan(item.objective)]
        for resolution, face in ((PER_SECOND, colour), (WHOLE_WINDOW, "none")):
            members = sorted(
                (
                    item
                    for item in points
                    if item.values["resolution"] == resolution and item.delay is not None
                ),
                key=lambda item: _hash(f"{unit}/{item.model}/{item.configuration}"),
            )
            groups.append((members, face, colour))
        delay, objective = fair_result(unit, folder, points)
        top.scatter([delay], [objective], s=46, color=colour, edgecolor=INK, lw=0.9, zorder=4)
        gain = resolution_gain(points)
        bottom.plot(
            list(gain), list(gain.values()), color=colour, lw=1.2, marker="o", ms=2.5, label=label
        )
    for round_ in range(ROUNDS):
        for members, face, colour in groups:
            part = members[round_ * len(members) // ROUNDS : (round_ + 1) * len(members) // ROUNDS]
            top.scatter(
                [item.delay + jitter(item) for item in part],
                [item.objective for item in part],
                s=5,
                facecolor=face,
                edgecolor=colour,
                lw=0.4,
                alpha=SMALL_ALPHA,
                zorder=2,
            )
    top.set_title("a  Every configuration", loc="left")
    top.set_xlabel("Filter group delay at 0.1 Hz (s)")
    top.set_ylabel("Balanced accuracy, mean over 1–10 s")
    top.text(
        1.0,
        1.02,
        "● per second   ○ whole window\nlarge: the dataset's result",
        transform=top.transAxes,
        ha="right",
        va="bottom",
        color=MUTED,
        fontsize=6.5,
        linespacing=1.1,
    )
    bottom.legend(loc="upper left", frameon=False, fontsize=7, handletextpad=0.3)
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
