"""Tests for session/stimulus.py: the designs file, and the run log's path and content."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from fnirs_analyses.core.json_files import read_json, write_json
from fnirs_analyses.core.stimulus import Phase, RunDesign, Step, StimulusConfig, TrialOrder
from fnirs_analyses.session.stimulus import (
    LOG_FORMAT,
    LogState,
    RunLog,
    SentTrigger,
    load_designs,
    log_path,
    save_designs,
    write_log,
)

DESIGN = RunDesign(
    "short", Phase(1, 5.0), ((3, 1),), 10.0, None, TrialOrder.LISTED, end=Phase(8, 2.0)
)
STARTED = datetime(2026, 11, 16, 10, 15, 0, tzinfo=UTC)


def test_a_dataset_without_the_file_has_no_designs(tmp_path: Path) -> None:
    assert load_designs(tmp_path) == StimulusConfig()


def test_designs_save_and_load(tmp_path: Path) -> None:
    config = StimulusConfig("Trigger", (DESIGN,))

    path = save_designs(tmp_path, config)

    assert path == tmp_path / "stimulus.json"
    assert load_designs(tmp_path) == config
    assert not (tmp_path / "stimulus.json.tmp").exists()


def test_an_invalid_file_names_itself(tmp_path: Path) -> None:
    write_json(tmp_path / "stimulus.json", {"format": "other", "version": 1})

    with pytest.raises(ValueError, match="stimulus.json"):
        load_designs(tmp_path)


def test_the_log_sits_beside_the_capture_with_the_utc_start(tmp_path: Path) -> None:
    capture = tmp_path / "sourcedata" / "nirsight" / "sub-01_task-motor_run-03_nirs.snirf"
    local = STARTED.astimezone(timezone(timedelta(hours=1)))

    assert log_path(tmp_path, capture, local) == (
        tmp_path
        / "sourcedata"
        / "nirsight"
        / "sub-01_task-motor_run-03_stimulus_20261116T101500Z.json"
    )
    assert log_path(tmp_path, None, STARTED).name == "stimulus_20261116T101500Z.json"


def test_the_log_holds_the_draw_and_each_step(tmp_path: Path) -> None:
    steps = (Step(1, 5.0, False), Step(3, 10.0, True), Step(8, 2.0, False))
    log = RunLog(
        DESIGN,
        7,
        2,
        3,
        "Trigger",
        STARTED,
        "sub-01_task-motor_run-03_nirs.snirf",
        LogState.ABORTED,
        steps,
        (SentTrigger(0.001, 100.0), SentTrigger(5.002, 105.0)),
    )
    path = log_path(tmp_path, None, STARTED)

    write_log(path, log)

    data = read_json(path)
    assert (data["format"], data["version"]) == (LOG_FORMAT, 2)
    assert data["design"] == DESIGN.to_dict()
    assert (data["seed"], data["run"], data["runs_in_session"]) == (7, 2, 3)
    assert data["started_utc"] == "2026-11-16T10:15:00+00:00"
    assert data["state"] == "aborted"
    assert data["capture"] == "sub-01_task-motor_run-03_nirs.snirf"
    assert [row["planned_onset_seconds"] for row in data["steps"]] == [0.0, 5.0, 15.0]
    assert data["steps"][1] == {
        "value": 3,
        "cue": True,
        "seconds": 10.0,
        "planned_onset_seconds": 5.0,
        "sent_offset_seconds": 5.002,
        "lsl_time": 105.0,
    }
    assert data["steps"][2]["sent_offset_seconds"] is None
