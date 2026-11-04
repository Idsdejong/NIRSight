"""The Pipeline tab's frequency response: the gain of each filter stage of the draft and of its
whole chain, against the view preset's chain when they differ, and what each costs in time (the
group delay)."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from fnirs_analyses.app.theme import DATA_COLORS, TOKENS
from fnirs_analyses.app.views.common import Align, LegendItem, TableCell, TableRow, TableView
from fnirs_analyses.app.views.formatting import seconds
from fnirs_analyses.app.views.pipeline.draft import PresetDraft
from fnirs_analyses.app.views.plot import Curve, PlotView
from fnirs_analyses.session.presets import (
    DELAY_REFERENCE_HZ,
    HAEMODYNAMIC_BAND_HZ,
    DelaySummary,
    PipelineContext,
    Preset,
    PresetDelays,
    chain_gain,
    preset_delays,
    stage_gains,
)
from fnirs_analyses.session.snapshot import Snapshot

LOWEST_HZ = 0.001
N_FREQUENCIES = 400
CHAIN_WIDTH_PX = 3.0


@dataclass(frozen=True, slots=True, eq=False)
class FrequencyResponseView:
    """The plot, the legends of its stages and its chains, a muted line per stage without a
    response, the context and the table of group delays."""

    plot: PlotView
    legend: tuple[LegendItem, ...]
    chain_legend: tuple[LegendItem, ...]
    notes: tuple[str, ...]
    context: str
    delays: TableView


def frequency_response_view(snapshot: Snapshot, draft: PresetDraft) -> FrequencyResponseView:
    """Return the frequency response of ``draft`` at the source's rate, up to Nyquist; the same
    object for the same presets and rates."""
    return _response_view(
        draft.preset,
        snapshot.settings.view_preset,
        snapshot.source.sfreq,
        snapshot.settings.processing_sample_rate_hz,
    )


@lru_cache(maxsize=16)
def _response_view(
    preset: Preset, view_preset: Preset, sfreq: float, processing_rate_hz: float | None
) -> FrequencyResponseView:
    context = PipelineContext((), sfreq, processing_sample_rate_hz=processing_rate_hz)
    nyquist = sfreq / 2
    freqs = _read_only(np.geomspace(LOWEST_HZ, nyquist, N_FREQUENCIES))
    gains = stage_gains(preset, context, freqs)
    curves, legend, chain_legend, notes = [], [], [], []
    for slot, stage in enumerate(gains):
        name = f"{stage.index + 1}. {stage.label}"
        if stage.gain is None:
            notes.append(f"{name}: {stage.reason}")
            continue
        color = DATA_COLORS[slot % len(DATA_COLORS)]
        curves.append(Curve(name, color, freqs, _read_only(np.abs(stage.gain))))
        legend.append(LegendItem("bar", (color,), name))
    chain = np.abs(chain_gain(gains, freqs))
    curves.append(
        Curve("This preset", TOKENS.text, freqs, _read_only(chain), width_px=CHAIN_WIDTH_PX)
    )
    chain_legend.append(LegendItem("bar", (TOKENS.text,), "This preset, all stages"))
    if view_preset != preset:
        compared = np.abs(chain_gain(stage_gains(view_preset, context, freqs), freqs))
        label = f"View preset {view_preset.name}, all stages (dashed)"
        curves.append(Curve(label, TOKENS.text_muted, freqs, _read_only(compared), dashed=True))
        chain_legend.append(LegendItem("bar", (TOKENS.text_muted,), label))
    plot = PlotView(
        title="Gain",
        unit="against frequency (Hz, log scale)",
        curves=tuple(curves),
        bands=(),
        marks=(),
        x_range=(LOWEST_HZ, nyquist),
        zero_line=True,
        show_x_axis=True,
        log_x=True,
    )
    rate = sfreq if processing_rate_hz is None else processing_rate_hz
    context_line = f"input at {sfreq:.2f} Hz"
    if rate != sfreq:
        context_line += f" · per-sample filters at {rate:g} Hz"
    return FrequencyResponseView(
        plot,
        tuple(legend),
        tuple(chain_legend),
        tuple(notes),
        context_line,
        _delay_table(preset_delays(preset, context)),
    )


def _delay_table(delays: PresetDelays) -> TableView:
    low, high = HAEMODYNAMIC_BAND_HZ
    columns = (
        TableCell("Group delay"),
        TableCell(f"At {DELAY_REFERENCE_HZ:g} Hz", Align.RIGHT),
        TableCell(f"{low:g}–{high:g} Hz", Align.RIGHT),
    )
    rows = [_delay_row(f"{stage.index + 1}. {stage.label}", stage.delay) for stage in delays.stages]
    rows.append(_delay_row("This preset", delays.chain, bold=True))
    footer = ""
    if delays.unknown:
        names = ", ".join(f"{stage.index + 1}. {stage.label}" for stage in delays.unknown)
        known = seconds(delays.known_stages.at_reference_seconds)
        footer = (
            f"{names}: no response, so its delay is unknown, and with it the preset's; the other "
            f"stages add up to {known} at {DELAY_REFERENCE_HZ:g} Hz"
        )
    return TableView(columns, tuple(rows), footer)


def _delay_row(name: str, delay: DelaySummary, *, bold: bool = False) -> TableRow:
    return TableRow(
        (
            TableCell(name, bold=bold),
            TableCell(seconds(delay.at_reference_seconds), Align.RIGHT, bold=bold),
            TableCell(_delay_range(delay), Align.RIGHT, bold=bold),
        )
    )


def _delay_range(delay: DelaySummary) -> str:
    low, high = seconds(delay.band_low_seconds), seconds(delay.band_high_seconds)
    return low if low == high else f"{low} to {high}"


def _read_only(array: np.ndarray) -> np.ndarray:
    array.flags.writeable = False
    return array
