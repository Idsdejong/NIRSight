"""The GLM fit per channel and contrast pages.

Per channel, on its rows with a value: OLS; with serial correlation, an AR model of the OLS
residuals (``ar.bic_model``), then OLS again on the prewhitened data and design. Betas, their
covariance ``σ² (XᵀX)⁻¹`` and the residual degrees of freedom come from the last fit. A contrast
page's effect is the mean of its conditions' signed betas (TS's "Beta" for a contrast); its t is
``cᵀβ / √(cᵀ C c)`` and its p two-sided.

The fits solve by QR rather than inverting ``XᵀX``, whose condition is the square of the design's:
early in a run the high-pass columns are nearly collinear. Channels with the same rows share the
first OLS and one Burg recursion (``ar.bic_models``), so a live refit stays cheap.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from scipy.linalg import solve_triangular
from scipy.stats import t as student

from fnirs_analyses.analysis.response.ar import (
    bic_models,
    lagged,
    max_order,
    whiten,
    whitened,
)

MIN_EXTRA_ROWS = 10  # rows beyond the columns a channel needs before it is fitted
EPS = float(np.finfo(np.float64).eps)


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
    finite = np.isfinite(values)
    groups: dict[bytes, list[int]] = {}
    for channel in range(n_channels):
        groups.setdefault(finite[:, channel].tobytes(), []).append(channel)
    for channels in groups.values():
        rows = finite[:, channels[0]]
        found = _fit_group(matrix[rows], values[np.ix_(rows, channels)], sfreq, serial_correlation)
        for channel, result in zip(channels, found, strict=True):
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


Channel = tuple[np.ndarray, np.ndarray, float, int]  # betas, covariance, dof, AR order


def _fit_group(
    matrix: np.ndarray, ys: np.ndarray, sfreq: float, serial_correlation: bool
) -> list[Channel | None]:
    """Return the fit of each column of ``ys (n, c)``, channels with the same rows ``matrix``."""
    n, k = matrix.shape
    columns = ys.shape[1]
    solved = _solver(matrix) if n >= k + MIN_EXTRA_ROWS else None
    if solved is None:
        return [None] * columns
    betas = solved(ys)
    if not serial_correlation:
        return [_result(matrix, ys[:, c], betas[:, c], 0, solved) for c in range(columns)]
    models = bic_models(ys - matrix @ betas, max_order(sfreq, n))
    delays = lagged(matrix, max(model.order for model in models))
    found: list[Channel | None] = []
    for c, model in enumerate(models):
        if not model.order:
            found.append(_result(matrix, ys[:, c], betas[:, c], 0, solved))
            continue
        design, y = whitened(model, delays), whiten(model, ys[:, c])
        refit = _solver(design)
        found.append(None if refit is None else _result(design, y, refit(y), model.order, refit))
    return found


class _Solver:
    """Least squares on a full-rank ``matrix (n, k)`` from its QR: ``(XᵀX)⁻¹ = R⁻¹ R⁻ᵀ``."""

    def __init__(self, q: np.ndarray, r: np.ndarray) -> None:
        self.q, self.r = q, r

    def __call__(self, y: np.ndarray) -> np.ndarray:
        return solve_triangular(self.r, self.q.T @ y)

    def inverse_gram(self) -> np.ndarray:
        inverse = solve_triangular(self.r, np.eye(len(self.r)))
        return inverse @ inverse.T


def _solver(matrix: np.ndarray) -> _Solver | None:
    """Return the solver of ``matrix``; None when it is rank deficient, as ``matrix_rank``
    judges (R has the matrix's singular values)."""
    q, r = np.linalg.qr(matrix)
    singular = np.linalg.svd(r, compute_uv=False)
    if not len(singular) or singular.min() <= singular.max() * max(matrix.shape) * EPS:
        return None
    return _Solver(q, r)


def _result(
    matrix: np.ndarray, y: np.ndarray, betas: np.ndarray, order: int, solved: _Solver
) -> Channel:
    residuals = y - matrix @ betas
    dof = len(y) - matrix.shape[1]
    variance = float(residuals @ residuals) / dof
    return betas, variance * solved.inverse_gram(), float(dof), order


def _read_only(array: np.ndarray) -> np.ndarray:
    array.flags.writeable = False
    return array
