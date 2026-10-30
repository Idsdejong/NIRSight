"""Compare REFERENCE and TS_INSPIRED on the published finger tapping dataset (M10.4).

Use workbook ages, both label schemes and four model kinds, with the last run held out per
subject. Write the normal batch artifacts and a paired summary per model kind.
"""

from __future__ import annotations

import csv
import logging
from pathlib import Path

from fnirs_analyses.batch.runner import run_batch
from fnirs_analyses.batch.settings import BatchRun, BatchSettings, Candidate
from fnirs_analyses.batch.summary import summary_markdown
from fnirs_analyses.batch_run import print_result
from fnirs_analyses.classify.tasks import Task
from fnirs_analyses.classify.windows import WindowSpec
from fnirs_analyses.core.baseline import ProtocolBaseline
from fnirs_analyses.core.json_files import read_json
from fnirs_analyses.core.protocol import load_protocol
from fnirs_analyses.core.provenance import file_sha256
from fnirs_analyses.datasets.finger_tapping import LABEL_SCHEMES, discover_runs, read_ages
from fnirs_analyses.processing.presets import REFERENCE, TS_INSPIRED

REPO_ROOT = Path(__file__).resolve().parents[2]

# EDIT THESE CONSTANTS
DATA = REPO_ROOT / "data" / "NIRS-FingerTappingDataset_Published2025"
PROTOCOL = REPO_ROOT / "protocols" / "finger_tapping_2025.json"
SUBJECTS = range(1, 25)
SCHEMES = ("rest vs tapping", "which finger")
MODEL_KINDS = ("lda", "svm", "logreg", "xgboost")
WINDOW = WindowSpec(window_seconds=10.0, step_seconds=1.0, delay_seconds=5.0)
SEEDS = (0,)
WRITE_FEATURES = True
OUTPUT = REPO_ROOT / "outputs" / "analyses"
NAME = "m10-4-presets"


def main() -> int:
    """Run the comparison and return 1 if any model evaluation failed, otherwise 0."""
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    selected = [run for run in discover_runs(DATA) if run.subject in SUBJECTS]
    ages = read_ages(DATA, {run.subject for run in selected})
    runs = [
        BatchRun(f"S{run.subject:02d}", run.name, run.path, run.notes, ages[run.subject])
        for run in selected
    ]
    settings = BatchSettings(
        name=NAME,
        protocol=load_protocol(PROTOCOL),
        tasks=tuple(Task.from_scheme(name, LABEL_SCHEMES[name]) for name in SCHEMES),
        candidates=tuple(
            Candidate(f"{kind}-{name}", kind, preset)
            for kind in MODEL_KINDS
            for name, preset in (("reference", REFERENCE), ("ts-inspired", TS_INSPIRED))
        ),
        reference=None,
        baseline_rule=ProtocolBaseline(),
        window=WINDOW,
        seeds=SEEDS,
        write_features=WRITE_FEATURES,
    )
    print(f"{len(runs)} runs, {len(SCHEMES)} schemes, {len(settings.candidates)} candidates")
    folder = run_batch(settings, runs, OUTPUT, repo_root=REPO_ROOT, on_result=print_result)
    record = read_json(folder / "settings.json")
    with (folder / "results.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    for kind in MODEL_KINDS:
        candidates = [item for item in record["candidates"] if item["model_kind"] == kind]
        names = {item["name"] for item in candidates}
        paired = {**record, "candidates": candidates, "reference": f"{kind}-reference"}
        text = summary_markdown([row for row in rows if row["candidate"] in names], paired)
        (folder / f"summary-{kind}.md").write_text(text, encoding="utf-8")
    workbook = DATA / "SubjectDemographics.xlsx"
    (folder / "demographics.txt").write_text(
        f"Source: {workbook}\nSHA-256: {file_sha256(workbook)}\n"
        "Whole-year ages are recorded per input in settings.json.\n",
        encoding="utf-8",
    )
    print(f"written to {folder}")
    return int(any(row["error"] for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
