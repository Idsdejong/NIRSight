"""The class strip of the last 2 minutes: the cells as data, and their geometry as a pure function.

``strip_view`` turns the predictions into rows of cells, one per prediction; a cell spans
``[end − step, end)``. With scores, the expected class per prediction is the ground truth. Without,
the strip shows what each prediction is about: the Time row gives every second its own hue, and
the Refers-to row colors each prediction by the moment it describes, ``end − D``, so it is the
Time row shifted by the label delay.

``strip_geometry`` places the cells, the trigger ticks, the axis and the "now" line in a given
width, with a text-width function from the widget, so the widget only paints. Rows are generic: a
row is a label, a height and cells, so a new row needs no geometry change.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum

import numpy as np

from fnirs_analyses.app.theme import TOKENS, mix, time_color
from fnirs_analyses.app.views.colors import differs_color
from fnirs_analyses.app.views.formatting import probability, trigger_text
from fnirs_analyses.core.protocol import Protocol
from fnirs_analyses.session.snapshot import (
    NO_CLASS,
    UNCERTAIN_PROBABILITY,
    ModelStatus,
    Snapshot,
)

STRIP_SECONDS = 120.0
AXIS_STEP_SECONDS = 20.0
CLASS_ROW_PX = 26
THIN_ROW_PX = 6
TIME_ROW_PX = 10
TIME_LEGEND_STOPS = 12  # colors in the legend's time gradient, over one cycle

LABEL_COLUMN_PX = 96  # the cells start here
LABEL_GAP_PX = 10  # between a row label's right edge and the cells
RIGHT_MARGIN_PX = 24  # after the cells, for the "now" label
CELL_GAP_PX = 1
MIN_CELL_FOR_GAP_PX = 3  # narrower cells are drawn without a gap
ROW_GAP_PX = 6
TICKS_HEIGHT_PX = 18
TICK_TOP_PX = 3
TICK_BOTTOM_PX = 17
TICK_LABEL_OFFSET_PX = 4
LABEL_HEIGHT_PX = 16  # a row label's box, centred on its row, so thin rows have room for text
FIRST_ROW_PX = 22
NOW_OVERHANG_PX = 4  # the "now" line reaches this far below the last row
AXIS_OFFSET_PX = 8  # from the last row to the axis labels
AXIS_HEIGHT_PX = 16
BOTTOM_MARGIN_PX = 4


@dataclass(frozen=True, slots=True)
class StripCell:
    """A cell for the prediction ending at ``end_seconds``; it spans ``[end − step, end)``."""

    end_seconds: float
    color: str


@dataclass(frozen=True, slots=True)
class StripRow:
    """A row of the strip: its label, height in px and cells in time order."""

    label: str
    height_px: int
    cells: tuple[StripCell, ...]


@dataclass(frozen=True, slots=True)
class StripTick:
    """A trigger onset: its time in session s and its label (``"7 · name"``)."""

    time_seconds: float
    label: str


@dataclass(frozen=True, slots=True)
class LegendItem:
    """A legend entry: ``kind`` is ``"swatch"`` (a square), ``"bar"`` (a thin bar) or
    ``"gradient"`` (a bar through ``colors``, spread evenly from left to right)."""

    kind: str
    colors: tuple[str, ...]
    text: str


@dataclass(frozen=True, slots=True)
class StripView:
    """The strip card.

    - ``start_seconds``, ``end_seconds``: the window; the end is the newest sample.
    - ``ticks_note``: shown in place of the ticks (``"no marker stream"``), or ``""``.
    - ``axis``: the times of the axis labels, multiples of 20 s inside the window.
    - ``summary``: ``"Prediction changed 6 times · differs from expected in 35 of 120 s"``, or
      without scores ``"Prediction changed 6 times · mean P 0.93 · uncertain 4 of 120 s"``.
    """

    title: str
    subtitle: str
    legend: tuple[LegendItem, ...]
    start_seconds: float
    end_seconds: float
    step_seconds: float
    ticks: tuple[StripTick, ...]
    ticks_note: str
    rows: tuple[StripRow, ...]
    axis: tuple[float, ...]
    now_label: str
    summary: str
    note: str


def strip_view(snapshot: Snapshot, model: ModelStatus, colors: tuple[str, ...]) -> StripView:
    """Return the strip of the last ``STRIP_SECONDS`` for ``model``; ``colors`` per class.

    With scores the rows are Predicted, Differs and Expected; without, Time, Predicted, Confidence
    and Refers to.
    """
    end = snapshot.stream.newest_time or 0.0
    start = end - STRIP_SECONDS
    window = model.bundle.window
    step, delay = window.step_seconds, window.delay_seconds
    protocol = snapshot.settings.protocol
    predictions = model.predictions
    first = int(np.searchsorted(predictions.ends, start, side="right"))
    ends = predictions.ends[first:]
    predicted = predictions.predicted[first:]
    predicted_row = StripRow("Predicted", CLASS_ROW_PX, _cells(ends, _colors_of(predicted, colors)))
    names = model.bundle.classes.names
    legend = [
        LegendItem("swatch", (color,), name) for name, color in zip(names, colors, strict=True)
    ]
    changes = int(np.count_nonzero(predicted[1:] != predicted[:-1]))
    summary = f"Prediction changed {changes} time{'' if changes == 1 else 's'}"
    if model.scores is not None:
        expected = model.scores.seconds.expected[first : len(predictions)]
        scored_rows, differ_legend, differs = _scored_rows(ends, predicted, expected, colors)
        rows = [predicted_row, *scored_rows]
        legend.append(differ_legend)
        scored = np.count_nonzero(expected != NO_CLASS)
        summary += f" · differs from expected in {differs * step:g} of {scored * step:g} s"
        note = f"Expected switches {delay:g} s after each trigger (the label delay)"
    else:
        chosen = predictions.probabilities[first:][np.arange(len(predicted)), predicted]
        time_row = StripRow("Time", TIME_ROW_PX, _time_cells(model, start, end))
        rows = [time_row, predicted_row, *_unscored_rows(ends, chosen, len(names), delay)]
        legend += _unscored_legend()
        uncertain = int(np.count_nonzero(chosen < UNCERTAIN_PROBABILITY))
        mean = float(chosen.mean()) if len(chosen) else None
        summary += (
            f" · mean {probability(mean)} · uncertain {uncertain * step:g} of "
            f"{len(chosen) * step:g} s"
        )
        note = (
            f"Refers to: each prediction describes the moment {delay:g} s before it "
            "(the label delay)"
        )
    ticks = tuple(
        StripTick(trigger.time, trigger_text(trigger.value, protocol))
        for trigger in snapshot.triggers
        if start <= trigger.time <= end
    )
    no_markers = snapshot.source.marker_source is None and not ticks
    return StripView(
        title="Last 2 minutes",
        subtitle=_subtitle(window.step_seconds, protocol),
        legend=tuple(legend),
        start_seconds=start,
        end_seconds=end,
        step_seconds=window.step_seconds,
        ticks=ticks,
        ticks_note="no marker stream" if no_markers else "",
        rows=tuple(rows),
        axis=_axis(start, end),
        now_label=f"now {end:.0f} s",
        summary=summary,
        note=note,
    )


def _scored_rows(
    ends: np.ndarray, predicted: np.ndarray, expected: np.ndarray, colors: tuple[str, ...]
) -> tuple[list[StripRow], LegendItem, int]:
    """Return the Differs and Expected rows, the legend entry for "differs" and the number of
    ends where the prediction differs from the expected class."""
    differs = differs_color(colors)
    scored = expected != NO_CLASS
    differ = scored & (expected != predicted)
    rows = [
        StripRow("Differs", THIN_ROW_PX, _cells(ends, [differs] * len(ends), differ)),
        StripRow("Expected", CLASS_ROW_PX, _cells(ends, _colors_of(expected, colors), scored)),
    ]
    return rows, LegendItem("bar", (differs,), "differs from expected"), int(differ.sum())


def _unscored_rows(
    ends: np.ndarray, chosen: np.ndarray, n_classes: int, delay_seconds: float
) -> list[StripRow]:
    """Return the Confidence row (P(predicted), shaded from chance to 1.00) and the Refers-to row
    (the hue of ``end − D``)."""
    chance = 1.0 / n_classes
    shades = [
        mix(TOKENS.bg_track, TOKENS.text_secondary, (p - chance) / (1.0 - chance)) for p in chosen
    ]
    refers_to = [time_color(float(end) - delay_seconds) for end in ends]
    return [
        StripRow("Confidence", THIN_ROW_PX, _cells(ends, shades)),
        StripRow("Refers to", CLASS_ROW_PX, _cells(ends, refers_to)),
    ]


def _unscored_legend() -> list[LegendItem]:
    cycle = tuple(
        time_color(index * STRIP_SECONDS / TIME_LEGEND_STOPS, STRIP_SECONDS)
        for index in range(TIME_LEGEND_STOPS + 1)
    )
    confidence = (TOKENS.bg_track, TOKENS.text_secondary)
    return [
        LegendItem("gradient", confidence, "confidence, chance → P 1.00"),
        LegendItem("gradient", cycle, "time"),
    ]


def _time_cells(model: ModelStatus, start: float, end: float) -> tuple[StripCell, ...]:
    """Return a cell per grid end in ``(start, end]``, in the hue of its own second.

    The grid is the model's, ``first end + k · step``, also before the first prediction; whole
    steps while the first end is unknown. No cell starts before the session.
    """
    step = model.bundle.window.step_seconds
    anchor = model.first_end_seconds or 0.0
    k = np.arange(math.floor((start - anchor) / step), math.floor((end - anchor) / step) + 1)
    times = anchor + k * step
    times = times[(times > start) & (times <= end) & (times >= step)]
    return tuple(StripCell(float(time), time_color(float(time))) for time in times)


def _subtitle(step_seconds: float, protocol: Protocol | None) -> str:
    cell = "second" if step_seconds == 1 else f"{step_seconds:g} s"
    names_from = "" if protocol is None else f" · names from protocol {protocol.name}"
    return f"· one cell per {cell}{names_from}"


def _cells(
    ends: np.ndarray, colors: Sequence[str], shown: np.ndarray | None = None
) -> tuple[StripCell, ...]:
    """Return a cell per shown end (every end when ``shown`` is None), in that end's color."""
    if shown is None:
        shown = np.ones(len(ends), dtype=bool)
    return tuple(
        StripCell(float(end), color)
        for end, color, show in zip(ends, colors, shown, strict=True)
        if show
    )


