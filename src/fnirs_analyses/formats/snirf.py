"""Reader for SNIRF files (HDF5); incremental writing lives in snirf_writer.py.

What is read, from the group ``nirs`` (or ``nirs1``):

- ``data1/time (n,)`` and ``data1/dataTimeSeries (n, m)``. Only the raw-intensity columns are
  kept: those whose ``measurementList<k>`` has ``dataType`` 1 or ``dataTypeLabel`` "RAW". Files
  exported with processed columns (dOD, HbO, HbR) next to the raw ones are fine.
- ``probe/wavelengths`` (nm), and ``probe/sourcePos3D``/``detectorPos3D`` in
  ``metaDataTags/LengthUnit``.
- ``stim<k>``: ``name`` and ``data`` rows of onset (s), duration (s) and amplitude; rows with
  amplitude > 0 are markers, valued by the condition rule (``conditions.py``).

Scalars are often stored as 1-element arrays and strings as bytes; ``_text`` and ``_integer``
accept both.
"""

from __future__ import annotations

import logging
import os
import re
from datetime import datetime
from pathlib import Path

import h5py
import numpy as np

from fnirs_analyses.core.channels import describe_channels, pair_name
from fnirs_analyses.core.events import Marker
from fnirs_analyses.core.montage import Montage, millimetres_per
from fnirs_analyses.core.recording import Recording, sfreq_from_times
from fnirs_analyses.formats.conditions import condition_values

logger = logging.getLogger(__name__)

RAW_DATA_TYPE = 1
_MEASUREMENT = re.compile(r"measurementList(\d+)")
_STIM = re.compile(r"stim(\d+)")


def read_snirf(path: str | os.PathLike[str]) -> Recording:
    """Return the raw-intensity recording in a SNIRF file, on the file's clock."""
    path = Path(path)
    with h5py.File(path, "r") as file:
        nirs = _nirs_group(file, path.name)
        data = _child(nirs, "data1", path.name)
        times = np.asarray(_child(data, "time", path.name)[()], dtype=np.float64)
        series = np.asarray(_child(data, "dataTimeSeries", path.name)[()], dtype=np.float64)
        if times.shape != (len(series),):
            raise ValueError(
                f"{path.name}: data1/time has shape {times.shape} for {len(series)} samples; "
                "only one time per sample is supported"
            )
        columns, optodes, wavelength_indices = _raw_columns(data, path.name)
        probe = _child(nirs, "probe", path.name)
        wavelengths_nm = np.asarray(probe["wavelengths"][()], dtype=np.float64).ravel()
        names = [
            f"{pair_name(source, detector)} {wavelengths_nm[index - 1]:g}"
            for (source, detector), index in zip(optodes, wavelength_indices, strict=True)
        ]
        markers = _markers(nirs, path.name)
        names = [
            (
                _text(data[f"measurementList{column + 1}/channelName"], trim=False)
                if f"measurementList{column + 1}/channelName" in data
                else name
            )
            for column, name in zip(columns, names, strict=True)
        ]
        montage = _montage(nirs, optodes, path.name)
        rate = (
            float(nirs["metaDataTags/SamplingRate"][()])
            if "metaDataTags/SamplingRate" in nirs
            else sfreq_from_times(times)
        )
    return Recording(
        name=path.name,
        times=times,
        intensities=series[:, columns],
        channels=describe_channels(names),
        sfreq=rate,
        markers=markers,
        montage=montage,
    )


def read_measurement_time(path: str | os.PathLike[str]) -> datetime | None:
    """Return the ``MeasurementDate`` and ``MeasurementTime`` tags as a datetime; None when either
    is missing, ``unknown`` or unreadable."""
    path = Path(path)
    with h5py.File(path, "r") as file:
        tags = _nirs_group(file, path.name).get("metaDataTags")
        if tags is None or "MeasurementDate" not in tags or "MeasurementTime" not in tags:
            return None
        text = f"{_text(tags['MeasurementDate'])}T{_text(tags['MeasurementTime'])}"
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _nirs_group(file: h5py.File, file_name: str) -> h5py.Group:
    for name in ("nirs", "nirs1"):
        if name in file:
            return file[name]
    raise ValueError(f"{file_name} has no 'nirs' group; is it a SNIRF file?")


