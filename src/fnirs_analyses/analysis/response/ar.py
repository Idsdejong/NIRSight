"""Serial correlation: AR models fitted by Burg's method, the order chosen by BIC, prewhitening.

As TS's GLM does (its user guide; replication.md "Response"): per channel, an AR(p) model of the
OLS residuals, with ``p`` minimising ``n · ln σ²_p + p · ln n`` and the coefficients from Burg's
recursion rather than Yule–Walker. Against TS's Sport2 export this reproduces most channels' HbO
orders exactly. ``bic_models`` runs the recursion on every channel at once, as the live refit
needs.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.signal import lfilter

MAX_ORDER_SECONDS = 10.0  # TS's highest order in its exports is 101 at 10.17 Hz: ⌊10 s · rate⌋


@dataclass(frozen=True, slots=True, eq=False)
class ArModel:
    """``x_t = Σ_k coefficients[k−1] · x_{t−k} + e_t`` with ``var(e) = variance``."""

    coefficients: np.ndarray
    variance: float

    @property
    def order(self) -> int:
        """Return the number of coefficients."""
        return len(self.coefficients)


def max_order(sfreq: float, n_samples: int) -> int:
    """Return the highest order tried: ``MAX_ORDER_SECONDS`` of samples, at most ``n / 4``."""
    return max(0, min(int(MAX_ORDER_SECONDS * sfreq), n_samples // 4))


def burg(x: np.ndarray, highest: int) -> list[ArModel]:
    """Return Burg's AR models of ``x (n,)`` for orders 0 to ``highest``.

    The order-0 model's variance is the mean square of ``x``; each further order multiplies it
    by ``1 − k²`` with ``k`` the reflection coefficient.
    """
    x = np.asarray(x, dtype=np.float64)
    forward, backward = x[1:].copy(), x[:-1].copy()
    polynomial = np.zeros(0)  # A(z) = 1 + Σ polynomial[j] z^−(j+1); coefficients = −polynomial
    variance = float(x @ x) / len(x)
    models = [ArModel(np.zeros(0), variance)]
    for _ in range(highest):
        denominator = forward @ forward + backward @ backward
        if denominator <= 0:
            break
        reflection = -2.0 * (forward @ backward) / denominator
        polynomial = np.append(polynomial + reflection * polynomial[::-1], reflection)
        variance *= 1.0 - reflection * reflection
        models.append(ArModel(-polynomial, variance))
        forward, backward = (
            forward[1:] + reflection * backward[1:],
            backward[:-1] + reflection * forward[:-1],
        )
    return models


def bic_model(x: np.ndarray, highest: int) -> ArModel:
    """Return the model of ``x`` with the lowest BIC (``n · ln σ² + p · ln n``), orders 0 to
    ``highest``."""
    return bic_models(np.asarray(x, dtype=np.float64)[:, None], highest)[0]


def bic_models(x: np.ndarray, highest: int) -> list[ArModel]:
    """Return per column of ``x (n, c)`` the model ``bic_model`` gives, with one Burg recursion
    over all columns; a column stops where its own recursion would."""
    x = np.ascontiguousarray(np.asarray(x, dtype=np.float64).T)  # a row per column of x
    columns, n = x.shape
    forward, backward = x[:, 1:].copy(), x[:, :-1].copy()
    polynomials = [np.zeros((columns, 0))]  # per order, as in ``burg``
    variances = [np.einsum("ij,ij->i", x, x) / n]
    best, best_order = _bic(variances[0], 0, n), np.zeros(columns, dtype=np.intp)
    active = np.ones(columns, dtype=bool)
    for order in range(1, highest + 1):
        denominator = np.einsum("ij,ij->i", forward, forward) + np.einsum(
            "ij,ij->i", backward, backward
        )
        active &= denominator > 0
        if not active.any():
            break
        with np.errstate(divide="ignore", invalid="ignore"):
            products = np.einsum("ij,ij->i", forward, backward)
            reflection = np.where(active, -2.0 * products / denominator, 0.0)
        polynomial = polynomials[-1]
        polynomials.append(
            np.hstack([polynomial + reflection[:, None] * polynomial[:, ::-1], reflection[:, None]])
        )
        variances.append(variances[-1] * (1.0 - reflection * reflection))
        score = _bic(variances[-1], order, n)
        better = active & (score < best)
        best, best_order = np.where(better, score, best), np.where(better, order, best_order)
        forward, backward = (
            forward[:, 1:] + reflection[:, None] * backward[:, 1:],
            backward[:, :-1] + reflection[:, None] * forward[:, :-1],
        )
    return [
        ArModel(-polynomials[order][column], float(variances[order][column]))
        for column, order in enumerate(best_order)
    ]


def whiten(model: ArModel, values: np.ndarray) -> np.ndarray:
    """Return ``values (n, …)`` filtered by ``1 − Σ a_k z^−k`` along time, without the first
    ``order`` rows, whose filter lacks earlier samples."""
    filtered = lfilter(np.concatenate([[1.0], -model.coefficients]), [1.0], values, axis=0)
    return filtered[model.order :]


def lagged(values: np.ndarray, highest: int) -> np.ndarray:
    """Return ``values (n, k)`` delayed by 0 to ``highest`` samples, ``(highest + 1, n, k)``, zero
    before the first sample: ``whitened(model, lagged)`` filters ``values`` by any model up to
    that order, sharing the delays between models."""
    values = np.asarray(values, dtype=np.float64)
    stack = np.zeros((highest + 1, *values.shape))
    for lag in range(highest + 1):
        stack[lag, lag:] = values[: len(values) - lag]
    return stack


def whitened(model: ArModel, lagged: np.ndarray) -> np.ndarray:
    """Return ``whiten(model, values)`` from ``lagged(values, highest)``, ``highest`` at least
    the model's order."""
    kernel = np.concatenate([[1.0], -model.coefficients])
    return np.tensordot(kernel, lagged[: model.order + 1], axes=1)[model.order :]


def _bic(variance: np.ndarray, order: int, n: int) -> np.ndarray:
    """Return ``n · ln σ² + p · ln n`` per column; −inf where σ² is not positive."""
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(variance > 0, n * np.log(variance) + order * np.log(n), -np.inf)
