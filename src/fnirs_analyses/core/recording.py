"""Recording: a whole run in memory, as a file reader returns it.

Times stay on the file's own clock; the session maps them onto its time axis. Arrays are read-only
copies, so a recording can be shared between threads and replayed any number of times.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

import numpy as np

from fnirs_analyses.core.channels import ChannelInfo
from fnirs_analyses.core.channels import wavelengths as channel_wavelengths
from fnirs_analyses.core.montage import Montage
from fnirs_analyses.core.triggers import Trigger


@dataclass(frozen=True, slots=True, eq=False)
class Recording:
    """A run: raw intensities with their channels, triggers and, if known, the montage.

    - ``name``: the file name, e.g. ``"S01R1.nirs"``.
    - ``times``: ``(n,)`` s on the file's clock, strictly increasing, n ≥ 2.
    - ``intensities``: ``(n, n_channels)`` raw intensity in device units.
    - ``channels``: one per column, ``channels[i].index == i``.
    - ``sfreq``: the sample rate in Hz.
    - ``triggers``: on the file's clock, sorted by time, then value.
    - ``stim_names``: the file's condition names that aren't just the trigger value.
    - ``montage``: None when the file has no usable positions.
    """

    name: str
    times: np.ndarray
    intensities: np.ndarray
    channels: tuple[ChannelInfo, ...]
    sfreq: float
    triggers: tuple[Trigger, ...] = ()
    stim_names: Mapping[int, str] = field(default_factory=dict)
    montage: Montage | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "times", _read_only_copy(self.times))
        object.__setattr__(self, "intensities", _read_only_copy(self.intensities))
        object.__setattr__(self, "channels", tuple(self.channels))
        object.__setattr__(
            self, "triggers", tuple(sorted(self.triggers, key=lambda t: (t.time, t.value)))
        )
        object.__setattr__(self, "stim_names", MappingProxyType(dict(self.stim_names)))
        self._check()

    @property
    def duration_seconds(self) -> float:
        """Return the time from the first to the last sample in s."""
        return float(self.times[-1] - self.times[0])

    @property
    def wavelengths(self) -> list[float]:
        """Return the distinct wavelengths in nm, in channel order."""
        return channel_wavelengths(self.channels)

    def _check(self) -> None:
        n_channels = len(self.channels)
        if self.times.ndim != 1 or self.intensities.shape != (len(self.times), n_channels):
            raise ValueError(
                f"Recording {self.name}: expected times (n,) and intensities (n, {n_channels}); "
                f"got {self.times.shape} and {self.intensities.shape}"
            )
        if len(self.times) < 2:
            raise ValueError(f"Recording {self.name} has {len(self.times)} samples; it needs 2")
        if not np.all(np.diff(self.times) > 0):
            raise ValueError(f"Recording {self.name}: times must strictly increase")
        if [channel.index for channel in self.channels] != list(range(n_channels)):
            raise ValueError(f"Recording {self.name}: channel i must have index i")
        if not self.sfreq > 0:
            raise ValueError(f"Recording {self.name}: sfreq must be > 0 Hz; got {self.sfreq}")


def sfreq_from_times(times: np.ndarray) -> float:
    """Return the sample rate in Hz as 1 / the median spacing of ``times`` (s)."""
    if len(times) < 2:
        raise ValueError(f"A sample rate needs at least 2 sample times; got {len(times)}")
    return float(1.0 / np.median(np.diff(times)))


def _read_only_copy(array: np.ndarray) -> np.ndarray:
    copy = np.array(array, dtype=np.float64)
    copy.flags.writeable = False
    return copy
