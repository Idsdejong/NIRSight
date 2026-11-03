"""The GLM fit per channel and contrast pages.

Per channel, on its rows with a value: OLS; with serial correlation, an AR model of the OLS
residuals (``ar.bic_model``), then OLS again on the prewhitened data and design. Betas, their
covariance ``σ² (XᵀX)⁻¹`` and the residual degrees of freedom come from the last fit. A contrast
page's effect is the mean of its conditions' signed betas (TS's "Beta" for a contrast); its t is
``cᵀβ / √(cᵀ C c)`` and its p two-sided.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from scipy.stats import t as student

from fnirs_analyses.analysis.response.ar import bic_model, max_order, whiten

MIN_EXTRA_ROWS = 10  # rows beyond the columns a channel needs before it is fitted


@dataclass(frozen=True, slots=True, eq=False)
class GlmFit:
    """The fit of ``n_channels`` channels on ``k`` columns; arrays are read-only, NaN for a
    channel without a fit (too few rows, or a design it can't estimate).

    - ``betas``: ``(k, n_channels)``.
    - ``covariances``: ``(n_channels, k, k)``.
    - ``dof``: ``(n_channels,)`` residual degrees of freedom.
    - ``ar_orders``: ``(n_channels,)`` int, 0 without serial correlation; −1 without a fit.
    """

    betas: np.ndarray
    covariances: np.ndarray
    dof: np.ndarray
    ar_orders: np.ndarray


@dataclass(frozen=True, slots=True, eq=False)
class ContrastResult:
    """A contrast per channel, ``(n_channels,)`` each: the effect (mean signed beta), t and p."""

    effect: np.ndarray
    t: np.ndarray
    p: np.ndarray


def fit(
    matrix: np.ndarray, values: np.ndarray, sfreq: float, *, serial_correlation: bool
) -> GlmFit:
    """Return the fit of ``values (n, n_channels)`` on the design ``matrix (n, k)``.

    Each channel uses its rows with a finite value. The input arrays are neither kept nor
    changed.
    """
    matrix = np.asarray(matrix, dtype=np.float64)
    values = np.asarray(values, dtype=np.float64)
    k, n_channels = matrix.shape[1], values.shape[1]
    betas = np.full((k, n_channels), np.nan)
    covariances = np.full((n_channels, k, k), np.nan)
    dof = np.full(n_channels, np.nan)
    orders = np.full(n_channels, -1)
    for channel in range(n_channels):
        rows = np.isfinite(values[:, channel])
        result = _fit_channel(matrix[rows], values[rows, channel], sfreq, serial_correlation)
        if result is not None:
            betas[:, channel], covariances[channel], dof[channel], orders[channel] = result
    return GlmFit(*(_read_only(array) for array in (betas, covariances, dof, orders)))


def contrast(fit: GlmFit, weights: Sequence[float]) -> ContrastResult:
    """Return the contrast ``weights (k,)`` (+1, −1 or 0 per column) per channel. Without a
    non-zero weight every value is NaN."""
    c = np.asarray(weights, dtype=np.float64)
    used = np.count_nonzero(c)
    n_channels = fit.betas.shape[1]
    if used == 0:
        nan = np.full(n_channels, np.nan)
        return ContrastResult(_read_only(nan), _read_only(nan.copy()), _read_only(nan.copy()))
    estimate = c @ fit.betas
    variance = np.einsum("i,cij,j->c", c, fit.covariances, c)
    with np.errstate(divide="ignore", invalid="ignore"):
        t = estimate / np.sqrt(variance)
    p = 2 * student.sf(np.abs(t), fit.dof)
    return ContrastResult(_read_only(estimate / used), _read_only(t), _read_only(p))


def _fit_channel(
    matrix: np.ndarray, y: np.ndarray, sfreq: float, serial_correlation: bool
) -> tuple[np.ndarray, np.ndarray, float, int] | None:
    k = matrix.shape[1]
    if len(y) < k + MIN_EXTRA_ROWS or np.linalg.matrix_rank(matrix) < k:
        return None
    betas = np.linalg.lstsq(matrix, y, rcond=None)[0]
    order = 0
    if serial_correlation:
        model = bic_model(y - matrix @ betas, max_order(sfreq, len(y)))
        order = model.order
        if order:
            matrix, y = whiten(model, matrix), whiten(model, y)
            if np.linalg.matrix_rank(matrix) < k:
                return None
            betas = np.linalg.lstsq(matrix, y, rcond=None)[0]
    residuals = y - matrix @ betas
    dof = len(y) - k
    variance = float(residuals @ residuals) / dof
    return betas, variance * np.linalg.inv(matrix.T @ matrix), float(dof), order


def _read_only(array: np.ndarray) -> np.ndarray:
    array.flags.writeable = False
    return array