def _colors_of(classes: np.ndarray, colors: tuple[str, ...]) -> list[str]:
    """Return the color of each class index; ``""`` for ``NO_CLASS``."""
    return [colors[int(index)] if index != NO_CLASS else "" for index in classes]


def _axis(start: float, end: float) -> tuple[float, ...]:
    first = max(math.floor(start / AXIS_STEP_SECONDS) + 1, 0)
    times = (k * AXIS_STEP_SECONDS for k in range(first, math.ceil(end / AXIS_STEP_SECONDS)))
    return tuple(time for time in times if start < time < end)


# geometry


@dataclass(frozen=True, slots=True)
class Rect:
    """A rectangle in px from the widget's top left."""

    x: float
    y: float
    width: float
    height: float


class TextRole(StrEnum):
    """What a text is, which sets its color and alignment in the widget."""

    LABEL = "label"  # a row label: muted, right-aligned
    TICK = "tick"  # a trigger label: secondary, left-aligned
    NOTE = "note"  # in place of the ticks: muted, left-aligned
    AXIS = "axis"  # muted, centred
    NOW = "now"  # primary, right-aligned


@dataclass(frozen=True, slots=True)
class TextBox:
    """A text in a box, vertically centred."""

    rect: Rect
    text: str
    role: TextRole


