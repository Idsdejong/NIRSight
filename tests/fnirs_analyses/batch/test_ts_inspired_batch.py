"""M10.4: saved TS_INSPIRED S01R1 model replayed on S01R2, Session exactly equals batch."""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.batch.runner import run_batch
from fnirs_analyses.batch.settings import BatchRun, BatchSettings, Candidate
from fnirs_analyses.classify.bundle import load_bundle
from fnirs_analyses.classify.evaluation import run_scores
from fnirs_analyses.classify.tasks import Task
from fnirs_analyses.core.baseline import ProtocolBaseline
from fnirs_analyses.core.json_files import read_json
from fnirs_analyses.core.protocol import load_protocol
from fnirs_analyses.datasets.finger_tapping import LABEL_SCHEMES, read_ages
from fnirs_analyses.formats import read_recording
from fnirs_analyses.processing.presets import TS_INSPIRED
from fnirs_analyses.session.commands import LoadBundle
from fnirs_analyses.session.session import Session
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import ModelState, RunState
from tests.fnirs_analyses import helpers

pytestmark = pytest.mark.data
SCHEME = "rest vs tapping"
PROTOCOL = helpers.REPO_ROOT / "protocols" / "finger_tapping_2025.json"


@pytest.fixture(scope="module")
def folder(tmp_path_factory: pytest.TempPathFactory) -> Path:
    files = (*helpers.REFERENCE_FILES, helpers.DATASET_DIR / "SubjectDemographics.xlsx")
    if not all(path.is_file() for path in files):
        pytest.skip("needs S01R1, S01R2 and the demographics workbook")
    age = read_ages(helpers.DATASET_DIR, {1})[1]
    settings = BatchSettings(
        name="ts-inspired",
        protocol=load_protocol(PROTOCOL),
        tasks=(Task.from_scheme(SCHEME, LABEL_SCHEMES[SCHEME]),),
        candidates=(Candidate("lda", "lda", TS_INSPIRED),),
        reference=None,
        baseline_rule=ProtocolBaseline(),
        write_features=False,
    )
    runs = [
        BatchRun("S01", f"S01R{number}", path, participant_age_years=age)
        for number, path in enumerate(helpers.REFERENCE_FILES, start=1)
    ]
    return run_batch(settings, runs, tmp_path_factory.mktemp("ts-batch"))


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def test_whole_run_ts_reference_numbers(folder: Path) -> None:
    (result,) = read_rows(folder / "results.csv")
    assert not result["error"]
    assert float(result["balanced_accuracy"]) == pytest.approx(0.7870967741935484, abs=1e-12)
    assert (int(result["n_predictions"]), int(result["n_scored"])) == (320, 305)
    assert result["confusion"] == "[[120, 35], [30, 120]]"


@pytest.mark.parametrize(
    "chunking", ["whole", "single samples", "chunks of 7", "random sizes", "a prefix and the rest"]
)
def test_saved_model_matches_batch_at_every_prefix(folder: Path, chunking: str) -> None:
    age = read_ages(helpers.DATASET_DIR, {1})[1]
    assert age == 32
    record = read_json(folder / "settings.json")
    assert [item["participant_age_years"] for item in record["inputs"]] == [age, age]
    assert record["folds"][0]["train"] == ["S01R1"]
    assert record["folds"][0]["test"] == "S01R2"
    rows = read_rows(folder / "predictions.csv")
    ends = np.array([float(row["end_seconds"]) for row in rows])
    probabilities = np.array([[float(row["P(rest)"]), float(row["P(tapping)"])] for row in rows])
    assert len(ends) > 300
    recording = read_recording(helpers.REFERENCE_FILES[1])
    n = len(recording.times)
    sizes = [n] if chunking == "whole" else helpers.chunkings(n, seed=0)[chunking]
    bundle_path = folder / "models" / "lda_rest_vs_tapping" / "S01"
    bundle = load_bundle(bundle_path)
    assert bundle.info.preset == TS_INSPIRED
    settings = SessionSettings(
        load_protocol(PROTOCOL), ProtocolBaseline(), TS_INSPIRED, participant_age_years=age
    )
    session = Session(helpers.recording_feed(recording, sizes), settings)
    try:
        for step in range(len(sizes) + n):
            session.step([LoadBundle(bundle_path)] if step == 0 else ())
            snapshot = session.snapshot()
            assert snapshot.stream.state != RunState.FAILED
            live = snapshot.model.predictions
            np.testing.assert_array_equal(live.ends, ends[: len(live)])
            np.testing.assert_array_equal(live.probabilities, probabilities[: len(live)])
            if snapshot.stream.state == RunState.FINISHED:
                break
        else:
            pytest.fail("Session did not finish")
        assert snapshot.model.state == ModelState.RUNNING
        assert snapshot.stream.n_samples == n
        np.testing.assert_array_equal(live.ends, ends)
        np.testing.assert_array_equal(live.probabilities, probabilities)
        scores = run_scores(
            live, bundle.info.classes, recording.triggers, bundle.info.window.delay_seconds
        )
        (result,) = read_rows(folder / "results.csv")
        assert not result["error"]
        assert scores.balanced_accuracy == float(result["balanced_accuracy"])
        assert scores.n_scored == int(result["n_scored"]) == 305
    finally:
        session.close()
