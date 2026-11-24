"""Features: per-window functions of a tap's channels, and what a model reads.

A feature is a function ``(times (n,), values (n, c)) -> (c,)`` over one window, one value per
channel; NaN in the samples it reads gives NaN for that channel. ``FeatureInput`` names the tap,
its channels and the features a model reads; ``extract()`` computes them for many windows,
channel-major, in the order of ``FeatureInput.names()``.

To add a feature: a function here and an entry in ``FEATURES``.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.core.json_files import check_keys, require_list, require_text
from fnirs_analyses.processing.base import TapInfo
from fnirs_analyses.processing.pipeline import TAPS, Tap

MIN_WINDOW_SAMPLES = 2

FeatureFunction = Callable[[np.ndarray, np.ndarray], np.ndarray]


def window_mean(times: np.ndarray, values: np.ndarray) -> np.ndarray:
    """Return the mean per channel, in the values' unit, ``(c,)``."""
    return np.mean(values, axis=0)


def window_slope(times: np.ndarray, values: np.ndarray) -> np.ndarray:
    """Return the least-squares slope per channel, in the values' unit per s, ``(c,)``."""
    centred_times = times - times.mean()
    centred = values - values.mean(axis=0)
    return centred_times @ centred / np.sum(centred_times**2)


def window_peak(times: np.ndarray, values: np.ndarray) -> np.ndarray:
    """Return the largest value per channel, ``(c,)``."""
    return np.max(values, axis=0)


def window_minimum(times: np.ndarray, values: np.ndarray) -> np.ndarray:
    """Return the smallest value per channel, ``(c,)``: where a falling response like HbR's
    has its extreme."""
    return np.min(values, axis=0)


def window_variance(times: np.ndarray, values: np.ndarray) -> np.ndarray:
    """Return the variance per channel (ddof 0), in the values' unit squared, ``(c,)``."""
    return np.var(values, axis=0)


def window_skewness(times: np.ndarray, values: np.ndarray) -> np.ndarray:
    """Return the skewness per channel, the third standardised moment with ddof 0 (as
    ``scipy.stats.skew``), ``(c,)``; NaN for a constant channel."""
    centred = values - values.mean(axis=0)
    variance = np.mean(centred**2, axis=0)
    return np.mean(centred**3, axis=0) / variance**1.5


def window_kurtosis(times: np.ndarray, values: np.ndarray) -> np.ndarray:
    """Return the excess kurtosis per channel, the fourth standardised moment minus 3 with ddof 0
    (as ``scipy.stats.kurtosis``), ``(c,)``: 0 for a normal distribution; NaN for a constant
    channel."""
    centred = values - values.mean(axis=0)
    variance = np.mean(centred**2, axis=0)
    return np.mean(centred**4, axis=0) / variance**2 - 3.0


def segment_feature(function: FeatureFunction, segment: int, count: int) -> FeatureFunction:
    """Return ``function`` over segment ``segment`` (0 to ``count − 1``) of ``count`` equal parts
    of the window's samples, ``(c,)``: together the segments give a model the feature's course in
    time."""
    if not 0 <= segment < count:
        raise ValueError(f"A window has segments 0 to {count - 1}; got {segment}")

    def feature(times: np.ndarray, values: np.ndarray) -> np.ndarray:
        # Rounding the start down and the stop up leaves no segment empty; when the samples
        # don't divide by the count, neighbouring segments share the samples at their boundary.
        start = segment * len(values) // count
        stop = ((segment + 1) * len(values) + count - 1) // count
        return function(times[start:stop], values[start:stop])

    return feature


def segment_mean(segment: int, count: int) -> FeatureFunction:
    """Return the mean per channel over segment ``segment`` of ``count`` equal parts of the
    window's samples (``segment_feature``)."""
    return segment_feature(window_mean, segment, count)


SEGMENT_COUNTS = (2, 3, 5, 10)  # the k of the k-segment means
# The features that also exist per segment, for 2 to 10 segments: a window of W s cut into W parts
# of 1 s (the per-second resolution). Skewness and kurtosis don't: a part of 1 s holds 4–5 samples.
SEGMENTED = ("mean", "slope", "peak", "minimum", "variance")
PART_COUNTS = tuple(range(2, 11))


def segment_names(count: int, feature: str = "mean") -> tuple[str, ...]:
    """Return the names of ``feature`` over ``count`` segments, in time order:
    ``"mean_segment_1_of_5"`` to ``"mean_segment_5_of_5"``."""
    return tuple(f"{feature}_segment_{index}_of_{count}" for index in range(1, count + 1))


