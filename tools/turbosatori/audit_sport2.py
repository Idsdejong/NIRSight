"""Read-only audit of the supplied Sport2 files; write a JSON evidence report."""

from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import h5py
import numpy as np
from scipy.io import loadmat

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data/Sport2FingerTapping"


def rows(path: Path, delimiter: str = "\t") -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file, delimiter=delimiter))


def scalar(group: h5py.Group, name: str):
    value = np.asarray(group[name][()]).reshape(-1)[0]
    return (
        value.decode()
        if isinstance(value, bytes)
        else value.item()
        if isinstance(value, np.generic)
        else value
    )


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def semantic_differences(left: Path, right: Path) -> list:
    differences = []
    with h5py.File(left, "r") as a, h5py.File(right, "r") as b:
        aa, bb = {}, {}
        a.visititems(lambda name, obj: aa.__setitem__(name, obj))
        b.visititems(lambda name, obj: bb.__setitem__(name, obj))
        for key in sorted(set(aa) | set(bb)):
            if key not in aa or key not in bb:
                differences.append([key, "missing"])
                continue
            x, y = aa[key], bb[key]
            if type(x) is not type(y):
                differences.append([key, "type"])
                continue
            if isinstance(x, h5py.Dataset) and not (
                x.shape == y.shape and x.dtype == y.dtype and np.array_equal(x[()], y[()])
            ):
                differences.append([key, "data"])
            if set(x.attrs) != set(y.attrs) or any(
                not np.array_equal(x.attrs[k], y.attrs[k]) for k in x.attrs if k in y.attrs
            ):
                differences.append([key, "attributes"])
        if set(a.attrs) != set(b.attrs) or any(
            not np.array_equal(a.attrs[k], b.attrs[k]) for k in a.attrs if k in b.attrs
        ):
            differences.append(["/", "attributes"])
    return differences


def inspect_snirf(path: Path) -> dict:
    with h5py.File(path, "r") as file:
        nirs = file["nirs"]
        data = nirs["data1"]
        values = data["dataTimeSeries"][()]
        time = data["time"][()].ravel()
        names = sorted(
            (key for key in data if re.fullmatch(r"measurementList\d+", key)),
            key=lambda key: int(key[15:]),
        )
        measurements = [{key: scalar(data[name], key) for key in data[name]} for name in names]
        ml = np.array(
            [
                [row["sourceIndex"], row["detectorIndex"], row["wavelengthIndex"]]
                for row in measurements
            ],
            dtype=int,
        )
        probe = nirs["probe"]
        auxiliary = []
        for key in sorted(key for key in nirs if re.fullmatch(r"aux\d+", key)):
            group = nirs[key]
            aux_time = group["time"][()].ravel()
            aux_values = group["dataTimeSeries"][()]
            auxiliary.append(
                {
                    "group": key,
                    "name": scalar(group, "name"),
                    "shape": list(aux_values.shape),
                    "time_start": float(aux_time[0]),
                    "time_end": float(aux_time[-1]),
                    "median_sfreq": float(1 / np.median(np.diff(aux_time))),
                    "finite": bool(np.isfinite(aux_values).all()),
                    "fields": list(group),
                }
            )
        event_paths = []
        attributes = []

        def visit(name, obj):
            if re.search(r"stim|event|trigger|marker|ttl", name, re.IGNORECASE):
                event_paths.append(name)
            if obj.attrs:
                attributes.append({"path": name, "keys": list(obj.attrs)})

        file.visititems(visit)
        return {
            "path": path.relative_to(ROOT).as_posix(),
            "sha256": digest(path),
            "format_version": scalar(file, "formatVersion"),
            "root_groups": list(file),
            "nirs_groups": list(nirs),
            "metadata": {key: scalar(nirs["metaDataTags"], key) for key in nirs["metaDataTags"]},
            "shape": list(values.shape),
            "time_start": float(time[0]),
            "time_end": float(time[-1]),
            "median_sfreq": float(1 / np.median(np.diff(time))),
            "finite": bool(np.isfinite(values).all()),
            "positive": bool((values > 0).all()),
            "strictly_increasing_time": bool((np.diff(time) > 0).all()),
            "wavelengths": probe["wavelengths"][()].tolist(),
            "source_count": int(ml[:, 0].max()),
            "detector_count": int(ml[:, 1].max()),
            "pair_count": len(set(map(tuple, ml[:, :2]))),
            "wavelength_pair_order_matches": bool(
                np.array_equal(ml[ml[:, 2] == 1, :2], ml[ml[:, 2] == 2, :2])
            ),
            "measurements": measurements,
            "probe_shapes": {key: list(value.shape) for key, value in probe.items()},
            "event_like_hdf5_paths": event_paths,
            "hdf5_attributes": attributes,
            "auxiliary": auxiliary,
        }


