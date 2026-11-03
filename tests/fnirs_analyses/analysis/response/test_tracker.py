"""Tests for analysis/response/tracker.py: when it refits, the status it publishes, contrast
changes without a refit, and the worker thread."""

from __future__ import annotations

import numpy as np

from fnirs_analyses.analysis.response.design import condition_predictor
from fnirs_analyses.analysis.response.hrf import two_gamma
from fnirs_analyses.analysis.response.settings import ContrastPage, ResponseSettings
from fnirs_analyses.analysis.response.tracker import WAITING, ResponseTracker
from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.core.events import Marker, MarkerEntry, MarkerMap, Role, blocks
from tests.fnirs_analyses import helpers

SFREQ = 4.0
TIMES = np.arange(0, 200, 1 / SFREQ)
CHANNELS = describe_channels(["S1_D1 hbo", "S1_D1 hbr"])
MARKERS = tuple(
    marker
    for start in range(20, 190, 25)
    for marker in (Marker(float(start), "3"), Marker(float(start) + 10, "2"))
)
MARKER_MAP = MarkerMap((MarkerEntry("2", "rest", Role.REST), MarkerEntry("3", "task", Role.TASK)))


def signal(rng: np.random.Generator) -> np.ndarray:
    """Return HbO following the task predictor at 1 µM and HbR mirroring it at a third, with
    noise."""
    task = [block for block in blocks(MARKERS, None) if block.value == "3"]
    hbo = condition_predictor(TIMES, task, two_gamma(SFREQ))
    return np.column_stack([hbo, -hbo / 3]) + 0.05 * rng.standard_normal((len(TIMES), 2))


def test_a_fit_publishes_betas_pages_and_orders(rng: np.random.Generator) -> None:
    tracker = ResponseTracker(ResponseSettings(), background=False)
    assert tracker.status().unavailable == WAITING

    tracker.update(TIMES, signal(rng), CHANNELS, SFREQ, MARKERS, MARKER_MAP)
    status = tracker.status()

    assert status.unavailable == ""
    assert status.conditions == ("3",)
    assert status.betas.shape == (1, 2)
    np.testing.assert_allclose(status.betas[0], [1.0, -1 / 3], atol=0.05)
    (page,) = status.pages
    assert page.result.t[0] > 5 and page.result.p[0] < 1e-4
    assert status.fitted_until == TIMES[-1]


def test_refits_wait_for_new_data_but_not_for_new_markers(rng: np.random.Generator) -> None:
    tracker = ResponseTracker(ResponseSettings(refit_seconds=5.0), background=False)
    values = signal(rng)
    tracker.update(TIMES[:400], values[:400], CHANNELS, SFREQ, MARKERS, MARKER_MAP)
    first = tracker.status().fitted_until

    tracker.update(TIMES[:410], values[:410], CHANNELS, SFREQ, MARKERS, MARKER_MAP)
    assert tracker.status().fitted_until == first
    tracker.update(TIMES[:420], values[:420], CHANNELS, SFREQ, MARKERS[:-1], MARKER_MAP)
    assert tracker.status().fitted_until == TIMES[419]
    tracker.update(TIMES[:440], values[:440], CHANNELS, SFREQ, MARKERS[:-1], MARKER_MAP)
    assert tracker.status().fitted_until == TIMES[439]


def test_a_contrast_change_reevaluates_without_a_refit(rng: np.random.Generator) -> None:
    tracker = ResponseTracker(ResponseSettings(), background=False)
    values = signal(rng)
    tracker.update(TIMES, values, CHANNELS, SFREQ, MARKERS, MARKER_MAP)
    before = tracker.status()

    tracker.set_settings(ResponseSettings(pages=(ContrastPage((("3", -1),)),)))
    tracker.update(TIMES, values, CHANNELS, SFREQ, MARKERS, MARKER_MAP)
    after = tracker.status()

    assert after.fitted_until == before.fitted_until
    assert after.pages[0].result.t[0] == -before.pages[0].result.t[0]


def test_a_model_change_refits(rng: np.random.Generator) -> None:
    tracker = ResponseTracker(ResponseSettings(), background=False)
    values = signal(rng)
    tracker.update(TIMES, values, CHANNELS, SFREQ, MARKERS, MARKER_MAP)

    tracker.set_settings(ResponseSettings(serial_correlation=False))
    tracker.update(TIMES, values, CHANNELS, SFREQ, MARKERS, MARKER_MAP)

    assert (tracker.status().ar_orders == 0).all()


def test_without_conditions_or_hb_the_status_says_why(rng: np.random.Generator) -> None:
    tracker = ResponseTracker(ResponseSettings(), background=False)
    tracker.update(TIMES, signal(rng), CHANNELS, SFREQ, (), MARKER_MAP)
    assert tracker.status().unavailable == "No condition has a marker yet"

    tracker.unavailable("Needs Hb: no positions")
    assert tracker.status().unavailable == "Needs Hb: no positions"


def test_the_worker_thread_fits_and_closes(rng: np.random.Generator) -> None:
    tracker = ResponseTracker(ResponseSettings(), background=True)
    tracker.update(TIMES, signal(rng), CHANNELS, SFREQ, MARKERS, MARKER_MAP)

    helpers.wait_for(lambda: tracker.status().unavailable == "")
    tracker.close()
    tracker.close()
    assert tracker.status().conditions == ("3",)
