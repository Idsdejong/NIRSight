"""Read Turbo-Satori's GLM exports: ``_GLMResults_TSI.txt``, ``_AROrders_TSI.txt`` and the
protocol ``_autosave.prt``.

- GLM results: per species (``oxy-Hb``, ``deoxy-Hb``, ``total-Hb``) a line per channel,
  ``S1-D1:`` then (beta, t, p) per design column. In the Sport2 exports the 15 columns are the 7
  protocol conditions, then 8 confounds (constant, linear and 3 sine/cosine pairs; their order
  within the confounds is not known). The contrast section is read but empty there.
- AR orders: per species a line ``S1-D1:   10`` per channel (the total heading is written
  ``total-hb``).
- Protocol (``ResolutionOfTime: Volumes``): per condition its blocks as 1-based first and last
  volumes, both included.

Channel names are returned as pairs (``"S1_D1"``). These are TS's outputs, so only the TS audits
and tests read them. See docs/development/turbosatori/replication.md "Response".
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

SPECIES = {"oxy-hb": "hbo", "deoxy-hb": "hbr", "total-hb": "hbt"}  # headings, case-folded
_CHANNEL = re.compile(r"^S(\d+)-D(\d+):(.*)$")


@dataclass(frozen=True, slots=True, eq=False)
class GlmResults:
    """Per measure (``hbo``, ``hbr``, ``hbt``) and pair, ``(n_columns, 3)``: beta, t and p."""

    fits: dict[str, dict[str, np.ndarray]]


def read_glm_results(path: str | os.PathLike[str]) -> GlmResults:
    """Return the model-fit section of a ``_GLMResults_TSI.txt``."""
    fits: dict[str, dict[str, np.ndarray]] = {}
    for measure, pair, numbers in _channel_lines(path, "Model fit per channel for"):
        if len(numbers) % 3:
            raise ValueError(f"{path}: {pair} has {len(numbers)} numbers; expected triplets")
        fits.setdefault(measure, {})[pair] = np.array(numbers).reshape(-1, 3)
    return GlmResults(fits)


def read_ar_orders(path: str | os.PathLike[str]) -> dict[str, dict[str, int]]:
    """Return the AR order per measure and pair of an ``_AROrders_TSI.txt``."""
    orders: dict[str, dict[str, int]] = {}
    for measure, pair, numbers in _channel_lines(path, "AR order per channel for"):
        if len(numbers) != 1:
            raise ValueError(f"{path}: {pair} has {len(numbers)} orders; expected 1")
        orders.setdefault(measure, {})[pair] = int(numbers[0])
    return orders


def read_protocol(path: str | os.PathLike[str]) -> tuple[tuple[tuple[int, int], ...], ...]:
    """Return per condition its blocks as (first, last) 1-based volumes, both included."""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    conditions = []
    index = 0
    while index < len(lines):
        if lines[index].startswith("Cond."):
            count = int(lines[index + 1])
            rows = lines[index + 2 : index + 2 + count]
            conditions.append(tuple((int(a), int(b)) for a, b in (row.split() for row in rows)))
            index += 2 + count
        else:
            index += 1
    return tuple(conditions)


def _channel_lines(
    path: str | os.PathLike[str], section: str
) -> list[tuple[str, str, list[float]]]:
    """Return (measure, pair, numbers) for each channel line under a heading starting with
    ``section``; lines under any other heading are skipped."""
    found = []
    measure = None
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith(section):
            name = line.removeprefix(section).strip().split(" (")[0].casefold()
            if name not in SPECIES:
                raise ValueError(f"{path}: unknown species {name!r} in {line!r}")
            measure = SPECIES[name]
        elif match := _CHANNEL.match(line):
            if measure is not None:
                source, detector, rest = match.groups()
                numbers = [float(x) for x in rest.split()]
                found.append((measure, f"S{source}_D{detector}", numbers))
        elif line.strip():
            measure = None
    return found
