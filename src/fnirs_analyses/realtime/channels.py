"""Channel metadata for live fNIRS streams: source–detector pairs and measures."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from fnirs_streaming.validate_aurora import parse_nirs_channel


@dataclass(frozen=True, slots=True)
class ChannelInfo:
    """One channel of a signal, split into its source–detector pair and measure.

    ``measure`` is a wavelength such as ``"760"`` or a chromophore such as ``"hbo"``.
    ``index`` is the channel's column in the signal's value array.
    """

    index: int
    name: str
    pair: str
    measure: str


def describe_channels(names: Sequence[str]) -> list[ChannelInfo]:
    """Split channel names like ``S1_D1 760`` into pair and measure.

    A name that does not follow the ``S#_D# <measure>`` pattern becomes its own
    pair with an empty measure, so every channel stays selectable.
    """
    channels = []
    for index, name in enumerate(names):
        parsed = parse_nirs_channel(name)
        if parsed is None:
            channels.append(ChannelInfo(index, name, name, ""))
            continue
        pair = f"S{parsed['source']}_D{parsed['detector']}"
        if "wavelength" in parsed:
            measure = f"{parsed['wavelength']:g}"
        else:
            measure = str(parsed["chromophore"])
        channels.append(ChannelInfo(index, name, pair, measure))
    return channels


def pairs(channels: Sequence[ChannelInfo]) -> list[str]:
    """Return the distinct pairs, in stream order."""
    return list(dict.fromkeys(channel.pair for channel in channels))


def measures(channels: Sequence[ChannelInfo]) -> list[str]:
    """Return the distinct measures, in stream order."""
    return list(dict.fromkeys(channel.measure for channel in channels))


def measure_label(measure: str) -> str:
    """Return a display label: ``"760"`` becomes ``"760 nm"``, ``""`` becomes ``"other"``."""
    if measure[:1].isdigit():
        return f"{measure} nm"
    return measure or "other"


def resolve_channel(channel: int | str, channel_names: Sequence[str]) -> int:
    """Return the index of ``channel``, given as an index or an exact channel name.

    Raises ValueError listing the available channels if ``channel`` is not found.
    """
    if isinstance(channel, int):
        if 0 <= channel < len(channel_names):
            return channel
    elif channel in channel_names:
        return list(channel_names).index(channel)
    available = "\n".join(f"  {index}: {name}" for index, name in enumerate(channel_names))
    raise ValueError(f"Channel {channel!r} not found. Available channels:\n{available}")
