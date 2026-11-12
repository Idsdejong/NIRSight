"""MiniRocket: random convolution features of a window's series, for a linear classifier.

Dempster, Schmidt & Webb 2021 (KDD '21), the multivariate form, written here in numpy. Each
channel's series is its features in order (``channel_series``), such as a window's 10 segment
means. The 84 kernels have length 9 and weights −1, with 2 at three of the nine positions. Each
kernel at each dilation is one combination: it reads the sum of a random subset of 1 to 9
channels, convolved with zero padding, and its features are the proportions of positive values
(PPV) of that output above biases. The biases are quantiles of the output for a random training
window, at a low-discrepancy sequence of quantiles. Half the combinations, alternately, count
only the positions the padding doesn't reach.

The dilations, the counts and the order of the draws follow the authors' code; the numbers aren't
compared with it (float64 here, float32 there), so the method is ours.
"""

from __future__ import annotations

from itertools import combinations

import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin

from fnirs_analyses.classify.steps import channel_series

KERNEL_LENGTH = 9
# The 84 kernels: the positions of the three weights of 2, in lexicographic order.
KERNELS = np.array(list(combinations(range(KERNEL_LENGTH), 3)))
GOLDEN_RATIO = (np.sqrt(5) + 1) / 2


def kernel_weights(kernel: int) -> np.ndarray:
    """Return kernel ``kernel``'s nine weights: −1, and 2 at its three positions."""
    weights = np.full(KERNEL_LENGTH, -1.0)
    weights[KERNELS[kernel]] = 2.0
    return weights


def fit_dilations(
    length: int, n_features: int, max_dilations_per_kernel: int
) -> tuple[np.ndarray, np.ndarray]:
    """Return the dilations and the features of each kernel at each, for series of ``length``.

    The dilations are spaced exponentially from 1 to ``(length − 1) / 8``; a kernel's
    ``n_features // 84`` features are shared out over them, the remainder from the first.
    """
    per_kernel = n_features // len(KERNELS)
    count = min(per_kernel, max_dilations_per_kernel)
    multiplier = per_kernel / count
    largest = np.log2((length - 1) / (KERNEL_LENGTH - 1))
    dilations, repeats = np.unique(
        np.logspace(0, largest, count, base=2).astype(np.int64), return_counts=True
    )
    per_dilation = (repeats * multiplier).astype(np.int64)
    for index in range(per_kernel - int(per_dilation.sum())):
        per_dilation[index % len(per_dilation)] += 1
    return dilations, per_dilation


def quantiles(count: int) -> np.ndarray:
    """Return ``count`` quantiles in [0, 1): the fractional parts of ``i · φ``, ``i = 1, 2, …``."""
    return (np.arange(1, count + 1) * GOLDEN_RATIO) % 1


def convolve(series: np.ndarray, weights: np.ndarray, dilation: int) -> np.ndarray:
    """Return the dilated convolution of ``series (n, length)`` with nine ``weights``, zero
    padded so the output has the input's length, ``(n, length)``."""
    padding = (KERNEL_LENGTH - 1) * dilation // 2
    padded = np.pad(series, ((0, 0), (padding, padding)))
    length = series.shape[1]
    out = np.zeros(series.shape)
    for tap, weight in enumerate(weights):
        start = tap * dilation
        out += weight * padded[:, start : start + length]
    return out


class MiniRocket(TransformerMixin, BaseEstimator):
    """MiniRocket's PPV features of each window's channel series (see the module).

    ``features_per_channel`` is each channel's series length, at least 9. ``n_features`` is
    rounded down to a multiple of 84. ``random_state`` seeds the channel subsets and the windows
    the biases come from. Each row is transformed alone.
    """

    def __init__(
        self,
        features_per_channel: int | None = None,
        n_features: int = 10_000,
        max_dilations_per_kernel: int = 32,
        random_state: int = 0,
    ) -> None:
        self.features_per_channel = features_per_channel
        self.n_features = n_features
        self.max_dilations_per_kernel = max_dilations_per_kernel
        self.random_state = random_state

    def fit(self, features: np.ndarray, classes: np.ndarray | None = None) -> MiniRocket:
        """Draw the channel subsets and fit the biases on ``features (n, c · k)``; return
        itself."""
        series = channel_series(features, self.features_per_channel)
        n_windows, n_channels, length = series.shape
        if length < KERNEL_LENGTH:
            raise ValueError(
                f"MiniRocket needs series of {KERNEL_LENGTH} or more values per channel; got "
                f"{length}"
            )
        rng = np.random.default_rng(self.random_state)
        self.dilations_, self.features_per_dilation_ = fit_dilations(
            length, self.n_features, self.max_dilations_per_kernel
        )
        n_combinations = len(self.dilations_) * len(KERNELS)
        largest = np.log2(min(n_channels, KERNEL_LENGTH) + 1)
        sizes = (2 ** rng.uniform(0, largest, n_combinations)).astype(np.int64)
        self.channels_ = [rng.choice(n_channels, size, replace=False) for size in sizes]
        levels = quantiles(len(KERNELS) * int(self.features_per_dilation_.sum()))
        biases = []
        for combination, (dilation, kernel, count) in enumerate(self._combinations()):
            window = series[rng.integers(n_windows)][np.newaxis]
            output = self._output(window, combination, dilation, kernel)[0]
            start = sum(len(item) for item in biases)
            biases.append(np.quantile(output, levels[start : start + count]))
        self.biases_ = biases
        return self

    def transform(self, features: np.ndarray) -> np.ndarray:
        """Return the PPV features ``(n, n_features')`` of ``features (n, c · k)``."""
        series = channel_series(features, self.features_per_channel)
        rows = []
        for window in series:
            columns = []
            for combination, (dilation, kernel, _) in enumerate(self._combinations()):
                output = self._output(window[np.newaxis], combination, dilation, kernel)[0]
                padding = (KERNEL_LENGTH - 1) * dilation // 2
                dilation_index = int(np.flatnonzero(self.dilations_ == dilation)[0])
                if (dilation_index + kernel) % 2 and padding:
                    output = output[padding:-padding]
                columns.append(np.mean(output[:, np.newaxis] > self.biases_[combination], axis=0))
            rows.append(np.concatenate(columns))
        return np.array(rows)

    def _combinations(self) -> list[tuple[int, int, int]]:
        """Return (dilation, kernel, number of features) per combination, dilation-major."""
        return [
            (int(dilation), kernel, int(count))
            for dilation, count in zip(self.dilations_, self.features_per_dilation_, strict=True)
            for kernel in range(len(KERNELS))
        ]

    def _output(
        self, series: np.ndarray, combination: int, dilation: int, kernel: int
    ) -> np.ndarray:
        """Return the combination's convolution output ``(n, length)`` for ``series (n, c, k)``:
        its channels summed, then convolved (the convolution is linear)."""
        summed = series[:, self.channels_[combination], :].sum(axis=1)
        return convolve(summed, kernel_weights(kernel), dilation)
