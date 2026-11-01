"""Render palette comparisons and measure current UI spacing without changing the app."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QEvent, QPoint
from PySide6.QtGui import QFontMetricsF
from PySide6.QtWidgets import QApplication, QLabel

from fnirs_analyses.app.main import MainWindow
from fnirs_analyses.app.theme import CHANNEL_COLORS, DATA_COLORS, TOKENS
from fnirs_analyses.app.views.pairs import PairSelection, select
from fnirs_analyses.core.channels import pairs as channel_pairs
from fnirs_analyses.session.runner import SessionRunner
from tools.diagnostics.render_review import render_review


def review_layout(app: QApplication, window: MainWindow, runner: SessionRunner, OUT: Path) -> None:
    """Write layout measurements and the palette comparison for the open review window."""

    def bounds(widget):
        point = widget.mapTo(window, QPoint(0, 0))
        return {"x": point.x(), "y": point.y(), "width": widget.width(), "height": widget.height()}

    measurements = {}
    window.show_tab("Classify")
    app.processEvents()
    classified = window.tabs.currentWidget()
    measurements["classify"] = {"now": bounds(classified.now), "checks": bounds(classified.checks)}
    window.show_tab("Signals")
    app.processEvents()
    signals = window.tabs.currentWidget()
    for width, height in [(1440, 960), (1280, 800), (1024, 768), (1920, 1080)]:
        window.resize(width, height)
        for _ in range(3):
            app.processEvents()
        headings = {
            w.text(): bounds(w)
            for w in signals.sidebar.findChildren(QLabel)
            if w.text() in {"SIGNAL", "SHOW", "PAIRS"}
        }
        count = bounds(signals.sidebar.count)
        legend_entries = []
        for i in range(signals.plots.legend.layout().count()):
            entry = signals.plots.legend.layout().itemAt(i).widget()
            text = entry.layout().itemAt(1).widget()
            item = bounds(entry)
            item["label"] = text.text()
            item["text_x"] = bounds(text)["x"]
            item["ink_width"] = QFontMetricsF(text.font()).horizontalAdvance(text.text())
            legend_entries.append(item)
        measurements[str(width)] = {
            "requested": [width, height],
            "actual": [window.width(), window.height()],
            "minimum_hint": [window.minimumSizeHint().width(), window.minimumSizeHint().height()],
            "sidebar_minimum": [
                signals.sidebar.minimumSizeHint().width(),
                signals.sidebar.minimumSizeHint().height(),
            ],
            "header_minimum": [
                window.header.minimumSizeHint().width(),
                window.header.minimumSizeHint().height(),
            ],
            "headings": headings,
            "pair_count": count,
            "filter": bounds(signals.sidebar.pairs.filter),
            "pair_list": bounds(signals.sidebar.pairs.list),
            "measure_checks": {k: bounds(v) for k, v in signals.sidebar.measures.items()},
            "plots": [bounds(p) for p in signals.plots.panels],
            "x_label": bounds(signals.plots._x_label),
            "message_bar": bounds(window.message_bar),
            "legend": legend_entries,
            "stacked": signals.row.stacked,
        }
        window.grab().save(str(OUT / f"spacing-{width}.png"))
    (OUT / "measurements.json").write_text(json.dumps(measurements, indent=2), encoding="utf-8")

    window.resize(1440, 960)
    app.processEvents()
    window._pairs.set(select(PairSelection(), channel_pairs(runner.latest.source.channels)[:8]))
    for _ in range(3):
        app.processEvents()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
    window.grab().save(str(OUT / "signals-eight-channels.png"))
    view = signals.plots.view.panels[0]
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(
        2, 1, figsize=(13, 8), sharex=True, sharey=True, facecolor=TOKENS.bg_page
    )
    for ax, title, palette in zip(
        axes,
        ["Previous channel palette", "Revised channel palette"],
        [DATA_COLORS, CHANNEL_COLORS],
        strict=True,
    ):
        ax.set_facecolor(TOKENS.bg_card)
        for band in view.bands:
            ax.axvspan(band.start, band.end, color=TOKENS.plot_band, zorder=0)
        for curve, color in zip(view.curves, palette, strict=False):
            ax.plot(curve.x, curve.y, color=color, lw=1.8, label=curve.label)
        ax.set_title(title, loc="left", color=TOKENS.text, pad=32, fontsize=13)
        ax.legend(
            ncol=8,
            loc="lower left",
            bbox_to_anchor=(0, 1.01),
            frameon=False,
            labelcolor=TOKENS.text_secondary,
            fontsize=8,
            handlelength=1.6,
            columnspacing=1.2,
        )
        ax.tick_params(colors=TOKENS.text_muted, labelsize=9)
        ax.grid(axis="y", color=TOKENS.plot_grid, lw=0.6)
        for spine in ax.spines.values():
            spine.set_color(TOKENS.border)
        ax.set_ylabel("HbO (microM)", color=TOKENS.text_secondary)
    axes[-1].set_xlabel("Seconds since first sample", color=TOKENS.text_secondary)
    fig.subplots_adjust(hspace=0.47, top=0.88, bottom=0.08, left=0.07, right=0.99)
    fig.savefig(OUT / "channel-comparison.png", dpi=150, facecolor=fig.get_facecolor())
    plt.close(fig)
    print(json.dumps(measurements, indent=2))


def main() -> int:
    """Render the current layout and palette into the diagnostic output folder."""
    root = Path(__file__).resolve().parents[2]
    output = root / "outputs/diagnostics/colour-spacing-review"
    output.mkdir(parents=True, exist_ok=True)
    baseline = root / "outputs/theme-review/scale-1/signals.png"
    if baseline.exists() and not (output / "before-signals.png").exists():
        shutil.copyfile(baseline, output / "before-signals.png")
    return render_review(output, after_tabs=review_layout)


if __name__ == "__main__":
    raise SystemExit(main())
