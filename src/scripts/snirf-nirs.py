#!/usr/bin/env python3
"""Convert SNIRF continuous-wave data to a legacy Homer ``.nirs`` file.

Turbo-Satori's simulation mode expects raw wavelength/intensity measurements.
Consequently, this converter selects only CW-amplitude/RAW measurements from a
SNIRF data block.  A concentration-only SNIRF file (HbO/HbR) cannot be used as
the source for this conversion.

Examples
--------
Convert one file, writing next to the input file::

    python src/scripts/snirf-nirs.py recording.snirf

Choose the output path explicitly::

    python src/scripts/snirf-nirs.py recording.snirf recording.nirs
"""

from __future__ import annotations

import argparse
import re
import sys
import warnings
from pathlib import Path
from typing import Any

import h5py
import numpy as np

from scipy.io import savemat


_RAW_LABELS = {
    "amplitude",
    "cw amplitude",
    "cw_amplitude",
    "raw",
    "raw intensity",
    "raw_intensity",
}


def _indexed_groups(parent: h5py.Group, prefix: str) -> list[h5py.Group]:
    """Return ``prefix1``, ``prefix2``, ... groups in numeric order."""
    pattern = re.compile(rf"^{re.escape(prefix)}(\d+)$", re.IGNORECASE)
    matches: list[tuple[int, h5py.Group]] = []
    for name, item in parent.items():
        match = pattern.fullmatch(name)
        if match and isinstance(item, h5py.Group):
            matches.append((int(match.group(1)), item))
    return [item for _, item in sorted(matches, key=lambda pair: pair[0])]


def _as_scalar(value: Any, default: Any = None) -> Any:
    """Extract a scalar from a scalar or one-element HDF5/NumPy value."""
    if value is None:
        return default
    if isinstance(value, h5py.Dataset):
        value = value[()]
    array = np.asarray(value)
    if array.size == 0:
        return default
    return array.reshape(-1)[0]


def _as_text(value: Any, default: str = "") -> str:
    value = _as_scalar(value, default)
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _field(group: h5py.Group, name: str, default: Any = None) -> Any:
    """Read a SNIRF field stored as either a dataset or an attribute."""
    if name in group:
        return _as_scalar(group[name], default)
    if name in group.attrs:
        return _as_scalar(group.attrs[name], default)
    return default


def _select_nirs_group(file: h5py.File, requested: str | None) -> h5py.Group:
    candidates = {
        name: item
        for name, item in file.items()
        if re.fullmatch(r"nirs\d*", name, re.IGNORECASE)
        and isinstance(item, h5py.Group)
    }
    if not candidates:
        raise ValueError("The input has no top-level nirs or nirs# group")

    if requested is not None:
        requested = requested.strip("/")
        if requested not in candidates:
            choices = ", ".join(sorted(candidates))
            raise ValueError(f"SNIRF group {requested!r} was not found; choose one of: {choices}")
        return candidates[requested]

    if len(candidates) > 1:
        choices = ", ".join(sorted(candidates))
        raise ValueError(
            "The input contains multiple SNIRF recordings "
            f"({choices}); select one with --nirs-group"
        )
    return next(iter(candidates.values()))


def _select_data_group(nirs: h5py.Group, data_block: int) -> h5py.Group:
    name = f"data{data_block}"
    if name not in nirs or not isinstance(nirs[name], h5py.Group):
        choices = ", ".join(
            group.name.rsplit("/", 1)[-1] for group in _indexed_groups(nirs, "data")
        )
        raise ValueError(f"SNIRF data block {name!r} was not found; available: {choices or 'none'}")
    data_group = nirs[name]
    if "dataTimeSeries" not in data_group or "time" not in data_group:
        raise ValueError(f"{data_group.name} must contain dataTimeSeries and time")
    return data_group