@dataclass(frozen=True, slots=True)
class StripGeometry:
    """Where everything goes in a strip of ``width`` px.

    - ``tracks``: the empty track of each row, in view order.
    - ``cells``: rectangles and colors, clipped to the track.
    - ``tick_lines``, ``now_line``: vertical lines (``width`` 0).
    """

    width: float
    height: float
    tracks: tuple[Rect, ...]
    cells: tuple[tuple[Rect, str], ...]
    tick_lines: tuple[Rect, ...]
    now_line: Rect
    texts: tuple[TextBox, ...]


def strip_height(view: StripView) -> float:
    """Return the strip's height in px, the same at any width."""
    rows = sum(row.height_px for row in view.rows) + ROW_GAP_PX * max(len(view.rows) - 1, 0)
    return FIRST_ROW_PX + rows + AXIS_OFFSET_PX + AXIS_HEIGHT_PX + BOTTOM_MARGIN_PX


def strip_geometry(
    view: StripView, width_px: float, text_width: Callable[[str], float]
) -> StripGeometry:
    """Return the geometry of ``view`` in ``width_px``; ``text_width`` measures a label in px."""
    left = LABEL_COLUMN_PX
    right = max(width_px - RIGHT_MARGIN_PX, left + 1)
    span = view.end_seconds - view.start_seconds
    px_per_second = (right - left) / span if span > 0 else 0.0

    def x_of(time: float) -> float:
        return left + (time - view.start_seconds) * px_per_second

    texts = [TextBox(Rect(0, 0, left - LABEL_GAP_PX, TICKS_HEIGHT_PX), "Triggers", TextRole.LABEL)]
    tracks, cells = [], []
    y = FIRST_ROW_PX
    cell_px = view.step_seconds * px_per_second
    gap = CELL_GAP_PX if cell_px >= MIN_CELL_FOR_GAP_PX else 0
    for row in view.rows:
        tracks.append(Rect(left, y, right - left, row.height_px))
        label_y = y + (row.height_px - LABEL_HEIGHT_PX) / 2
        label_box = Rect(0, label_y, left - LABEL_GAP_PX, LABEL_HEIGHT_PX)
        texts.append(TextBox(label_box, row.label, TextRole.LABEL))
        for cell in row.cells:
            x = x_of(cell.end_seconds - view.step_seconds)
            width = cell_px - gap
            if x < left:
                width -= left - x
                x = left
            if width > 0:
                cells.append((Rect(x, y, width, row.height_px), cell.color))
        y += row.height_px + ROW_GAP_PX
    rows_bottom = y - ROW_GAP_PX if view.rows else FIRST_ROW_PX
    tick_lines, tick_texts = _ticks(view, x_of, width_px, text_width)
    if view.ticks_note and not view.ticks:
        note = Rect(left, 0, right - left, TICKS_HEIGHT_PX)
        tick_texts.append(TextBox(note, view.ticks_note, TextRole.NOTE))
    axis_y = rows_bottom + AXIS_OFFSET_PX
    now_width = text_width(view.now_label)
    now_box = Rect(right + TICK_LABEL_OFFSET_PX - now_width, axis_y, now_width, AXIS_HEIGHT_PX)
    texts += tick_texts
    texts += _axis_texts(view, x_of, axis_y, now_box.x, text_width)
    texts.append(TextBox(now_box, view.now_label, TextRole.NOW))
    now_line = Rect(right, TICKS_HEIGHT_PX, 0, rows_bottom + NOW_OVERHANG_PX - TICKS_HEIGHT_PX)
    return StripGeometry(
        width=width_px,
        height=strip_height(view),
        tracks=tuple(tracks),
        cells=tuple(cells),
        tick_lines=tuple(tick_lines),
        now_line=now_line,
        texts=tuple(texts),
    )