_WHOLE_WINDOW: dict[str, FeatureFunction] = {
    "mean": window_mean,
    "slope": window_slope,
    "peak": window_peak,
    "minimum": window_minimum,
    "variance": window_variance,
    "skewness": window_skewness,
    "kurtosis": window_kurtosis,
}
FEATURES: dict[str, FeatureFunction] = {
    **_WHOLE_WINDOW,
    # The thirds are the 3-segment means under their first names, which models already read.
    "mean_first_third": segment_mean(0, 3),
    "mean_middle_third": segment_mean(1, 3),
    "mean_last_third": segment_mean(2, 3),
    **{
        name: segment_feature(_WHOLE_WINDOW[feature], segment, count)
        for feature in SEGMENTED
        for count in PART_COUNTS
        for segment, name in enumerate(segment_names(count, feature))
    },
}


@dataclass(frozen=True, slots=True)
class FeatureInput:
    """What a model reads: a tap, channels of it by name (``"S1_D1 hbo"``), and the features per
    channel."""

    tap: Tap
    channels: tuple[str, ...]
    features: tuple[str, ...] = ("mean", "slope")

    def __post_init__(self) -> None:
        object.__setattr__(self, "channels", tuple(self.channels))
        object.__setattr__(self, "features", tuple(self.features))
        if self.tap not in TAPS:
            raise ValueError(f"Unknown tap {self.tap!r}; use one of {', '.join(TAPS)}")
        if not self.channels:
            raise ValueError("A model's input needs one or more channels")
        if len(set(self.channels)) != len(self.channels):
            raise ValueError("A model's input names a channel twice; name each once")
        if not self.features:
            raise ValueError("A model's input needs one or more features")
        for feature in self.features:
            if feature not in FEATURES:
                raise ValueError(f"Unknown feature {feature!r}; use one of {', '.join(FEATURES)}")

    def names(self) -> tuple[str, ...]:
        """Return the feature names, channel-major: ``"S1_D1 hbo mean"``, ``"S1_D1 hbo slope"``."""
        return tuple(
            f"{channel} {feature}" for channel in self.channels for feature in self.features
        )

    def pairs(self) -> tuple[str, ...]:
        """Return the distinct source–detector pairs of the channels, in channel order."""
        return tuple(dict.fromkeys(info.pair for info in describe_channels(self.channels)))

    def pair_mask(self, pairs: Collection[str]) -> np.ndarray:
        """Return ``(n_features,)`` bool: True for the features of channels in ``pairs``."""
        in_pairs = [info.pair in pairs for info in describe_channels(self.channels)]
        return np.repeat(np.array(in_pairs, dtype=bool), len(self.features))

    def to_dict(self) -> dict[str, object]:
        """Return ``{"tap", "channels", "features"}``."""
        return {"tap": self.tap, "channels": list(self.channels), "features": list(self.features)}

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> FeatureInput:
        """Return the input stored by ``to_dict()``; unknown and missing keys are errors."""
        check_keys(data, ("tap", "channels", "features"), "A model's input")
        return cls(
            tap=require_text(data["tap"], "The input tap"),
            channels=tuple(
                require_text(name, "An input channel")
                for name in require_list(data["channels"], "The input 'channels'")
            ),
            features=tuple(
                require_text(name, "An input feature")
                for name in require_list(data["features"], "The input 'features'")
            ),
        )

    @classmethod
    def from_tap(
        cls, tap: Tap, info: TapInfo, measures: Sequence[str], features: Sequence[str]
    ) -> FeatureInput:
        """Return the input reading the tap's channels whose measure is in ``measures``, in tap
        order."""
        channels = tuple(channel.name for channel in info.channels if channel.measure in measures)
        if not channels:
            raise ValueError(
                f"The {tap} tap has no {', '.join(measures)} channels; pick other measures"
            )
        return cls(tap, channels, tuple(features))


def extract(
    times: np.ndarray,
    values: np.ndarray,
    starts: np.ndarray,
    stops: np.ndarray,
    features: Sequence[str],
) -> np.ndarray:
    """Return the features of each window ``times[start:stop]``, ``(n_windows, c · n_features)``.

    Columns are channel-major, as ``FeatureInput.names()``. A window with fewer than
    ``MIN_WINDOW_SAMPLES`` samples gives a NaN row.
    """
    functions = [FEATURES[name] for name in features]
    # numpy sums down a column pairwise when the column is contiguous (Fortran order, as column
    # indexing returns) and row by row in C order; one layout keeps batch and live equal exactly.
    values = np.ascontiguousarray(values, dtype=np.float64)
    n_columns = values.shape[1] * len(functions)
    rows = np.full((len(starts), n_columns), np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        for row, (start, stop) in enumerate(zip(starts, stops, strict=True)):
            if stop - start < MIN_WINDOW_SAMPLES:
                continue
            window_times, window_values = times[start:stop], values[start:stop]
            columns = [function(window_times, window_values) for function in functions]
            rows[row] = np.stack(columns, axis=1).reshape(-1)
    return rows