def _measurement_rows(
    data_group: h5py.Group, n_columns: int, n_wavelengths: int
) -> tuple[np.ndarray, list[int]]:
    measurements = _indexed_groups(data_group, "measurementList")
    if len(measurements) != n_columns:
        raise ValueError(
            f"{data_group.name} has {n_columns} data columns but "
            f"{len(measurements)} measurementList entries"
        )

    parsed: list[tuple[int, int, int, int | None, str]] = []
    for measurement in measurements:
        source = int(_field(measurement, "sourceIndex", 0))
        detector = int(_field(measurement, "detectorIndex", 0))
        wavelength = int(_field(measurement, "wavelengthIndex", 0))
        data_type_value = _field(measurement, "dataType")
        data_type = int(data_type_value) if data_type_value is not None else None
        label = _as_text(_field(measurement, "dataTypeLabel", "")).strip().casefold()
        parsed.append((source, detector, wavelength, data_type, label))

    selected = [
        index
        for index, (source, detector, wavelength, data_type, label) in enumerate(parsed)
        if source > 0
        and detector > 0
        and 1 <= wavelength <= n_wavelengths
        and (data_type == 1 or label in _RAW_LABELS)
    ]

    # Some older exporters omit dataType and dataTypeLabel. If every entry is
    # otherwise a wavelength measurement, it is safe to interpret the block as
    # raw intensity. Do not apply this fallback to mixed/processed blocks.
    valid_wavelength_entries = [
        index
        for index, (source, detector, wavelength, _, _) in enumerate(parsed)
        if source > 0 and detector > 0 and 1 <= wavelength <= n_wavelengths
    ]
    labels_absent = all(not label for *_, label in parsed)
    types_unspecified = all(data_type in {None, 99999} for *_, data_type, _ in parsed)
    if (
        not selected
        and len(valid_wavelength_entries) == len(parsed)
        and labels_absent
        and types_unspecified
    ):
        warnings.warn(
            "measurement data types are missing; treating all wavelength "
            "measurements as raw intensity",
            stacklevel=2,
        )
        selected = valid_wavelength_entries

    if not selected:
        labels = sorted({label for *_, label in parsed if label})
        details = f" Found data type labels: {', '.join(labels)}." if labels else ""
        raise ValueError(
            "No raw CW-amplitude measurements were found. Turbo-Satori simulation requires "
            "an unprocessed/raw SNIRF recording, not an HbO/HbR-only file." + details
        )

    rows = np.asarray(
        [[parsed[index][0], parsed[index][1], 1, parsed[index][2]] for index in selected],
        dtype=np.int32,
    )
    return rows, selected


def _read_position(probe: h5py.Group, stem: str, count: int) -> np.ndarray:
    """Read source/detector positions and normalize them to three columns."""
    for suffix in ("Pos3D", "Pos2D"):
        name = f"{stem}{suffix}"
        if name not in probe:
            continue
        positions = np.asarray(probe[name][()], dtype=np.float64)
        if positions.ndim != 2 or positions.shape[0] < count:
            raise ValueError(f"{probe.name}/{name} does not contain {count} valid rows")
        positions = positions[:count]
        if positions.shape[1] == 2:
            positions = np.column_stack((positions, np.zeros(count, dtype=np.float64)))
        elif positions.shape[1] != 3:
            raise ValueError(f"{probe.name}/{name} must have two or three columns")
        return positions

    warnings.warn(
        f"probe {stem.lower()} positions are missing; writing zero-valued positions",
        stacklevel=2,
    )
    return np.zeros((count, 3), dtype=np.float64)


def _read_length_unit(nirs: h5py.Group) -> str:
    metadata = nirs.get("metaDataTags")
    if isinstance(metadata, h5py.Group):
        if "LengthUnit" in metadata:
            return _as_text(metadata["LengthUnit"], "mm")
        if "LengthUnit" in metadata.attrs:
            return _as_text(metadata.attrs["LengthUnit"], "mm")
    return "mm"


def _nearest_sample(time: np.ndarray, onset: float) -> int:
    insertion = int(np.searchsorted(time, onset, side="left"))
    if insertion <= 0:
        return 0
    if insertion >= len(time):
        return len(time) - 1
    before = insertion - 1
    return before if onset - time[before] <= time[insertion] - onset else insertion


