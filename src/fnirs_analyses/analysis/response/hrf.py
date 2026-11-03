"""The two-gamma haemodynamic response function (HRF) that condition predictors are convolved with.

BrainVoyager's default shape, which TS uses: a response gamma peaking at 5 s minus an undershoot
gamma peaking at 15 s, one sixth of its size, both with dispersion 1. The kernel is scaled to sum
to 1, so a block long enough plateaus at 1 and a beta is the plateau's amplitude in the signal's
unit; the TS export's condition betas support this scaling (replication.md "Response").
"""

from __future__ import annotations

import numpy as np
from scipy.stats import gamma

PEAK_SECONDS = 5.0
UNDERSHOOT_SECONDS = 15.0
UNDERSHOOT_RATIO = 6.0
DISPERSION = 1.0
LENGTH_SECONDS = 30.0


def two_gamma(
    sfreq: float,
    *,
    peak_seconds: float = PEAK_SECONDS,
    undershoot_seconds: float = UNDERSHOOT_SECONDS,
    ratio: float = UNDERSHOOT_RATIO,
    dispersion: float = DISPERSION,
    length_seconds: float = LENGTH_SECONDS,
) -> np.ndarray:
    """Return the HRF sampled at ``sfreq`` Hz from 0 s for ``length_seconds``, summing to 1.

    Each gamma has its mode at its peak time: shape ``peak / dispersion + 1``, scale
    ``dispersion``.
    """
    if not sfreq > 0:
        raise ValueError(f"The HRF needs a sample rate > 0 Hz; got {sfreq}")
    times = np.arange(0.0, length_seconds, 1.0 / sfreq)
    response = gamma.pdf(times, peak_seconds / dispersion + 1, scale=dispersion)
    undershoot = gamma.pdf(times, undershoot_seconds / dispersion + 1, scale=dispersion)
    kernel = response - undershoot / ratio
    return kernel / kernel.sum()
