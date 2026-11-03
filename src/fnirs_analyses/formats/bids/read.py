"""Read a recording from a BIDS dataset.

Samples, channels and the rate come from the SNIRF; everything else from the BIDS files around it:

- markers from ``events.tsv`` (``onset`` and ``value`` only), at ``first sample time + onset`` so
  they are on the file's clock like the samples;
- positions from ``optodes.tsv`` with the ``NIRSCoordinateUnits`` of ``coordsystem.json``, in mm;
- the age from the subject's ``participants.tsv`` row (``n/a`` is unknown).

Missing BIDS files are first written from the SNIRF (``write.complete_recording``), so opening a
recording can write into its dataset.
"""

from __future__ import annotations

import json
import logging
import os
import re
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from fnirs_analyses.core.channels import ChannelInfo, pair_name, parse_pair
from fnirs_analyses.core.events import Marker
from fnirs_analyses.core.montage import Montage, millimetres_per
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.formats.bids.paths import (
    RECORDING_SUFFIX,
    coordsystem_of,
    dataset_root,
    find_sidecar,
    parse_name,
)
from fnirs_analyses.formats.bids.tsv import MISSING, read_tsv
from fnirs_analyses.formats.bids.write import complete_recording
from fnirs_analyses.formats.snirf import read_snirf

logger = logging.getLogger(__name__)

_OPTODE = re.compile(r"^([SD])0*(\d+)$", re.IGNORECASE)


def read_bids_recording(path: str | os.PathLike[str]) -> Recording:
    """Return the recording at ``path`` inside a dataset, after writing its missing BIDS files."""
    path = Path(path)
    dataset_root(path)  # raises for a file in no dataset
    if not path.name.endswith("_" + RECORDING_SUFFIX):
        raise ValueError(f"{path.name} is not a BIDS NIRS recording (…_{RECORDING_SUFFIX})")
    snirf = read_snirf(path)
    complete_recording(path, snirf)
    events = find_sidecar(path, "events.tsv")
    return replace(
        snirf,
        markers=read_markers(events, float(snirf.times[0])) if events else (),
        montage=read_montage(path, snirf.channels),
        participant_age_years=read_age(path),
    )


def read_markers(events: Path, first_time: float) -> tuple[Marker, ...]:
    """Return the markers in ``events.tsv``; rows whose value is ``n/a`` are skipped."""
    columns, rows = read_tsv(events)
    if "onset" not in columns or "value" not in columns:
        raise ValueError(f"{events} needs the columns onset and value; it has {columns}")
    return tuple(
        Marker(first_time + float(row["onset"]), row["value"])
        for row in rows
        if row["value"] != MISSING
    )


def read_montage(
    recording: Path, channels: Sequence[ChannelInfo], optodes: Path | None = None
) -> Montage | None:
    """Return the positions of the pairs in ``channels`` from the optode files that apply to
    ``recording``, else from ``optodes`` (with its ``coordsystem.json`` next to it); None without
    usable ones."""
    found = find_sidecar(recording, "optodes.tsv")
    if found is not None:
        return read_optodes(found, find_sidecar(recording, "coordsystem.json"), channels)
    if optodes is not None:
        coordsystem = coordsystem_of(Path(optodes))
        return read_optodes(Path(optodes), coordsystem if coordsystem.is_file() else None, channels)
    return None


def read_optodes(
    optodes: Path, coordsystem: Path | None, channels: Sequence[ChannelInfo]
) -> Montage | None:
    """Return the positions in ``optodes`` of the pairs in ``channels``, or None when they can't
    be used (no ``coordsystem`` with the units, or gaps in the numbering)."""
    if coordsystem is None:
        logger.warning("%s has no coordsystem.json with its units; no positions", optodes.name)
        return None
    unit = json.loads(coordsystem.read_text(encoding="utf-8")).get("NIRSCoordinateUnits", "")
    scale = millimetres_per(str(unit))
    positions: dict[str, dict[int, tuple[float, float, float]]] = {"S": {}, "D": {}}
    for row in read_tsv(optodes)[1]:
        match = _OPTODE.match(row["name"])
        if match is None or MISSING in (row["x"], row["y"], row["z"]):
            continue
        xyz = tuple(float(row[axis]) * scale for axis in ("x", "y", "z"))
        positions[match.group(1).upper()][int(match.group(2))] = xyz
    sources, detectors = positions["S"], positions["D"]
    if any(sorted(found) != list(range(1, len(found) + 1)) for found in (sources, detectors)):
        logger.warning("%s doesn't number its optodes S1…/D1… without gaps; no positions", optodes)
        return None
    pairs = []
    for channel in channels:
        source, detector = parse_pair(channel.pair) or (0, 0)
        if source in sources and detector in detectors:
            pairs.append(pair_name(source, detector))
    return Montage(
        sources=tuple(sources[k] for k in sorted(sources)),
        detectors=tuple(detectors[k] for k in sorted(detectors)),
        pairs=tuple(dict.fromkeys(pairs)),
    )


def read_participant(recording: Path) -> dict[str, str] | None:
    """Return the subject's ``participants.tsv`` row, or None when it has none."""
    participants = dataset_root(recording) / "participants.tsv"
    if not participants.is_file():
        return None
    subject = "sub-" + parse_name(recording.name)[0]["sub"]
    return next(
        (row for row in read_tsv(participants)[1] if row.get("participant_id") == subject), None
    )


def read_age(recording: Path) -> int | None:
    """Return the age in years from the subject's ``participants.tsv`` row, or None."""
    row = read_participant(recording)
    age = MISSING if row is None else row.get("age", MISSING)
    return None if age == MISSING else round(float(age))