def _child(group: h5py.Group, name: str, file_name: str) -> h5py.Group | h5py.Dataset:
    if name not in group:
        raise ValueError(f"{file_name}: {group.name} has no '{name}'")
    return group[name]


def _numbered(group: h5py.Group, pattern: re.Pattern[str]) -> list[tuple[int, h5py.Group]]:
    """Return the children named like ``pattern`` as ``(k, child)``, sorted by k as a number."""
    found = [(pattern.fullmatch(name), name) for name in group]
    return sorted((int(match.group(1)), group[name]) for match, name in found if match)


def _raw_columns(
    data: h5py.Group, file_name: str
) -> tuple[list[int], list[tuple[int, int]], list[int]]:
    """Return the raw columns' indices, their ``(source, detector)`` and wavelength indices."""
    if any(name.startswith("measurementLists") for name in data):
        raise ValueError(
            f"{file_name} stores its channels as measurementLists, which is not supported; "
            "export it with one measurementList<k> group per column"
        )
    columns, optodes, wavelength_indices = [], [], []
    for number, measurement in _numbered(data, _MEASUREMENT):
        if _is_raw(measurement):
            columns.append(number - 1)
            optodes.append(
                (_integer(measurement["sourceIndex"]), _integer(measurement["detectorIndex"]))
            )
            wavelength_indices.append(_integer(measurement["wavelengthIndex"]))
    if not columns:
        raise ValueError(f"{file_name} has no raw-intensity columns (dataType 1 or label RAW)")
    return columns, optodes, wavelength_indices


def _is_raw(measurement: h5py.Group) -> bool:
    if _integer(measurement["dataType"]) == RAW_DATA_TYPE:
        return True
    label = measurement.get("dataTypeLabel")
    return label is not None and _text(label).upper() == "RAW"


def _markers(nirs: h5py.Group, file_name: str) -> tuple[Marker, ...]:
    stims = _numbered(nirs, _STIM)
    values = condition_values(
        [(number, _text(stim["name"]) if "name" in stim else "") for number, stim in stims],
        file_name,
    )
    return tuple(
        Marker(onset, value)
        for (_, stim), value in zip(stims, values, strict=True)
        if "data" in stim
        for onset in _onsets(stim["data"], file_name)
    )


def _onsets(data: h5py.Dataset, file_name: str) -> list[float]:
    """Return the onsets in s of the rows with amplitude > 0."""
    rows = np.atleast_2d(np.asarray(data[()], dtype=np.float64))
    if rows.size == 0:
        return []
    if rows.shape[1] < 3:
        raise ValueError(
            f"{file_name}: stim data has {rows.shape[1]} columns; expected onset, duration, "
            "amplitude"
        )
    return [float(onset) for onset in rows[rows[:, 2] > 0, 0]]


def _montage(nirs: h5py.Group, optodes: list[tuple[int, int]], file_name: str) -> Montage | None:
    probe = nirs["probe"]
    unit_path = "metaDataTags/LengthUnit"
    if unit_path not in nirs or "sourcePos3D" not in probe or "detectorPos3D" not in probe:
        logger.warning(
            "%s has no 3D optode positions or no LengthUnit; reading it without positions",
            file_name,
        )
        return None
    try:
        scale = millimetres_per(_text(nirs[unit_path]))
    except ValueError as error:
        logger.warning("%s: %s; reading it without optode positions", file_name, error)
        return None
    sources = np.asarray(probe["sourcePos3D"][()], dtype=np.float64) * scale
    detectors = np.asarray(probe["detectorPos3D"][()], dtype=np.float64) * scale
    return Montage(
        sources=tuple(map(tuple, sources)),
        detectors=tuple(map(tuple, detectors)),
        pairs=tuple(dict.fromkeys(pair_name(source, detector) for source, detector in optodes)),
    )


def _text(dataset: h5py.Dataset, *, trim: bool = True) -> str:
    """Return a string stored as str, bytes, or a 1-element array of either."""
    value = dataset[()]
    if isinstance(value, np.ndarray):
        value = value.ravel()[0]
    if isinstance(value, bytes):
        value = value.decode("utf-8")
    return str(value).strip() if trim else str(value)


def _integer(dataset: h5py.Dataset) -> int:
    """Return an integer stored as a scalar or a 1-element array."""
    return int(np.asarray(dataset[()]).ravel()[0])
