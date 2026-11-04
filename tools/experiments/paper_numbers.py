"""A paper's numbers, from a record's CSVs into ``\\newcommand`` lines of a ``.tex`` file.

The numbers are never copied by hand: each is named, says which rows of which CSV it comes from
and how it is computed, and writing fails when any of them can't come from the data.

To add a statistic: a function of the rows' values and an entry in ``STATISTICS``.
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
from tools.experiments.subject_statistics import summarize

_COMMAND_NAME = re.compile(r"[A-Za-z]+")

STATISTICS: dict[str, Callable[[np.ndarray], float]] = {
    "mean": lambda values: float(values.mean()),
    "sd": lambda values: summarize(values).sd,
    "median": lambda values: float(np.median(values)),
    "min": lambda values: float(values.min()),
    "max": lambda values: float(values.max()),
    "count": lambda values: float(len(values)),
    "ci_low": lambda values: summarize(values).ci_low,
    "ci_high": lambda values: summarize(values).ci_high,
}


@dataclass(frozen=True, slots=True)
class NamedNumber:
    """A number for a paper, computed from a record's CSV.

    - ``name``: the LaTeX command, letters only (``ldaMeanAccuracy`` gives ``\\ldaMeanAccuracy``).
    - ``file``: the CSV's name in the record's folder.
    - ``where``: the rows it is computed from: a column's required value, as text.
    - ``column``: the column read.
    - ``statistic``: a key of ``STATISTICS``, over those rows.
    - ``number_format``: how it is written (``".3f"``, ``".0f"``).
    """

    name: str
    file: str = SELECTED_FILE
    where: Mapping[str, str] = field(default_factory=dict)
    column: str = "balanced_accuracy"
    statistic: str = "mean"
    number_format: str = ".3f"


def read_rows(path: str | os.PathLike[str]) -> list[dict[str, str]]:
    """Return a record's CSV as text rows by column."""
    with open(path, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def compute_number(folder: str | os.PathLike[str], number: NamedNumber) -> float:
    """Return ``number`` from its CSV in the record's ``folder``.

    Raise ``ValueError`` when the CSV is missing, no row matches, a column is missing, a value
    isn't finite, the statistic is unknown or needs more rows: a paper's number must come from data,
    or not be written at all.
    """
    if number.statistic not in STATISTICS:
        raise ValueError(
            f"{number.name}: unknown statistic {number.statistic!r}; use one of "
            f"{', '.join(STATISTICS)}"
        )
    path = Path(folder) / number.file
    if not path.is_file():
        raise ValueError(
            f"{number.name}: {path} is missing. Git doesn't keep curves.csv; rerun the record's "
            "command at its commit to regenerate it"
        )
    rows = read_rows(path)
    for column in (number.column, *number.where):
        if rows and column not in rows[0]:
            raise ValueError(f"{number.name}: {number.file} has no column {column!r}")
    found = [
        row for row in rows if all(row[column] == text for column, text in number.where.items())
    ]
    if not found:
        raise ValueError(f"{number.name}: no row of {number.file} has {dict(number.where)}")
    values = np.array([float(row[number.column]) for row in found])
    if not np.isfinite(values).all():
        raise ValueError(f"{number.name}: {number.column} has a value that isn't finite")
    return STATISTICS[number.statistic](values)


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
