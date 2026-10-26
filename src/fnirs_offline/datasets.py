"""PyTorch datasets and normalization helpers for GRU-D."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import torch
from torch.utils.data import Dataset


@dataclass(frozen=True, slots=True)
class NormalizationStats:
    """Per-channel training statistics."""

    mean: np.ndarray
    std: np.ndarray


def compute_normalization_stats(data: np.ndarray) -> NormalizationStats:
    """Compute channel statistics from channels-first training epochs only."""

    array = np.asarray(data, dtype=np.float32)
    if array.ndim != 3:
        raise ValueError("data must have shape (epochs, channels, times)")
    mean = np.nanmean(array, axis=(0, 2))
    std = np.nanstd(array, axis=(0, 2))
    mean = np.nan_to_num(mean, nan=0.0)
    std = np.where(np.isfinite(std) & (std > 1e-12), std, 1.0)
    return NormalizationStats(mean=mean.astype(np.float32), std=std.astype(np.float32))


def _time_since_observation(mask: np.ndarray, step: float) -> np.ndarray:
    delta = np.zeros_like(mask, dtype=np.float32)
    for time_index in range(1, mask.shape[1]):
        delta[:, time_index, :] = step + (
            (1.0 - mask[:, time_index - 1, :]) * delta[:, time_index - 1, :]
        )
    return delta


class GRUDDataset(Dataset):
    """Time-major values, observation masks, deltas, and labels for GRU-D."""

    def __init__(
        self,
        data: np.ndarray,
        labels: np.ndarray,
        *,
        stats: NormalizationStats | None = None,
        sfreq: float = 3.90625,
    ) -> None:
        channels_first = np.asarray(data, dtype=np.float32)
        labels_array = np.asarray(labels, dtype=np.int64)
        if channels_first.ndim != 3:
            raise ValueError("data must have shape (epochs, channels, times)")
        if len(channels_first) != len(labels_array):
            raise ValueError("data and labels must have equal length")
        if sfreq <= 0:
            raise ValueError("sfreq must be positive")

        self.stats = stats or compute_normalization_stats(channels_first)
        if len(self.stats.mean) != channels_first.shape[1]:
            raise ValueError("normalization statistics do not match the channel dimension")

        time_major = channels_first.transpose(0, 2, 1)
        mask = np.isfinite(time_major).astype(np.float32)
        normalized = (time_major - self.stats.mean[np.newaxis, np.newaxis, :]) / self.stats.std[
            np.newaxis, np.newaxis, :
        ]
        normalized = np.where(mask.astype(bool), normalized, 0.0).astype(np.float32)

        self.values = torch.from_numpy(normalized)
        self.mask = torch.from_numpy(mask)
        self.delta = torch.from_numpy(_time_since_observation(mask, 1.0 / sfreq))
        self.labels = torch.from_numpy(labels_array)

    def __len__(self) -> int:
        return len(self.labels)

    def __getitem__(self, index: int):
        return self.values[index], self.mask[index], self.delta[index], self.labels[index]
