"""Recording folder naming and montage changes, independent of a session."""

from __future__ import annotations

from datetime import UTC, datetime

from fnirs_analyses.formats import read_recording
from fnirs_analyses.recorder import Recorder
from fnirs_analyses.sources.file import FileSource
from tests.fnirs_analyses import helpers


def test_folder_collision_and_a_montage_change(tmp_path) -> None:
    recording = helpers.as_recording(helpers.synthetic_recording())
    info = FileSource(recording).info

    def now() -> datetime:
        return datetime(2026, 10, 29, 14, 15, 2, tzinfo=UTC)

    recorder = Recorder(tmp_path, info, montage=recording.montage, now=now)
    assert recorder.folder.name == "2026-10-29_14-15-02_synthetic"
    second = Recorder(tmp_path, info, now=now)
    assert second.folder.name.endswith("_2")
    second.close()
    recorder.append(recording.times, recording.intensities)
    recorder.set_montage(None)
    recorder.close()

    assert [path.name for path in recorder.folder.iterdir()] == ["recording.snirf"]
    assert read_recording(recorder.folder / "recording.snirf").montage is None
