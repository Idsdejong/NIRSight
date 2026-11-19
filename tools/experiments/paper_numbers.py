"""A paper's numbers, from a record's CSVs into ``\\newcommand`` lines of a ``.tex`` file.

The numbers are never copied by hand: each is named, says which rows of which CSV it comes from
and how it is computed, and writing fails when any of them can't come from the data.

To add a statistic: a function of the rows' values and an entry in ``STATISTICS``, or of two
groups' values and an entry in ``TWO_GROUP_STATISTICS``.

- A paired comparison is a column of per-subject differences, one row per subject: its mean and
  CIs, ``bootstrap_low``/``bootstrap_high`` and ``wilcoxon_p`` are statistics of that column.
- A comparison of two groups of subjects names the second group's rows in ``versus``: the
  ``difference`` of their means and ``mann_whitney_p``.
"""

from __future__ import annotations

import csv
import os
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from tools.experiments.results import SELECTED_FILE
from tools.experiments.subject_statistics import (
    bootstrap_interval,
    mann_whitney_test,
    summarize,
    wilcoxon_test,
)

_COMMAND_NAME = re.compile(r"[A-Za-z]+")
SEED = 0  # the bootstrap's, as the records' own comparisons use

STATISTICS: dict[str, Callable[[np.ndarray], float]] = {
    "mean": lambda values: float(values.mean()),
    "sd": lambda values: summarize(values).sd,
    "median": lambda values: float(np.median(values)),
    "min": lambda values: float(values.min()),
    "max": lambda values: float(values.max()),
    "count": lambda values: float(len(values)),
    "ci_low": lambda values: summarize(values).ci_low,
    "ci_high": lambda values: summarize(values).ci_high,
    "bootstrap_low": lambda values: bootstrap_interval(values, SEED).low,
    "bootstrap_high": lambda values: bootstrap_interval(values, SEED).high,
    "wilcoxon_p": lambda values: wilcoxon_test(values).p_value,
}
TWO_GROUP_STATISTICS: dict[str, Callable[[np.ndarray, np.ndarray], float]] = {
    "difference": lambda first, second: float(first.mean() - second.mean()),
    "mann_whitney_p": lambda first, second: mann_whitney_test(first, second).p_value,
}


@dataclass(frozen=True, slots=True)
class NamedNumber:
    """A number for a paper, computed from a record's CSV.

    - ``name``: the LaTeX command, letters only (``ldaMeanAccuracy`` gives ``\\ldaMeanAccuracy``).
    - ``file``: the CSV's name in the record's folder.
    - ``where``: the rows it is computed from: a column's required value, as text.
    - ``column``: the column read.
    - ``statistic``: a key of ``STATISTICS``, over those rows, or of ``TWO_GROUP_STATISTICS``,
      of those rows against the ``versus`` rows.
    - ``number_format``: how it is written (``".3f"``, ``".0f"``).
    - ``versus``: a two-group statistic's second group, as ``where``; None for the others.
    """

    name: str
    file: str = SELECTED_FILE
    where: Mapping[str, str] = field(default_factory=dict)
    column: str = "balanced_accuracy"
    statistic: str = "mean"
    number_format: str = ".3f"
    versus: Mapping[str, str] | None = None


def read_rows(path: str | os.PathLike[str]) -> list[dict[str, str]]:
    """Return a record's CSV as text rows by column."""
    with open(path, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def compute_number(folder: str | os.PathLike[str], number: NamedNumber) -> float:
    """Return ``number`` from its CSV in the record's ``folder``.

    Raise ``ValueError`` when the CSV is missing, no row matches (of either group), a column is
    missing, a value isn't finite, the statistic is unknown, needs more rows or doesn't fit
    ``versus``: a paper's number must come from data, or not be written at all.
    """
    two_groups = number.statistic in TWO_GROUP_STATISTICS
    if not two_groups and number.statistic not in STATISTICS:
        raise ValueError(
            f"{number.name}: unknown statistic {number.statistic!r}; use one of "
            f"{', '.join([*STATISTICS, *TWO_GROUP_STATISTICS])}"
        )
    if two_groups != (number.versus is not None):
        raise ValueError(
            f"{number.name}: {number.statistic} "
            + ("compares two groups; name the second in versus" if two_groups else "has no versus")
        )
    path = Path(folder) / number.file
    if not path.is_file():
        raise ValueError(
            f"{number.name}: {path} is missing. Git doesn't keep curves.csv; rerun the record's "
            "command at its commit to regenerate it"
        )
    rows = read_rows(path)
    first = _values(number, rows, number.where)
    if not two_groups:
        return STATISTICS[number.statistic](first)
    return TWO_GROUP_STATISTICS[number.statistic](first, _values(number, rows, number.versus))


def _values(
    number: NamedNumber, rows: Sequence[Mapping[str, str]], where: Mapping[str, str]
) -> np.ndarray:
    """Return ``number.column`` of the ``rows`` that match ``where``; raise ``ValueError`` when a
    column is missing, no row matches or a value isn't finite."""
    for column in (number.column, *where):
        if rows and column not in rows[0]:
            raise ValueError(f"{number.name}: {number.file} has no column {column!r}")
    found = [row for row in rows if all(row[column] == text for column, text in where.items())]
    if not found:
        raise ValueError(f"{number.name}: no row of {number.file} has {dict(where)}")
    values = np.array([float(row[number.column]) for row in found])
    if not np.isfinite(values).all():
        raise ValueError(f"{number.name}: {number.column} has a value that isn't finite")
    return values


def write_numbers(
    path: str | os.PathLike[str],
    folder: str | os.PathLike[str],
    numbers: Sequence[NamedNumber],
) -> None:
    """Write each number as a ``\\newcommand`` line in the ``.tex`` file at ``path``.

    Nothing is written when any number can't be computed. Raise ``ValueError`` for a name LaTeX
    can't use or one given twice.
    """
    names = [number.name for number in numbers]
    for name in names:
        if not _COMMAND_NAME.fullmatch(name):
            raise ValueError(f"LaTeX command names have letters only; got {name!r}")
    twice = sorted({name for name in names if names.count(name) > 1})
    if twice:
        raise ValueError(f"The numbers {twice} are named twice")
    lines = [
        "% Generated from the experiment records; don't edit by hand.",
        *(
            f"\\newcommand{{\\{number.name}}}"
            f"{{{format(compute_number(folder, number), number.number_format)}}}"
            for number in numbers
        ),
    ]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
