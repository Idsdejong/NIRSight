"""Tests for analysis/response/hrf.py: the two-gamma HRF's shape and scaling."""

from __future__ import annotations

import numpy as np
import pytest

from fnirs_analyses.analysis.response.hrf import two_gamma


def test_the_hrf_peaks_near_5_s_dips_after_and_sums_to_one() -> None:
    kernel = two_gamma(10.0)

    assert kernel.sum() == pytest.approx(1.0)
    assert np.argmax(kernel) / 10.0 == pytest.approx(4.9, abs=0.3)
    assert kernel[150:].min() < 0


def test_a_long_block_plateaus_at_one() -> None:
    plateau = np.convolve(np.ones(600), two_gamma(10.0))[:600]

    assert plateau[-1] == pytest.approx(1.0)


def test_the_hrf_needs_a_positive_rate() -> None:
    with pytest.raises(ValueError, match="sample rate"):
        two_gamma(0.0)
