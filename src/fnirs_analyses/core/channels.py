"""Channel descriptions: what each column of a values array is.

A channel name such as ``S1_D3 760`` is parsed into its source–detector pair (``S1_D3``) and its
measure: a wavelength in nm (``760``) or a haemoglobin species (``hbo``, ``hbr``, ``hbt``). The
pair may be written ``S1-D3`` or ``S1 - D3``, and a colon may separate the measure
(``S1-D3:760``). Names
that don't follow this convention keep their name as the pair and an empty measure.
``wavelength_columns()`` finds each pair's channel per wavelength, for every stage that combines a
pair's wavelengths (Beer–Lambert, quality).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

HB_MEASURES = ("hbo", "hbr", "hbt")
_HB_LABELS = {"hbo": "HbO", "hbr": "HbR", "hbt": "HbT"}

# also "S1-D1:760" (the XDF NIRS metadata's example label) and "S1 - D1 760"
_CHANNEL_NAME = re.compile(r"^S(\d+)\s*[_-]\s*D(\d+)\s*[:\s]\s*(.+)$", re.IGNORECASE)
_PAIR = re.compile(r"^S(\d+)[_-]D(\d+)$", re.IGNORECASE)
_WAVELENGTH = re.compile(r"^(\d+(?:\.\d+)?)\s*(?:nm)?$", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class ChannelInfo:
    """One column of a values array.

    - ``index``: the column in the values array.
    - ``name``: the name as the source gives it.
    - ``pair``: the normalised source–detector pair (``"S1_D3"``), or the name itself when it
      doesn't parse.
    - ``measure``: a wavelength in nm formatted with ``:g`` (``"760"``), ``"hbo"``, ``"hbr"`` or
      ``"hbt"``, or ``""`` when the name doesn't parse.
    """

    index: int
    name: str
    pair: str
    measure: str

    @property
    def wavelength_nm(self) -> float | None:
        """Return the wavelength in nm, or None when the measure isn't a wavelength."""
        if self.measure in ("", *HB_MEASURES):
            return None
        return float(self.measure)


def describe_channels(names: Sequence[str]) -> tuple[ChannelInfo, ...]:
    """Return a ``ChannelInfo`` per name, in order, with ``index`` the position in ``names``."""
    return tuple(_describe(index, name) for index, name in enumerate(names))


def _describe(index: int, name: str) -> ChannelInfo:
    match = _CHANNEL_NAME.match(name.strip())
    if match is None:
        return ChannelInfo(index, name, name, "")
    source, detector, measure_text = match.groups()
    measure = _measure(measure_text.strip())
    if measure is None:
        return ChannelInfo(index, name, name, "")
    return ChannelInfo(index, name, pair_name(int(source), int(detector)), measure)


def _measure(text: str) -> str | None:
    wavelength = _WAVELENGTH.match(text)
    if wavelength is not None:
        return f"{float(wavelength.group(1)):g}"
    if text.lower() in HB_MEASURES:
        return text.lower()
    return None


def pair_name(source: int, detector: int) -> str:
    """Return the pair name for 1-based optode numbers: ``(1, 3)`` gives ``"S1_D3"``."""
    return f"S{source}_D{detector}"


def parse_pair(pair: str) -> tuple[int, int] | None:
    """Return ``(source, detector)`` for a pair name such as ``"S1_D3"``; None if it isn't one."""
    match = _PAIR.match(pair.strip())
    if match is None:
        return None
    return int(match.group(1)), int(match.group(2))


def pairs(channels: Sequence[ChannelInfo]) -> list[str]:
    """Return the distinct pairs in stream order; unparsed channels count as their own pair."""
    return list(dict.fromkeys(channel.pair for channel in channels))


def measures(channels: Sequence[ChannelInfo]) -> list[str]:
    """Return the distinct measures in stream order (``""`` for unparsed channels)."""
    return list(dict.fromkeys(channel.measure for channel in channels))


def wavelengths(channels: Sequence[ChannelInfo]) -> list[float]:
    """Return the distinct wavelengths in nm, in stream order."""
    found = (channel.wavelength_nm for channel in channels)
    return list(dict.fromkeys(nm for nm in found if nm is not None))


def measure_label(measure: str) -> str:
    """Return the measure as the user sees it: ``"760 nm"``, ``"HbO"``; ``"other"`` for ``""``."""
    if measure == "":
        return "other"
    if measure in _HB_LABELS:
        return _HB_LABELS[measure]
    return f"{measure} nm"


@dataclass(frozen=True, slots=True, eq=False)
class WavelengthColumns:
    """Where each pair's channel at each wavelength sits in a sequence of channels.

    - ``pairs``: the pairs that have wavelength channels, in stream order.
    - ``wavelengths_nm``: in stream order.
    - ``columns``: ``(n_wavelengths, n_pairs)`` int, read-only; ``columns[w, p]`` is the position
      of pair ``p``'s channel at wavelength ``w`` in the sequence (not ``ChannelInfo.index``).
    """

    pairs: tuple[str, ...]
    wavelengths_nm: tuple[float, ...]
    columns: np.ndarray

    def __post_init__(self) -> None:
        object.__setattr__(self, "pairs", tuple(self.pairs))
        object.__setattr__(self, "wavelengths_nm", tuple(self.wavelengths_nm))
        columns = np.array(self.columns, dtype=np.intp)
        columns.flags.writeable = False
        object.__setattr__(self, "columns", columns)


def wavelength_columns(channels: Sequence[ChannelInfo]) -> WavelengthColumns:
    """Return the pair × wavelength layout of the channels that have a wavelength; skip the others.

    Raise ``ValueError`` when a pair's wavelength appears twice, or when a pair lacks a wavelength
    another pair has.
    """
    position: dict[tuple[str, float], int] = {}
    for column, channel in enumerate(channels):
        if channel.wavelength_nm is None:
            continue
        key = (channel.pair, channel.wavelength_nm)
        if key in position:
            raise ValueError(f"{channel.name} appears twice; keep one channel per name")
        position[key] = column
    found = wavelengths(channels)
    pair_names = list(dict.fromkeys(pair for pair, _ in position))
    for pair in pair_names:
        for nm in found:
            if (pair, nm) not in position:
                raise ValueError(f"Pair {pair} has no {nm:g} nm channel")
    columns = [[position[pair, nm] for pair in pair_names] for nm in found]
    return WavelengthColumns(
        tuple(pair_names),
        tuple(found),
        np.array(columns, dtype=np.intp).reshape(len(found), len(pair_names)),
    )
