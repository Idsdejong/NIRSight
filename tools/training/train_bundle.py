"""Train a bundle on finger tapping runs and save it as a folder for the app and the replay.

Each run is processed in one chunk through the causal pipeline, exactly as the live model will
process it, and the model is fitted on the windows of the scheme's classes. Prints the windows per
class, the in-sample balanced accuracy (not a test score) and the folder. Exits 0 once saved.
"""

from __future__ import annotations

from pathlib import Path

from fnirs_analyses.classify.bundle import TrainingFile, save_bundle
from fnirs_analyses.classify.tasks import Task
from fnirs_analyses.classify.windows import WindowSpec
from fnirs_analyses.core.baseline import FirstSeconds, ProtocolBaseline
from fnirs_analyses.core.protocol import load_protocol
from fnirs_analyses.core.provenance import file_sha256, git_commit
from fnirs_analyses.formats import read_recording
from fnirs_analyses.processing.presets import REFERENCE
from tools.datasets.finger_tapping import LABEL_SCHEMES
from tools.training.training import TrainingSettings, train_bundle

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA = REPO_ROOT / "data" / "NIRS-FingerTappingDataset_Published2025"

# EDIT THESE CONSTANTS
FILES = [DATA / "S01" / "S01R1_TRIM.nirs"]  # never S25
PROTOCOL = REPO_ROOT / "protocols" / "finger_tapping_2025.json"
SCHEME = "rest vs tapping"  # a key of LABEL_SCHEMES: "rest vs tapping" or "which finger"
MODEL_KIND = "lda"  # "lda", "svm", "logreg" or "xgboost"
PRESET = REFERENCE
BASELINE: FirstSeconds | ProtocolBaseline = ProtocolBaseline()  # or FirstSeconds(20.0)
WINDOW = WindowSpec(window_seconds=10.0, step_seconds=1.0, delay_seconds=5.0)
SEED = 0
# For TS_INSPIRED: the participant's age in years and the processing sample rate; None: an
# unknown age (taken as 0) and the runs' own rate. The bundle stores neither.
PARTICIPANT_AGE_YEARS: int | None = None
PROCESSING_SAMPLE_RATE_HZ: float | None = None
NAME = "S01R1 LDA rest vs tapping"
OUTPUT = REPO_ROOT / "bundles" / "s01r1_lda_rest_vs_tapping"
OVERWRITE = False


def main() -> int:
    """Train with the configured runs and save a bundle; return 1 if it already exists."""
    recordings = [read_recording(path) for path in FILES]
    settings = TrainingSettings(
        name=NAME,
        task=Task.from_scheme(SCHEME, LABEL_SCHEMES[SCHEME]),
        model_kind=MODEL_KIND,
        preset=PRESET,
        baseline_rule=BASELINE,
        window=WINDOW,
        seed=SEED,
    )
    bundle = train_bundle(
        recordings,
        load_protocol(PROTOCOL),
        settings,
        training_files=[TrainingFile(path.name, file_sha256(path)) for path in FILES],
        git_commit=git_commit(REPO_ROOT),
        participant_age_years=PARTICIPANT_AGE_YEARS,
        processing_sample_rate_hz=PROCESSING_SAMPLE_RATE_HZ,
    )
    try:
        save_bundle(bundle, OUTPUT, overwrite=OVERWRITE)
    except FileExistsError as error:
        print(f"error: {error}")
        return 1
    metrics = bundle.info.training_metrics
    for name in bundle.info.classes.names:
        print(f"{name}: {metrics[f'windows {name}']:.0f} windows")
    accuracy = metrics["training balanced accuracy"]
    print(f"training balanced accuracy (in-sample, not a test score): {accuracy:.2f}")
    print(f"saved to {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
