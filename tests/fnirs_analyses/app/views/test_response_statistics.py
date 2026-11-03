"""The Response map's statistic: GLM values per page and conjunction, correlations, the
corrections on known p-values, thresholds and the two-sided colours."""

from __future__ import annotations

import math

import numpy as np
import pytest

from fnirs_analyses.analysis.response.glm import ContrastResult
from fnirs_analyses.analysis.response.settings import ContrastPage
from fnirs_analyses.analysis.response.tracker import PageResult, ResponseStatus, no_response
from fnirs_analyses.app.theme import TOKENS, mix
from fnirs_analyses.app.views.response.statistics import (
    Correction,
    Statistic,
    correlations,
    critical_p,
    glm_values,
    scale_color,
    statistics,
)
from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.session.snapshot import TapView

P_VALUES = np.array([0.001, 0.008, 0.039, 0.041, 0.042, 0.06, 0.074, 0.205, np.nan])


def test_bonferroni_divides_alpha_by_the_values_there_are() -> None:
    assert critical_p(P_VALUES, Correction.BONFERRONI, 0.05) == pytest.approx(0.05 / 8)
    assert critical_p(P_VALUES, Correction.ALPHA, 0.05) == 0.05
    assert critical_p(P_VALUES, Correction.NONE, 0.05) is None


def test_fdr_is_benjamini_hochberg() -> None:
    # k/8 · 0.05: 0.00625, 0.0125, 0.01875, 0.025, …; the largest p below its line is 0.008.
    assert critical_p(P_VALUES, Correction.FDR, 0.05) == 0.008
    assert critical_p(np.array([0.5, 0.9]), Correction.FDR, 0.05) == 0.0
    # Every p below q · k/N passes: here all of them.
    assert critical_p(np.array([0.01, 0.02, 0.03]), Correction.FDR, 0.05) == 0.03


def _status(ts: list[list[float]], ps: list[list[float]]) -> ResponseStatus:
    channels = describe_channels(["S1_D1 hbo", "S2_D2 hbo", "S1_D1 hbr", "S2_D2 hbr"])
    pages = tuple(
        PageResult(
            ContrastPage((("3", 1),)),
            ContrastResult(np.array(t) / 10, np.array(t), np.array(p)),
        )
        for t, p in zip(ts, ps, strict=True)
    )
    vector = np.full(4, 100.0)
    return ResponseStatus(
        ("3",), channels, np.zeros((1, 4)), pages, vector, np.zeros(4), 60.0, "", 1
    )


def test_glm_values_per_page_and_the_conjunction_minimum() -> None:
    status = _status(
        [[5.0, -1.0, 2.0, 3.0], [4.0, 2.0, 6.0, math.nan]],
        [[0.001, 0.3, 0.05, 0.01], [0.002, 0.04, 0.0001, math.nan]],
    )

    second, _ = glm_values(status, Statistic.T, 1, conjunction=False)
    both, reason = glm_values(status, Statistic.T, 0, conjunction=True)
    beta, _ = glm_values(status, Statistic.BETA, 0, conjunction=True)

    assert second[("S1_D1", "hbo")] == (4.0, 0.002, 100.0)
    assert reason == ""
    assert both[("S1_D1", "hbo")][:2] == (4.0, 0.002)
    assert both[("S2_D2", "hbo")][:2] == (-1.0, 0.3)
    assert both[("S1_D1", "hbr")][:2] == (2.0, 0.05)
    assert math.isnan(both[("S2_D2", "hbr")][0])
    assert beta[("S1_D1", "hbo")][0] == pytest.approx(0.5)  # the shown page's, not a minimum


def test_without_a_fit_the_reason_is_given() -> None:
    assert glm_values(no_response("Waiting for the first fit"), Statistic.T, 0, False) == (
        {},
        "Waiting for the first fit",
    )