def _ticks(
    view: StripView,
    x_of: Callable[[float], float],
    width_px: float,
    text_width: Callable[[str], float],
) -> tuple[list[Rect], list[TextBox]]:
    """Return a line per tick and a label for each that fits before the next tick."""
    xs = [x_of(tick.time_seconds) for tick in view.ticks]
    lines = [Rect(x, TICK_TOP_PX, 0, TICK_BOTTOM_PX - TICK_TOP_PX) for x in xs]
    texts = []
    for index, (tick, x) in enumerate(zip(view.ticks, xs, strict=True)):
        limit = xs[index + 1] - TICK_LABEL_OFFSET_PX if index + 1 < len(xs) else width_px
        label_x = x + TICK_LABEL_OFFSET_PX
        width = text_width(tick.label)
        if label_x + width <= limit:
            texts.append(
                TextBox(Rect(label_x, 0, width, TICKS_HEIGHT_PX), tick.label, TextRole.TICK)
            )
    return lines, texts


def _axis_texts(
    view: StripView,
    x_of: Callable[[float], float],
    axis_y: float,
    now_left: float,
    text_width: Callable[[str], float],
) -> list[TextBox]:
    """Return the axis labels that clear the left edge and the "now" label."""
    texts = []
    for time in view.axis:
        label = f"{time:.0f}"
        width = text_width(label)
        x = x_of(time) - width / 2
        if x >= 0 and x + width + TICK_LABEL_OFFSET_PX <= now_left:
            texts.append(TextBox(Rect(x, axis_y, width, AXIS_HEIGHT_PX), label, TextRole.AXIS))
    return texts
