"""Reader for Homer ``.nirs`` files (MATLAB files with ``d``, ``t``, ``s`` and ``SD``).

- ``d (n, m)``: raw intensities; ``t (n, 1)``: times in s; ``s (n, k)``: one column per condition,
  > 0 at the samples where a trigger starts.
- ``SD.MeasList (m, 4)``: per column of ``d``, the source, the detector, an unused field and the
  1-based index into ``SD.Lambda`` (nm).
- Positions: ``SD.SrcPos3D``/``SD.DetPos3D`` when present, else ``SD.SrcPos``/``SD.DetPos``, in
  ``SD.SpatialUnit``.
- ``CondNames (1, k)``: optional condition names.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from pathlib import Path

import numpy as np
from scipy.io import loadmat
from scipy.io.matlab import mat_struct

from fnirs_analyses.core.channels import describe_channels, pair_name
from fnirs_analyses.core.montage import Montage, millimetres_per
from fnirs_analyses.core.recording import Recording, sfreq_from_times
from fnirs_analyses.core.triggers import Trigger
from fnirs_analyses.formats.conditions import condition_values

logger = logging.getLogger(__name__)

_VARIABLES = ("d", "t", "s", "SD")
_PROBE_FIELDS = ("Lambda", "MeasList", "SrcPos", "DetPos")


def read_nirs(path: str | os.PathLike[str]) -> Recording:
    """Return the recording in a Homer ``.nirs`` file, on the file's clock."""
    path = Path(path)
    contents = loadmat(path, squeeze_me=False, struct_as_record=False)
    for variable in _VARIABLES:
        if variable not in contents:
            raise ValueError(
                f"{path.name} has no '{variable}'; a .nirs file needs {', '.join(_VARIABLES)}"
            )
    probe = contents["SD"][0, 0]
    for field in _PROBE_FIELDS:
        if field not in probe._fieldnames:
            raise ValueError(
                f"{path.name}: SD has no '{field}'; it needs {', '.join(_PROBE_FIELDS)}"
            )

    times = np.asarray(contents["t"], dtype=np.float64).ravel()
    measurements = np.asarray(probe.MeasList).astype(int)
    wavelengths_nm = np.asarray(probe.Lambda, dtype=np.float64).ravel()
    names = [
        f"{pair_name(source, detector)} {wavelengths_nm[wavelength - 1]:g}"
        for source, detector, _, wavelength in measurements
    ]
    triggers, stim_names = _triggers(contents, times, path.name)
    return Recording(
        name=path.name,
        times=times,
        intensities=contents["d"],
        channels=describe_channels(names),
        sfreq=sfreq_from_times(times),
        triggers=triggers,
        stim_names=stim_names,
        montage=_montage(probe, measurements, path.name),
    )


def _triggers(
    contents: Mapping[str, object], times: np.ndarray, file_name: str
) -> tuple[tuple[Trigger, ...], dict[int, str]]:
    stims = np.asarray(contents["s"], dtype=np.float64)
    n_conditions = stims.shape[1]
    names = _condition_names(contents.get("CondNames"), n_conditions)
    values, stim_names = condition_values(
        [(column + 1, names[column]) for column in range(n_conditions)], file_name
    )
    rows, columns = np.nonzero(stims > 0)
    triggers = tuple(
        Trigger(float(times[row]), values[column])
        for row, column in zip(rows, columns, strict=True)
    )
    return triggers, stim_names


def _condition_names(names: object, n_conditions: int) -> list[str]:
    found = [] if names is None else [_text(name) for name in np.asarray(names).ravel()]
    return [
        found[column] if column < len(found) and found[column] else str(column + 1)
        for column in range(n_conditions)
    ]


def _montage(probe: mat_struct, measurements: np.ndarray, file_name: str) -> Montage | None:
    unit = _text(probe.SpatialUnit) if "SpatialUnit" in probe._fieldnames else ""
    if not unit:
        logger.warning("%s has no SD.SpatialUnit; reading it without optode positions", file_name)
        return None
    try:
        scale = millimetres_per(unit)
    except ValueError as error:
        logger.warning("%s: %s; reading it without optode positions", file_name, error)
        return None
    pairs = dict.fromkeys(pair_name(source, detector) for source, detector, *_ in measurements)
    return Montage(
        name=f"positions from {file_name}",
        sources=tuple(map(tuple, _positions(probe, "SrcPos") * scale)),
        detectors=tuple(map(tuple, _positions(probe, "DetPos") * scale)),
        pairs=tuple(pairs),
    )


def _positions(probe: mat_struct, field: str) -> np.ndarray:
    positions_3d = getattr(probe, f"{field}3D", None)
    if positions_3d is not None and np.size(positions_3d):
        return np.asarray(positions_3d, dtype=np.float64)
    return np.asarray(getattr(probe, field), dtype=np.float64)


def _text(value: object) -> str:
    items = np.asarray(value).ravel()
    return str(items[0]).strip() if items.size else ""