def test_thresholds_and_the_corrected_minimum() -> None:
    status = _status([[5.0, -2.5, 1.0, -6.0]], [[0.0001, 0.02, 0.3, 0.00001]])
    found, _ = glm_values(status, Statistic.T, 0, False)
    pairs = ("S1_D1", "S2_D2")

    plain = statistics(pairs, found, Statistic.T, (2.0, 8.0), Correction.NONE, 0.05, "")
    fdr = statistics(pairs, found, Statistic.T, (2.0, 8.0), Correction.BONFERRONI, 0.05, "")

    assert plain.passing["hbo"].tolist() == [True, True]
    assert plain.legend["hbo"] == "HbO |t| ≥ 2"
    # α / 2 = 0.025 per measure: S2_D2's p 0.02 passes in HbO; in HbR only S2_D2's 0.00001.
    assert fdr.passing["hbo"].tolist() == [True, True]
    assert fdr.passing["hbr"].tolist() == [False, True]
    assert fdr.minimum["hbo"] == 2.5
    assert fdr.legend["hbr"] == "HbR |t| ≥ 6.00 · Bonferroni α 0.05"
    assert fdr.color("hbr", "S1_D1") == TOKENS.map_neutral
    assert fdr.color("hbr", "S2_D2") == TOKENS.map_negative_low  # at the minimum


def test_no_channel_passing_says_so() -> None:
    status = _status([[1.0, 0.5, 0.2, 0.1]], [[0.3, 0.6, 0.8, 0.9]])
    found, _ = glm_values(status, Statistic.T, 0, False)

    values = statistics(("S1_D1", "S2_D2"), found, Statistic.T, (2, 8), Correction.FDR, 0.05, "")

    assert not values.passing["hbo"].any()
    assert values.legend["hbo"] == "HbO no channel passes FDR q 0.05"


def test_colours_run_from_low_to_high_on_each_side() -> None:
    assert scale_color(math.nan, 2.0, 8.0) == TOKENS.map_neutral
    assert scale_color(1.9, 2.0, 8.0) == TOKENS.map_neutral
    assert scale_color(8.0, 2.0, 8.0) == TOKENS.map_positive_high
    assert scale_color(20.0, 2.0, 8.0) == TOKENS.map_positive_high
    assert scale_color(-5.0, 2.0, 8.0) == mix(
        TOKENS.map_negative_low, TOKENS.map_negative_high, 0.5
    )


def _tap(values: np.ndarray) -> TapView:
    channels = describe_channels(
        ["S1_D1 hbo", "S2_D2 hbo", "S3_D3 hbo", "S1_D1 hbr", "S2_D2 hbr", "S3_D3 hbr"]
    )
    times = np.arange(len(values)) / 10.0
    return TapView("hb", channels, "µM", times, values)


def test_channel_correlation_is_with_the_roi_mean_and_anti_correlation_hbo_with_hbr() -> None:
    rng = np.random.default_rng(0)
    signal = np.sin(np.arange(400) / 15)
    noise = rng.standard_normal((400, 6)) * 0.1
    values = (
        np.column_stack([signal, signal, -signal, -signal, rng.standard_normal(400), signal])
        + noise
    )
    values[:50] = np.nan  # before the baseline ended
    tap = _tap(values)

    roi, _ = correlations(tap, 10.0, Statistic.CORRELATION, ("S1_D1",))
    anti, _ = correlations(tap, 10.0, Statistic.ANTI_CORRELATION, ())
    _, reason = correlations(tap, 10.0, Statistic.CORRELATION, ())

    assert roi[("S2_D2", "hbo")][0] > 0.95
    assert roi[("S3_D3", "hbo")][0] < -0.95
    assert anti[("S1_D1", "hbo")][0] < -0.95
    assert anti[("S1_D1", "hbo")] == anti[("S1_D1", "hbr")]
    assert abs(anti[("S2_D2", "hbo")][0]) < 0.2
    assert reason.startswith("Select channels for the ROI")


def test_correlations_use_the_data_up_to_the_last_whole_second() -> None:
    rng = np.random.default_rng(1)
    values = rng.standard_normal((205, 6))
    first, _ = correlations(_tap(values), 10.0, Statistic.ANTI_CORRELATION, ())
    second, _ = correlations(_tap(values[:200]), 10.0, Statistic.ANTI_CORRELATION, ())

    assert first[("S1_D1", "hbo")] == pytest.approx(second[("S1_D1", "hbo")], nan_ok=True)
