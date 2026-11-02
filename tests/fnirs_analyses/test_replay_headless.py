"""Tests for the replay_headless launcher: S01R1, imported into a dataset whose nirsight.json holds
the finger tapping marker map and no model, ends with the M4 milestone line."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from fnirs_analyses import replay_headless
from fnirs_analyses.core.baseline import BaselineMarkers
from fnirs_analyses.formats.bids.paths import recording_path
from fnirs_analyses.formats.bids.write import import_recording
from fnirs_analyses.session.dataset import DatasetConfig, new_dataset, save_config
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.sources.file import MAX_SPEED
from tools.datasets.finger_tapping import MARKERS


@pytest.mark.data
def test_s01r1_replays_to_the_end(
    s01_nirs: Callable[[int], Path],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    dataset = new_dataset(tmp_path, "tapping", "tapping")
    save_config(dataset, DatasetConfig("tapping", SessionSettings(MARKERS, BaselineMarkers())))
    target = recording_path(dataset, "01", "tapping", 1)
    import_recording(s01_nirs(1), target)
    monkeypatch.setattr(replay_headless, "DATASET", dataset)
    monkeypatch.setattr(replay_headless, "RECORDING", target.relative_to(dataset).as_posix())
    monkeypatch.setattr(replay_headless, "SPEED", MAX_SPEED)
    monkeypatch.setattr(replay_headless, "PRINT_INTERVAL_SECONDS", 0.01)

    assert replay_headless.main() == 0

    lines = capsys.readouterr().out.splitlines()
    assert lines[-1] == (
        "349.7 / 349.7 s · finished · backlog 0.0 s · baseline 0.0–20.0 s · "
        "47 good, 1 check, 0 bad · marker 8 · final rest at 330.0 s"
    )
    assert "info: Quality flags from the baseline: 47 good, 1 check, 0 bad" in lines
