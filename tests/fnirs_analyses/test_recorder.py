"""Recording folder naming and sidecar changes, independent of a session."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, datetime

from fnirs_analyses.analysis.quality import DEFAULT_THRESHOLDS
from fnirs_analyses.core.baseline import FirstSeconds
from fnirs_analyses.formats import read_recording
from fnirs_analyses.processing.presets import REFERENCE
from fnirs_analyses.recorder import Recorder
from fnirs_analyses.sources.file import FileSource
from tests.fnirs_analyses import helpers


def test_folder_collision_sidecars_and_rewrites(tmp_path) -> None:
    recording = helpers.as_recording(helpers.synthetic_recording())
    info = FileSource(recording).info

    def now() -> datetime:
        return datetime(2026, 10, 29, 14, 15, 2, tzinfo=UTC)

    recorder = Recorder(tmp_path, info, now=now)
    assert recorder.folder.name == "2026-10-29_14-15-02_synthetic"
    second = Recorder(tmp_path, info, now=now)
    assert second.folder.name.endswith("_2")
    second.close()
    options = dict(
        origin=12345.5,
        rule=FirstSeconds(20.0),
        thresholds=DEFAULT_THRESHOLDS.to_dict(),
        protocol=helpers.SYNTHETIC_PROTOCOL,
        preset=REFERENCE,
        montage=recording.montage,
        participant_age_years=30,
        processing_sample_rate_hz=10.172772,
    )
    recorder.sidecars(**options)
    session = json.loads((recorder.folder / "session.json").read_text(encoding="utf-8"))
    assert session["first_sample_source_seconds"] == 12345.5
    assert (session["participant_age_years"], session["processing_sample_rate_hz"]) == (
        30,
        10.172772,
    )
    for name in ("protocol", "preset", "montage"):
        assert (recorder.folder / f"{name}.json").is_file()
    old_mtime = (recorder.folder / "preset.json").stat().st_mtime_ns
    recorder.sidecars(**options)
    assert (recorder.folder / "preset.json").stat().st_mtime_ns == old_mtime
    preset = replace(REFERENCE, name="changed")
    recorder.sidecars(**{**options, "preset": preset, "protocol": None, "montage": None})
    assert not (recorder.folder / "protocol.json").exists()
    assert not (recorder.folder / "montage.json").exists()
    assert (
        json.loads((recorder.folder / "preset.json").read_text(encoding="utf-8"))["name"]
        == "changed"
    )
    recorder.append(recording.times, recording.intensities)
    recorder.close()
    assert read_recording(recorder.folder / "recording.snirf").montage is None
