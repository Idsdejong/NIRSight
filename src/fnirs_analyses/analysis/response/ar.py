"""Serial correlation: AR models fitted by Burg's method, the order chosen by BIC, prewhitening.

As TS's GLM does (its user guide; replication.md "Response"): per channel, an AR(p) model of the
OLS residuals, with ``p`` minimising ``n · ln σ²_p + p · ln n`` and the coefficients from Burg's
recursion rather than Yule–Walker. Against TS's Sport2 export this reproduces most channels' HbO
orders exactly.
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
    n = len(x)
    models = burg(x, highest)
    scores = [
        n * np.log(model.variance) + model.order * np.log(n) if model.variance > 0 else -np.inf
        for model in models
    ]
    return models[int(np.argmin(scores))]


def whiten(model: ArModel, values: np.ndarray) -> np.ndarray:
    """Return ``values (n, …)`` filtered by ``1 − Σ a_k z^−k`` along time, without the first
    ``order`` rows, whose filter lacks earlier samples."""
    filtered = lfilter(np.concatenate([[1.0], -model.coefficients]), [1.0], values, axis=0)
    return filtered[model.order :]