def main() -> int:
    """Inspect acquisition files and write the evidence report without editing inputs."""
    mapping = rows(DATA / "sourcedata/snirf2BIDS_mapping.csv", ",")
    subjects = []
    for subject in sorted(DATA.glob("sub-*"), key=lambda path: int(path.name[7:])):
        path = next(subject.rglob("*.snirf"))
        record = inspect_snirf(path)
        subject_id = subject.name[4:]
        map_row = next(row for row in mapping if row["sub"] == subject_id)
        source = DATA / "sourcedata" / (Path(map_row["current_name"]).name + ".snirf")
        source_record = inspect_snirf(source)
        events = rows(next(subject.rglob("*_events.tsv")))
        channels = rows(next(subject.rglob("*_channels.tsv")))
        optodes = rows(next(subject.rglob("*_optodes.tsv")))
        coordinate_info = json.loads(next(subject.rglob("*_coordsystem.json")).read_text())
        nirs_info = json.loads(next(subject.rglob("*_nirs.json")).read_text())
        with h5py.File(path, "r") as file:
            probe = file["nirs/probe"]
            positions_match = all(
                np.allclose(
                    np.array(
                        [
                            [float(row[axis]) for axis in "xyz"]
                            for row in optodes
                            if row["type"] == kind
                        ]
                    ),
                    probe[f"{kind}Pos3D"][()],
                )
                for kind in ["source", "detector"]
            )
        channel_order_matches = all(
            row["source"] == f"S{measurement['sourceIndex']}"
            and row["detector"] == f"D{measurement['detectorIndex']}"
            and float(row["wavelength_nominal"])
            == record["wavelengths"][measurement["wavelengthIndex"] - 1]
            for row, measurement in zip(channels, record["measurements"], strict=True)
        )
        subjects.append(
            {
                "subject": subject.name,
                "files": [
                    file.relative_to(subject).as_posix()
                    for file in sorted(subject.rglob("*"))
                    if file.is_file()
                ],
                "source": source.relative_to(ROOT).as_posix(),
                "source_identical_to_bids": source_record["sha256"] == record["sha256"],
                "source_semantic_differences": semantic_differences(source, path),
                "source_event_like_hdf5_paths": source_record["event_like_hdf5_paths"],
                "snirf": record,
                "mapping": map_row,
                "events": events,
                "channel_count": len(channels),
                "channel_types": dict(Counter(row["type"] for row in channels)),
                "channel_order_matches_snirf": channel_order_matches,
                "optode_rows": len(optodes),
                "optode_positions_match_snirf": positions_match,
                "coordinate_units": coordinate_info.get("NIRSCoordinateUnits"),
                "coordinate_system": coordinate_info.get("NIRSCoordinateSystem"),
                "landmark_count": len(coordinate_info.get("AnatomicalLandmarkCoordinates", {})),
                "nirs_json": nirs_info,
            }
        )
    converted = []
    for path in DATA.rglob("*.nirs"):
        contents = loadmat(path)
        converted.append(
            {
                "path": path.relative_to(ROOT).as_posix(),
                "variables": {
                    key: {"shape": list(value.shape), "dtype": str(value.dtype)}
                    for key, value in contents.items()
                    if not key.startswith("__")
                },
                "stimulus_nonzero_count": int(np.count_nonzero(contents["s"])),
            }
        )
    report = {"subjects": subjects, "converted_files": converted}
    output = ROOT / "outputs/turbosatori/sport2-audit.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("subject samples end_s sfreq events source_same aux_count channels_match optodes_match")
    for record in subjects:
        snirf = record["snirf"]
        print(
            record["subject"],
            snirf["shape"][0],
            f"{snirf['time_end']:.3f}",
            f"{snirf['median_sfreq']:.6f}",
            record["events"],
            record["source_identical_to_bids"],
            len(snirf["auxiliary"]),
            record["channel_order_matches_snirf"],
            record["optode_positions_match_snirf"],
        )
    print("Full evidence:", output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
