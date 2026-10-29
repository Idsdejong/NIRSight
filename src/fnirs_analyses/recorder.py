"""Recording folders: incremental SNIRF, setting sidecars, messages and model predictions.

The recorder knows no Session. Its caller supplies raw arrays and the settings in use.
"""

from __future__ import annotations

import csv
import math
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from fnirs_analyses.classify.bundle import BundleInfo
from fnirs_analyses.classify.predictions import (
    Predictions,
    prediction_columns,
    prediction_rows,
)
from fnirs_analyses.core.baseline import BaselineRule, BaselineWindow
from fnirs_analyses.core.json_files import write_json
from fnirs_analyses.core.montage import Montage, save_montage
from fnirs_analyses.core.protocol import Protocol, save_protocol
from fnirs_analyses.formats.snirf_writer import SnirfWriter
from fnirs_analyses.processing.presets import Preset, save_preset
from fnirs_analyses.sources.base import SourceInfo


@dataclass(frozen=True, slots=True)
class RecordingStatus:
    """The current or last recording, with counts, duration in s and any stopping error."""

    root: str
    folder: str | None
    seconds: float
    samples: int
    triggers: int
    error: str | None = None


def _safe_name(name: str) -> str:
    return re.sub(r"[^\w.-]+", "_", name).strip("._") or "stream"


def _number(value: float | None) -> float | str:
    return "" if value is None or not math.isfinite(value) else float(value)


class Recorder:
    """Own one recording folder. ``now`` supplies the wall-clock creation time for tests."""

    def __init__(
        self,
        root: str | Path,
        info: SourceInfo,
        *,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.root = Path(root)
        self.info = info
        self.created = now()
        stem = f"{self.created:%Y-%m-%d_%H-%M-%S}_{_safe_name(info.name)}"
        self.root.mkdir(parents=True, exist_ok=True)
        folder = self.root / stem
        number = 2
        while True:
            try:
                folder.mkdir()
                break
            except FileExistsError:
                folder = self.root / f"{stem}_{number}"
                number += 1
        self.folder = folder
        self.writer = SnirfWriter(
            folder / "recording.snirf",
            info.channels,
            info.sfreq,
            name=info.name,
            montage=info.montage,
            created=self.created,
        )
        self.samples = 0
        self.triggers = 0
        self.seconds = 0.0
        self._flushed = -math.inf
        self._sidecars: dict[str, object] = {}
        self._message_number = 0
        self._models: dict[int, tuple[Path, BundleInfo]] = {}
        self._csv(folder / "messages.csv", ("number", "time_seconds", "level", "text"), [])

    def sidecars(
        self,
        *,
        origin: float | None,
        rule: BaselineRule,
        thresholds: dict[str, float],
        protocol: Protocol | None,
        preset: Preset,
        montage: Montage | None,
        participant_age_years: int | None,
        processing_sample_rate_hz: float | None,
    ) -> None:
        """Rewrite only changed sidecars, removing optional ones no longer in use."""
        session = {
            "format": "fnirs-analyses/recording",
            "version": 2,
            "started": self.created.isoformat(),
            "first_sample_source_seconds": origin,
            "source": {
                "name": self.info.name,
                "kind": self.info.kind,
                "channels": [c.name for c in self.info.channels],
                "sfreq": self.info.sfreq,
                "marker_source": self.info.marker_source,
            },
            "baseline_rule": rule.to_dict(),
            "thresholds": thresholds,
            "montage_name": None if montage is None else montage.name,
            "participant_age_years": participant_age_years,
            "processing_sample_rate_hz": processing_sample_rate_hz,
            "time_axis": "session",
        }
        if self._sidecars.get("session") != session:
            write_json(self.folder / "session.json", session)
            self._sidecars["session"] = session
        for key, value, save in (
            ("protocol", protocol, save_protocol),
            ("preset", preset, save_preset),
            ("montage", montage, save_montage),
        ):
            if key in self._sidecars and value == self._sidecars[key]:
                continue
            path = self.folder / f"{key}.json"
            if value is None:
                path.unlink(missing_ok=True)
            else:
                save(value, path)
            if key == "montage":
                self.writer.set_montage(value)
            self._sidecars[key] = value

    def append(self, times: np.ndarray, values: np.ndarray) -> None:
        """Append new raw rows and flush every second of data."""
        self.writer.append(times, values)
        self.samples += len(times)
        if len(times):
            self.seconds = float(times[-1])
            if self.seconds - self._flushed >= 1.0:
                self.writer.flush()
                self._flushed = self.seconds

    def add_triggers(self, times: np.ndarray, values: np.ndarray) -> None:
        """Append new triggers, including late ones."""
        self.writer.add_triggers(times, values)
        self.triggers += len(times)

    def messages(self, messages: Sequence[Any]) -> None:
        """Append messages with numbers not already written."""
        rows = [
            (m.number, _number(m.time_seconds), str(m.level), m.text)
            for m in messages
            if m.number > self._message_number
        ]
        self._csv(self.folder / "messages.csv", None, rows)
        if rows:
            self._message_number = rows[-1][0]

    def predictions(
        self, slot: int, info: BundleInfo, predictions: Predictions, window: BaselineWindow | None
    ) -> None:
        """Append predictions for one model slot; an unknown historical baseline stays empty."""
        if slot not in self._models:
            folder = self.folder / f"model_{len(self._models) + 1}_{_safe_name(info.name)}"
            folder.mkdir()
            write_json(folder / "bundle.json", info.to_dict())
            self._models[slot] = (folder, info)
            columns = (
                *prediction_columns(info.classes.names),
                "issued_seconds",
                "lag_seconds",
                "baseline_start_seconds",
                "baseline_end_seconds",
            )
            self._csv(folder / "predictions.csv", columns, [])
        folder, _ = self._models[slot]
        rows = [
            (
                *leading,
                _number(issued),
                _number(lag),
                "" if window is None else window.start,
                "" if window is None else window.end,
            )
            for leading, issued, lag in zip(
                prediction_rows(predictions, info.classes.names),
                predictions.issued_times,
                predictions.lag_seconds,
                strict=True,
            )
        ]
        self._csv(folder / "predictions.csv", None, rows)

    def status(self, error: str | None = None) -> RecordingStatus:
        """Return a frozen progress view."""
        return RecordingStatus(
            str(self.root), str(self.folder), self.seconds, self.samples, self.triggers, error
        )

    def close(self) -> None:
        """Flush and close the SNIRF writer."""
        self.writer.close()

    @staticmethod
    def _csv(path: Path, header: Sequence[str] | None, rows: Iterable[Sequence[object]]) -> None:
        with path.open("a", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            if header is not None:
                writer.writerow(header)
            writer.writerows(rows)
