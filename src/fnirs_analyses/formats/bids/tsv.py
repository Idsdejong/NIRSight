"""BIDS TSV files: tab-separated, a header row, UTF-8, ``n/a`` for a missing value."""

from __future__ import annotations

import csv
from collections.abc import Mapping, Sequence
from pathlib import Path

MISSING = "n/a"


def read_tsv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    """Return a TSV file's columns and its rows as dicts by column name."""
    with path.open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file, delimiter="\t")
        rows = list(reader)
        return list(reader.fieldnames or []), rows


def write_tsv(path: Path, columns: Sequence[str], rows: Sequence[Mapping[str, object]]) -> None:
    """Write ``rows`` under ``columns``; a column a row lacks is ``n/a``. Replaces the file."""
    lines = ["\t".join(columns)]
    lines += ["\t".join(str(row.get(column, MISSING)) for column in columns) for row in rows]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
