"""Views of the shared widgets: status lines, tiles, definition lists and tables."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Status(StrEnum):
    """A state shown with a status icon and words, never by color alone."""

    GOOD = "good"
    WARNING = "warning"
    BAD = "bad"


@dataclass(frozen=True, slots=True)
class StatusLineView:
    """An icon (none when ``status`` is None), a muted label and a value.

    ``mono`` is a leading part of the value in the mono font, e.g. a channel name: the line shows
    ``mono`` then ``value``.
    """

    status: Status | None
    label: str
    value: str
    mono: str = ""


@dataclass(frozen=True, slots=True)
class TileView:
    """A big number with a muted suffix (``"chance 0.50"``), a caption and a muted sub-caption."""

    number: str
    suffix: str
    caption: str
    sub_caption: str
    status: Status | None = None


@dataclass(frozen=True, slots=True)
class Definition:
    """A row of a definition list: a muted term, the text, and a muted note after it."""

    term: str
    text: str
    note: str = ""


class Align(StrEnum):
    """How a table cell aligns its text: numbers right, words left."""

    LEFT = "left"
    RIGHT = "right"


@dataclass(frozen=True, slots=True)
class TableCell:
    """A table cell's text; ``muted_prefix`` is drawn muted before it (``"2 ·"``), and a
    ``swatch`` color as a small square before that (``""`` for none)."""

    text: str
    align: Align = Align.LEFT
    bold: bool = False
    mono: bool = False
    muted_prefix: str = ""
    swatch: str = ""
    status: Status | None = None


@dataclass(frozen=True, slots=True)
class TableRow:
    """A row of cells; a highlighted row has a lighter background."""

    cells: tuple[TableCell, ...]
    highlighted: bool = False


@dataclass(frozen=True, slots=True)
class TableView:
    """Column headers, rows and a muted footer line (``""`` for none)."""

    columns: tuple[TableCell, ...]
    rows: tuple[TableRow, ...]
    footer: str = ""


@dataclass(frozen=True, slots=True)
class LegendItem:
    """A legend entry: ``kind`` is ``"swatch"`` (a square), ``"bar"`` (a thin bar) or
    ``"gradient"`` (a bar through ``colors``, spread evenly from left to right)."""

    kind: str
    colors: tuple[str, ...]
    text: str
