"""Tests for batch/settings.py: candidates, input runs and the batch settings."""

from __future__ import annotations

from pathlib import Path

import pytest

from fnirs_analyses.batch.settings import BatchRun, BatchSettings, Candidate
from fnirs_analyses.processing.presets import REFERENCE
from tests.fnirs_analyses import helpers

CANDIDATES = (Candidate("lda", "lda"), Candidate("svm", "svm"))


def settings(**changes: object) -> BatchSettings:
    values = {
        "name": "test",
        "protocol": helpers.SYNTHETIC_PROTOCOL,
        "tasks": (helpers.REST_VS_TASK,),
        "candidates": CANDIDATES,
        **changes,
    }
    return BatchSettings(**values)


def test_a_candidate_names_its_model_and_input() -> None:
    candidate = Candidate("lda-peak", "lda", features=["mean", "peak"])

    assert candidate.features == ("mean", "peak")
    assert candidate.input_key == (REFERENCE, "filtered", ("hbo", "hbr"), ("mean", "peak"))
    assert candidate.to_dict()["preset"] == REFERENCE.to_dict()
    assert Candidate("lda", "lda").input_key == Candidate("svm", "svm").input_key


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"name": "lda/1", "model_kind": "lda"}, "letters, digits"),
        ({"name": "gbm", "model_kind": "gbm"}, "unknown model kind 'gbm'"),
        ({"name": "lda", "model_kind": "lda", "tap": "nope"}, "unknown tap"),
        ({"name": "lda", "model_kind": "lda", "features": ("median",)}, "features must be"),
    ],
)
def test_invalid_candidates_are_refused(kwargs: dict[str, object], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        Candidate(**kwargs)


def test_a_batch_run_keeps_its_path_and_notes() -> None:
    run = BatchRun("S01", "S01R1", "data/S01R1.nirs", ["note"])

    assert run.path == Path("data/S01R1.nirs")
    assert run.notes == ("note",)
    assert run.participant_age_years is None


def test_a_batch_run_takes_a_participants_age() -> None:
    assert BatchRun("S01", "S01R1", "a.nirs", participant_age_years=30).participant_age_years == 30
    with pytest.raises(ValueError, match="whole number of years"):
        BatchRun("S01", "S01R1", "a.nirs", participant_age_years=-1)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"name": "a b"}, "Batch name"),
        ({"candidates": ()}, "one or more tasks, candidates and seeds"),
        ({"seeds": ()}, "one or more tasks, candidates and seeds"),
        ({"candidates": (*CANDIDATES, Candidate("lda", "logreg"))}, "Candidate names must be"),
        ({"tasks": (helpers.REST_VS_TASK,) * 2}, "Task names must be unique"),
        ({"evaluation": "random_split"}, "Unknown evaluation 'random_split'"),
        ({"reference": "logreg"}, "reference candidate 'logreg' is not among"),
        ({"processing_sample_rate_hz": 0.0}, "The processing sample rate must be a number > 0 Hz"),
    ],
)
def test_invalid_settings_are_refused(changes: dict[str, object], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        settings(**changes)


def test_settings_to_dict() -> None:
    data = settings(seeds=[0, 1], reference=None).to_dict()

    assert data["name"] == "test"
    assert data["protocol"] == helpers.SYNTHETIC_PROTOCOL.to_dict()
    assert data["tasks"] == [helpers.REST_VS_TASK.to_dict()]
    assert [c["name"] for c in data["candidates"]] == ["lda", "svm"]
    assert (data["evaluation"], data["reference"], data["seeds"]) == (
        "last_run_held_out",
        None,
        [0, 1],
    )
    assert data["baseline_rule"] == {"kind": "protocol"}
    assert data["window"] == {"window_seconds": 10.0, "step_seconds": 1.0, "delay_seconds": 5.0}
    assert data["write_features"] is True
    assert data["processing_sample_rate_hz"] is None
