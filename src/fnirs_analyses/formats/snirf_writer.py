"""Incremental raw-intensity SNIRF writer, in session seconds and float64."""

from __future__ import annotations

import os
from collections.abc import Sequence
from datetime import datetime

import h5py
import numpy as np

from fnirs_analyses.core.channels import ChannelInfo, parse_pair, wavelengths
from fnirs_analyses.core.montage import Montage


class SnirfWriter:
    """Append samples and late markers; close explicitly to finish a recording."""

    def __init__(
        self,
        path: str | os.PathLike[str],
        channels: Sequence[ChannelInfo],
        sfreq: float,
        *,
        name: str,
        montage: Montage | None,
        created: datetime | None,
    ) -> None:
        if not channels or any(
            parse_pair(c.pair) is None or c.wavelength_nm is None for c in channels
        ):
            raise ValueError("Recording is not possible: channel names must be S#_D# <nm>")
        self._file = h5py.File(path, "x")
        self._closed = False
        try:
            self._file.create_dataset("formatVersion", data="1.1")
            self._nirs = self._file.create_group("nirs")
            tags = self._nirs.create_group("metaDataTags")
            for key, value in {
                "SubjectID": name,
                # SNIRF's word for an unknown date or time.
                "MeasurementDate": created.date().isoformat() if created else "unknown",
                "MeasurementTime": created.time().isoformat() if created else "unknown",
                "LengthUnit": "mm",
                "TimeUnit": "s",
                "FrequencyUnit": "Hz",
                "SamplingRate": sfreq,
            }.items():
                tags.create_dataset(key, data=value)
            probe = self._nirs.create_group("probe")
            found = wavelengths(channels)
            probe.create_dataset("wavelengths", data=found)
            self._data = self._nirs.create_group("data1")
            self._data.create_dataset("time", shape=(0,), maxshape=(None,), dtype="f8")
            self._data.create_dataset(
                "dataTimeSeries",
                shape=(0, len(channels)),
                maxshape=(None, len(channels)),
                dtype="f8",
            )
            for k, channel in enumerate(channels, 1):
                source, detector = parse_pair(channel.pair)
                measurement = self._data.create_group(f"measurementList{k}")
                measurement.create_dataset("channelName", data=channel.name)
                for key, value in {
                    "sourceIndex": source,
                    "detectorIndex": detector,
                    "wavelengthIndex": found.index(channel.wavelength_nm) + 1,
                    "dataType": 1,
                    "dataTypeIndex": 1,
                }.items():
                    measurement.create_dataset(key, data=value)
            self._stims: dict[str, h5py.Dataset] = {}
            self.set_montage(montage)
        except Exception:
            self._file.close()
            raise

    def append(self, times: np.ndarray, values: np.ndarray) -> None:
        """Append times (n,) s and values (n, channels), preserving every float64 bit."""
        if times.ndim != 1 or values.shape != (len(times), self._data["dataTimeSeries"].shape[1]):
            raise ValueError("SNIRF append needs times (n,) and values (n, channels)")
        if not len(times):
            return
        stored = self._data["time"]
        if (
            not np.all(np.isfinite(times))
            or not np.all(np.diff(times) > 0)
            or (len(stored) and times[0] <= stored[-1])
        ):
            raise ValueError("SNIRF sample times must be finite and strictly increasing")
        start = len(stored)
        for key, rows in (("time", times), ("dataTimeSeries", values)):
            dataset = self._data[key]
            dataset.resize(start + len(times), axis=0)
            dataset[start:] = rows

    def add_markers(self, times: np.ndarray, values: Sequence[str] | np.ndarray) -> None:
        """Append markers, including late or unsorted ones. Each value has a stim group named by
        it, so it reads back as the same value (the condition rule)."""
        times = np.asarray(times, dtype=np.float64)
        values = np.asarray(values, dtype=np.str_)
        for value in dict.fromkeys(values.tolist()):
            if value not in self._stims:
                group = self._nirs.create_group(f"stim{len(self._stims) + 1}")
                group.create_dataset("name", data=value)
                self._stims[value] = group.create_dataset(
                    "data", shape=(0, 3), maxshape=(None, 3), dtype="f8"
                )
            dataset = self._stims[value]
            onsets = times[values == value]
            start = len(dataset)
            dataset.resize(start + len(onsets), axis=0)
            dataset[start:] = np.column_stack((onsets, np.zeros(len(onsets)), np.ones(len(onsets))))

    def set_montage(self, montage: Montage | None) -> None:
        """Replace probe positions in mm, or remove them when positions are unknown."""
        probe = self._nirs["probe"]
        for key in ("sourcePos3D", "detectorPos3D"):
            if key in probe:
                del probe[key]
        if montage is not None:
            probe.create_dataset("sourcePos3D", data=np.asarray(montage.sources).reshape(-1, 3))
            probe.create_dataset("detectorPos3D", data=np.asarray(montage.detectors).reshape(-1, 3))

    def flush(self) -> None:
        """Flush HDF5 data to disk."""
        self._file.flush()

    def close(self) -> None:
        """Flush and close once."""
        if not self._closed:
            self._closed = True
            self._file.close()
