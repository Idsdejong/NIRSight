"""The reference run as a batch: LDA rest vs tapping on S01 (train R1, test R2) gives the session's
predictions and the frozen whole-run numbers (spec "Reference numbers")."""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.batch.runner import run_batch
from fnirs_analyses.batch.settings import BatchRun, BatchSettings, Candidate
from fnirs_analyses.classify.tasks import Task
from fnirs_analyses.core.baseline import ProtocolBaseline
from fnirs_analyses.core.protocol import load_protocol
from fnirs_analyses.datasets.finger_tapping import LABEL_SCHEMES
from tests.fnirs_analyses import helpers
from tests.fnirs_analyses.helpers import ReferenceRun

pytestmark = pytest.mark.data

SCHEME = "rest vs tapping"


@pytest.fixture(scope="module")
def reference(tmp_path_factory: pytest.TempPathFactory) -> ReferenceRun:
    if not all(path.is_file() for path in helpers.REFERENCE_FILES):
        pytest.skip("needs S01R1 and S01R2")
    return helpers.reference_run(tmp_path_factory.mktemp("bundles") / "s01r1_lda")


@pytest.fixture(scope="module")
def folder(reference: ReferenceRun, tmp_path_factory: pytest.TempPathFactory) -> Path:
    runs = [
        BatchRun("S01", f"S01R{number}", path)
        for number, path in enumerate(helpers.REFERENCE_FILES, start=1)
    ]
    settings = BatchSettings(
        name="reference",
        protocol=load_protocol(helpers.REPO_ROOT / "protocols" / "finger_tapping_2025.json"),
        tasks=(Task.from_scheme(SCHEME, LABEL_SCHEMES[SCHEME]),),
        candidates=(Candidate("lda", "lda"),),
        reference=None,
        baseline_rule=ProtocolBaseline(),
        write_features=False,
    )
    return run_batch(settings, runs, tmp_path_factory.mktemp("outputs"))


def read(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def test_the_batch_predictions_are_the_sessions(reference: ReferenceRun, folder: Path) -> None:
    rows = read(folder / "predictions.csv")
    live = reference.at_end.model.predictions

    np.testing.assert_array_equal([float(row["end_seconds"]) for row in rows], live.ends)
    np.testing.assert_array_equal(
        [[float(row["P(rest)"]), float(row["P(tapping)"])] for row in rows], live.probabilities
    )


def test_the_batch_gives_the_whole_run_reference_numbers(folder: Path) -> None:
    (row,) = read(folder / "results.csv")

    assert row["error"] == ""
    assert float(row["balanced_accuracy"]) == pytest.approx(0.8262365591397849, abs=1e-12)
    assert int(row["n_scored"]) == 305
    assert row["confusion"] == "[[128, 27], [26, 124]]"
    assert (int(row["blocks_right"]), int(row["blocks_completed"])) == (29, 31)
    assert float(row["min_label_margin_seconds"]) == pytest.approx(0.308, abs=1e-9)