def _read_stimuli(nirs: h5py.Group, time: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    stimulus_groups = _indexed_groups(nirs, "stim")
    stimulus = np.zeros((len(time), len(stimulus_groups)), dtype=np.float64)
    names = np.empty((1, len(stimulus_groups)), dtype=object)

    for condition, group in enumerate(stimulus_groups):
        names[0, condition] = _as_text(group.get("name"), str(condition + 1))
        if "data" not in group:
            continue
        events = np.asarray(group["data"][()], dtype=np.float64)
        if events.size == 0:
            continue
        if events.ndim == 1:
            events = events.reshape(1, -1)
        if events.shape[1] < 1:
            continue
        for event in events:
            onset = float(event[0])
            if not np.isfinite(onset):
                continue
            if onset < time[0] or onset > time[-1]:
                warnings.warn(
                    f"ignoring stimulus onset {onset:g}s outside the recorded time range",
                    stacklevel=2,
                )
                continue
            amplitude = float(event[2]) if event.size >= 3 else 1.0
            if np.isfinite(amplitude):
                stimulus[_nearest_sample(time, onset), condition] += amplitude

    return stimulus, names


def _read_auxiliary(nirs: h5py.Group, time: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    columns: list[np.ndarray] = []
    names: list[str] = []
    for aux_index, group in enumerate(_indexed_groups(nirs, "aux"), start=1):
        if "dataTimeSeries" not in group:
            continue
        values = np.asarray(group["dataTimeSeries"][()], dtype=np.float64)
        if values.ndim == 1:
            values = values[:, np.newaxis]
        if values.ndim != 2:
            raise ValueError(f"{group.name}/dataTimeSeries must be one- or two-dimensional")

        if "time" in group:
            aux_time = np.asarray(group["time"][()], dtype=np.float64).reshape(-1)
        elif values.shape[0] == len(time):
            aux_time = time
        else:
            raise ValueError(f"{group.name} has a different sample count and no time dataset")
        if len(aux_time) != values.shape[0]:
            raise ValueError(f"{group.name} time and data lengths differ")
        if len(aux_time) > 1 and np.any(np.diff(aux_time) <= 0):
            raise ValueError(f"{group.name}/time must be strictly increasing")

        base_name = _as_text(group.get("name"), f"aux{aux_index}")
        for column in range(values.shape[1]):
            if len(aux_time) == len(time) and np.array_equal(aux_time, time):
                aligned = values[:, column]
            elif len(aux_time) == 1:
                aligned = np.full(len(time), values[0, column], dtype=np.float64)
            else:
                aligned = np.interp(time, aux_time, values[:, column])
            columns.append(aligned)
            names.append(base_name if values.shape[1] == 1 else f"{base_name}_{column + 1}")

    auxiliary = np.column_stack(columns) if columns else np.empty((len(time), 0))
    aux_names = np.asarray(names, dtype=object).reshape(1, -1)
    return auxiliary, aux_names


def convert_snirf_to_nirs(
    input_path: Path,
    output_path: Path,
    *,
    nirs_group_name: str | None = None,
    data_block: int = 1,
    overwrite: bool = False,
) -> dict[str, int]:
    """Convert one SNIRF recording and return a short conversion summary."""
    input_path = input_path.resolve()
    output_path = output_path.resolve()
    if not input_path.is_file():
        raise FileNotFoundError(f"Input file does not exist: {input_path}")
    if input_path == output_path:
        raise ValueError("Input and output paths must be different")
    if output_path.exists() and not overwrite:
        raise FileExistsError(
            f"Output already exists: {output_path} (use --overwrite to replace it)"
        )

    with h5py.File(input_path, "r") as file:
        nirs = _select_nirs_group(file, nirs_group_name)
        data_group = _select_data_group(nirs, data_block)

        data = np.asarray(data_group["dataTimeSeries"][()], dtype=np.float64)
        time = np.asarray(data_group["time"][()], dtype=np.float64).reshape(-1)
        if data.ndim != 2:
            raise ValueError(f"{data_group.name}/dataTimeSeries must be two-dimensional")
        if data.shape[0] != len(time):
            raise ValueError("dataTimeSeries rows and time samples differ")
        if len(time) == 0:
            raise ValueError("The selected SNIRF data block is empty")
        if not np.all(np.isfinite(time)) or (len(time) > 1 and np.any(np.diff(time) <= 0)):
            raise ValueError("SNIRF time values must be finite and strictly increasing")

        if "probe" not in nirs or not isinstance(nirs["probe"], h5py.Group):
            raise ValueError(f"{nirs.name} has no probe group")
        probe = nirs["probe"]
        if "wavelengths" not in probe:
            raise ValueError(f"{probe.name} has no wavelengths dataset")
        wavelengths = np.asarray(probe["wavelengths"][()], dtype=np.float64).reshape(-1)
        if wavelengths.size == 0:
            raise ValueError("The SNIRF probe has no wavelengths")

        measurement_list, selected_columns = _measurement_rows(
            data_group, data.shape[1], len(wavelengths)
        )
        raw_data = data[:, selected_columns]
        n_sources = int(measurement_list[:, 0].max())
        n_detectors = int(measurement_list[:, 1].max())
        source_positions = _read_position(probe, "source", n_sources)
        detector_positions = _read_position(probe, "detector", n_detectors)
        stimulus, condition_names = _read_stimuli(nirs, time)
        auxiliary, aux_names = _read_auxiliary(nirs, time)

        spatial_unit = _read_length_unit(nirs)
        sd = {
            "Lambda": wavelengths.reshape(1, -1),
            "SrcPos": source_positions,
            "DetPos": detector_positions,
            "SrcPos3D": source_positions,
            "DetPos3D": detector_positions,
            "MeasList": measurement_list,
            "MeasListAct": np.ones((len(measurement_list), 1), dtype=np.int8),
            "nSrcs": n_sources,
            "nDets": n_detectors,
            "SpatialUnit": spatial_unit,
        }

        matlab_data = {
            "d": raw_data,
            "t": time.reshape(-1, 1),
            "s": stimulus,
            "SD": sd,
            "ml": measurement_list,
            "aux": auxiliary,
            "CondNames": condition_names,
            "auxNames": aux_names,
        }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    savemat(
        output_path,
        matlab_data,
        appendmat=False,
        format="5",
        do_compression=True,
        long_field_names=True,
        oned_as="column",
    )
    return {
        "samples": len(time),
        "measurements": len(selected_columns),
        "conditions": stimulus.shape[1],
        "aux_channels": auxiliary.shape[1],
    }


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Convert raw CW-amplitude data from SNIRF to legacy Homer/NIRS format."
    )
    parser.add_argument("input", type=Path, help="input .snirf file")
    parser.add_argument(
        "output",
        type=Path,
        nargs="?",
        help="output .nirs file (default: input name with a .nirs suffix)",
    )
    parser.add_argument(
        "--nirs-group",
        help=(
            "top-level SNIRF group to convert when the file contains more "
            "than one (for example nirs1)"
        ),
    )
    parser.add_argument(
        "--data-block",
        type=int,
        default=1,
        metavar="N",
        help="SNIRF data block number to convert (default: 1)",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="replace the output file if it already exists",
    )
    args = parser.parse_args(argv)
    if args.data_block < 1:
        parser.error("--data-block must be at least 1")
    return args


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    output = args.output or args.input.with_suffix(".nirs")
    if output.suffix.lower() != ".nirs":
        output = output.with_suffix(".nirs")

    try:
        summary = convert_snirf_to_nirs(
            args.input,
            output,
            nirs_group_name=args.nirs_group,
            data_block=args.data_block,
            overwrite=args.overwrite,
        )
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    print(f"Wrote {output.resolve()}")
    print(
        f"  {summary['samples']} samples, {summary['measurements']} raw measurements, "
        f"{summary['conditions']} stimulus conditions, {summary['aux_channels']} auxiliary channels"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
