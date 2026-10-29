"""Quality presentation covers frozen, pending and unavailable flags."""

from __future__ import annotations

from dataclasses import replace

import numpy as np

from fnirs_analyses.app.views.common import Status
from fnirs_analyses.app.views.pairs import PairSelection, select
from fnirs_analyses.app.views.quality import quality_view
from fnirs_analyses.session.snapshot import BaselineQuality, Flag, QualityMetrics
from tests.fnirs_analyses import helpers


def test_frozen_sort_nan_thresholds_counts_and_wavelengths() -> None:
    recording = helpers.as_recording(helpers.synthetic_recording(n_pairs=3))
    snapshot = helpers.session_at(recording, 60)
    metrics = QualityMetrics(
        ("S1_D1", "S2_D2", "S3_D3"),
        (730, 880),
        80,
        np.ones((3, 2)),
        np.array([0.9, np.nan, 0.69]),
        np.ones((3, 2)) * 20,
    )
    baseline = BaselineQuality(
        snapshot.baseline.window,
        metrics,
        snapshot.settings.thresholds,
        (Flag.GOOD, Flag.BAD, Flag.CHECK),
    )
    snapshot = replace(snapshot, quality=replace(snapshot.quality, baseline=baseline, now=metrics))
    view = quality_view(snapshot, select(PairSelection(), ("S3_D3",)))
    assert view.row_pairs == ("S2_D2", "S3_D3", "S1_D1")
    assert [tile.number for tile in view.counts] == ["1", "1", "1"]
    assert [tile.status for tile in view.counts] == [Status.GOOD, Status.WARNING, Status.BAD]
    assert view.table.rows[0].cells[2].text == "–"
    assert view.table.rows[1].cells[0].swatch
    assert view.table.rows[1].cells[1].status == Status.WARNING
    assert view.table.rows[1].cells[2].text == "0.69"
    headers = [cell.text for cell in view.table.columns]
    assert "CV %\n730 nm" in headers and "Cardiac %\n880 nm" in headers
    assert view.sidebar.thresholds[0].text == "0.80"
    assert "80 samples" in view.context


def test_pending_lists_all_channels_and_now_sort() -> None:
    recording = helpers.as_recording(helpers.synthetic_recording(n_pairs=3))
    snapshot = helpers.session_at(recording, 5)
    view = quality_view(snapshot, PairSelection())
    assert view.counts is None
    assert "flags pending until the baseline ends" in view.context
    assert len(view.table.rows) == 3
    assert all(row.cells[1].text == "pending" for row in view.table.rows)


def test_unavailable_keeps_channel_list() -> None:
    recording = helpers.as_recording(helpers.synthetic_recording())
    snapshot = helpers.session_at(recording, 5)
    snapshot = replace(
        snapshot, quality=replace(snapshot.quality, baseline=None, now=None, unavailable="Too slow")
    )
    view = quality_view(snapshot, PairSelection())
    assert view.context == "Quality unavailable: Too slow"
    assert view.counts is None and len(view.table.rows) == 4


def test_pending_sort_ties_and_frozen_thresholds() -> None:
    recording = helpers.as_recording(helpers.synthetic_recording(n_pairs=3))
    snapshot = helpers.session_at(recording, 60)
    metrics = replace(snapshot.quality.now, sci=np.array([0.8, np.nan, 0.8]))
    pending = replace(snapshot, quality=replace(snapshot.quality, baseline=None, now=metrics))
    assert quality_view(pending, PairSelection()).row_pairs == ("S2_D2", "S1_D1", "S3_D3")
    changed = replace(
        snapshot,
        settings=replace(
            snapshot.settings, thresholds=replace(snapshot.settings.thresholds, sci_good=0.95)
        ),
    )
    assert quality_view(changed, PairSelection()).sidebar.thresholds[0].text == "0.80"
