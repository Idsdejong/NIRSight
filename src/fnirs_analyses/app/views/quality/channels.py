"""Quality channel table. Add a QualityColumn to COLUMNS to expose another metric."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, replace

from fnirs_analyses.app.views.common import Align, Status, TableCell, TableRow, TableView
from fnirs_analyses.app.views.formatting import number
from fnirs_analyses.app.views.pairs import PairSelection, pair_color
from fnirs_analyses.core.channels import pairs, wavelengths
from fnirs_analyses.session.snapshot import BaselineQuality, Flag, QualityMetrics, Snapshot

FLAG_STATUS = {Flag.GOOD: Status.GOOD, Flag.CHECK: Status.WARNING, Flag.BAD: Status.BAD}
Cell = Callable[[int, BaselineQuality | None, QualityMetrics | None, int | None], TableCell]


@dataclass(frozen=True, slots=True)
class QualityColumn:
    """A table column, expanded once per wavelength when ``per_wavelength`` is set."""

    header: str
    cell: Cell
    per_wavelength: bool = False


def _flag(
    index: int, baseline: BaselineQuality | None, now: QualityMetrics | None, wavelength: int | None
) -> TableCell:
    if baseline is None:
        return TableCell("pending")
    flag = baseline.flags[index]
    return TableCell(flag.value, status=FLAG_STATUS[flag])


def _metric(name: str, spec: str, *, current: bool = False) -> Cell:
    def cell(
        index: int,
        baseline: BaselineQuality | None,
        now: QualityMetrics | None,
        wavelength: int | None,
    ) -> TableCell:
        metrics = now if current else None if baseline is None else baseline.metrics
        value = None if metrics is None else getattr(metrics, name)[index]
        if value is not None and wavelength is not None:
            value = value[wavelength]
        return TableCell(number(value, spec), Align.RIGHT, mono=True)

    return cell


COLUMNS = (
    QualityColumn("Channel", lambda index, baseline, now, wavelength: TableCell("", mono=True)),
    QualityColumn("Flag", _flag),
    QualityColumn("SCI\nbaseline", _metric("sci", ".2f")),
    QualityColumn("CV %", _metric("cv_percent", ".1f"), True),
    QualityColumn("Cardiac %", _metric("cardiac_percent", ".1f"), True),
    QualityColumn("SCI now\nlast 60 s", _metric("sci", ".2f", current=True)),
)


def channels_table(
    snapshot: Snapshot, selection: PairSelection
) -> tuple[TableView, tuple[str, ...]]:
    """Return every pair, sorted by SCI with NaN first and stream-order ties."""
    baseline, now = snapshot.quality.baseline, snapshot.quality.now
    metrics = baseline.metrics if baseline is not None else now
    names = tuple(pairs(snapshot.source.channels)) if metrics is None else metrics.pairs
    wave = (
        tuple(wavelengths(snapshot.source.channels)) if metrics is None else metrics.wavelengths_nm
    )
    columns = []
    headers = []
    for column in COLUMNS:
        indices = range(len(wave)) if column.per_wavelength else (None,)
        for wavelength in indices:
            text = column.header
            if wavelength is not None:
                text += f"\n{wave[wavelength]:g} nm"
            headers.append(TableCell(text, Align.RIGHT if len(headers) >= 2 else Align.LEFT))
            columns.append((column, wavelength))
    order = list(range(len(names)))
    if metrics is not None:
        order.sort(
            key=lambda index: (
                math.isfinite(metrics.sci[index]),
                metrics.sci[index] if math.isfinite(metrics.sci[index]) else 0,
            )
        )
    rows = []
    for index in order:
        cells = [column.cell(index, baseline, now, wavelength) for column, wavelength in columns]
        cells[0] = replace(
            cells[0], text=names[index], swatch=pair_color(selection, names[index]) or ""
        )
        rows.append(TableRow(tuple(cells)))
    return TableView(tuple(headers), tuple(rows)), tuple(names[index] for index in order)
