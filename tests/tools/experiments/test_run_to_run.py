"""The run-to-run experiment: which runs it uses, what it scores, and its summaries."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.classify.checks import CheckLevel
from fnirs_analyses.classify.model import save_model
from fnirs_analyses.core.baseline import FirstSeconds
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.formats.bids.paths import recording_path
from fnirs_analyses.formats.bids.write import create_dataset, import_recording
from fnirs_analyses.session.dataset import DatasetConfig, models, save_config
from fnirs_analyses.session.settings import SessionSettings
from tests.fnirs_analyses import helpers
from tools.experiments.run_to_run import (
    SubjectResult,
    first_two_runs,
    results_text,
    run_to_run,
    score_subject,
    scores,
    split_by_quality,
    summarize,
)
from tools.training.evaluation import evaluate
from tools.training.training import TrainingItem, TrainingSetup, shrinkage_lda, train

RULE = FirstSeconds(20.0)
SETUP = TrainingSetup(helpers.REST_VS_TASK, baseline_rule=RULE)
LDA = {"lda": shrinkage_lda}


def dataset(root: Path) -> Path:
    """Return a new dataset whose config maps the synthetic markers, with a 20 s baseline."""
    folder = create_dataset(root / "study", "study")
    save_config(folder, DatasetConfig("motor", SessionSettings(helpers.SYNTHETIC_MARKERS, RULE)))
    return folder


def add_run(folder: Path, subject: str, run: int, recording: Recording) -> Path:
    """Import ``recording`` as run ``run`` of ``subject`` and return its file."""
    source = helpers.write_snirf(recording, folder.parent / f"{subject}-{run}.snirf")
    target = recording_path(folder, subject, "motor", run)
    import_recording(source, target)
    return target


def touch_run(folder: Path, subject: str, run: str) -> Path:
    """Return an empty recording file named for ``run`` of ``subject``, enough to be listed."""
    path = folder / f"sub-{subject}" / "nirs" / f"sub-{subject}_task-motor_run-{run}_nirs.snirf"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch()
    return path


def result(subject: str, bad_pairs: tuple[int, int], lda: float, svm: float) -> SubjectResult:
    return SubjectResult(subject, bad_pairs, {"lda": lda, "svm": svm})


def test_a_subject_needs_two_runs_and_gets_its_two_lowest_numbers(tmp_path: Path) -> None:
    two = touch_run(tmp_path, "01", "1"), touch_run(tmp_path, "01", "2")
    touch_run(tmp_path, "01", "10")
    touch_run(tmp_path, "02", "1")

    assert first_two_runs(tmp_path) == {"01": two}


def test_a_subject_is_scored_by_the_session_on_the_second_run(
    tmp_path: Path, rng: np.random.Generator
) -> None:
    folder = dataset(tmp_path)
    first = add_run(folder, "01", 1, helpers.classify_recording(rng, uncoupled_pairs=(2,)))
    second = add_run(folder, "01", 2, helpers.classify_recording(rng))
    saved = tmp_path / "models"
    saved.mkdir()

    found = score_subject("01", first, second, SETUP, LDA, saved)

    alone = tmp_path / "alone.json"
    save_model(alone, train([TrainingItem(first)], SETUP, "alone", "lda", shrinkage_lda))
    status = evaluate(second, alone)
    assert all(check.level is CheckLevel.PASSED for check in status.checks)
    assert status.scores.seconds.n_scored > 0
    assert found == SubjectResult(
        "01", (1, 0), {"lda": float(status.scores.seconds.balanced_accuracy)}
    )


def test_the_bad_pairs_of_the_second_run_count_too(
    tmp_path: Path, rng: np.random.Generator
) -> None:
    folder = dataset(tmp_path)
    first = add_run(folder, "01", 1, helpers.classify_recording(rng))
    second = add_run(folder, "01", 2, helpers.classify_recording(rng, uncoupled_pairs=(1, 2)))
    saved = tmp_path / "models"
    saved.mkdir()

    found = score_subject("01", first, second, SETUP, LDA, saved)

    assert found.bad_pairs == (0, 2)


def test_the_experiment_scores_each_subject_with_two_runs_and_leaves_the_dataset(
    tmp_path: Path, rng: np.random.Generator
) -> None:
    folder = dataset(tmp_path)
    add_run(folder, "01", 1, helpers.classify_recording(rng))
    add_run(folder, "01", 2, helpers.classify_recording(rng))
    add_run(folder, "02", 1, helpers.classify_recording(rng))

    results = run_to_run(folder, SETUP, LDA)

    assert [found.subject for found in results] == ["01"]
    assert list(results[0].balanced_accuracy) == ["lda"]
    assert models(folder) == []


def test_an_experiment_without_a_subject_with_two_runs_is_refused(
    tmp_path: Path, rng: np.random.Generator
) -> None:
    folder = dataset(tmp_path)
    add_run(folder, "01", 1, helpers.classify_recording(rng))

    with pytest.raises(ValueError, match="No subject in .* has two or more runs"):
        run_to_run(folder, SETUP, LDA)


def test_the_summary_is_the_mean_sample_sd_and_t_interval() -> None:
    found = summarize([1.0, 2.0, 3.0, 4.0, 5.0, 6.0])

    # SD √3.5; t(5) at 97.5 % is 2.570582 (a t table).
    margin = 2.570582 * np.sqrt(3.5) / np.sqrt(6)
    assert found.n == 6
    assert found.mean == 3.5
    assert found.sd == pytest.approx(np.sqrt(3.5))
    assert found.ci_low == pytest.approx(3.5 - margin, abs=1e-5)
    assert found.ci_high == pytest.approx(3.5 + margin, abs=1e-5)


def test_a_summary_needs_two_values() -> None:
    with pytest.raises(ValueError, match="two or more values; got 1"):
        summarize([0.5])


def test_the_worse_run_decides_the_group() -> None:
    clean = result("01", (0, 2), 0.9, 0.8)
    bad_in_first = result("02", (3, 0), 0.7, 0.8)
    bad_in_second = result("03", (0, 3), 0.6, 0.6)
    results = [clean, bad_in_first, bad_in_second]

    groups = split_by_quality(results, 2)

    assert groups == {
        "At most 2 bad pairs": [clean],
        "More than 2 bad pairs": [bad_in_first, bad_in_second],
        "All subjects": results,
    }


def test_the_scores_are_the_accuracies_then_paired_differences_from_the_first() -> None:
    found = scores([result("01", (0, 0), 0.9, 0.8), result("02", (0, 0), 0.7, 0.8)])

    assert list(found) == ["lda", "svm", "svm minus lda"]
    np.testing.assert_array_equal(found["lda"], [0.9, 0.7])
    np.testing.assert_allclose(found["svm minus lda"], [-0.1, 0.1])


def test_the_text_lists_each_subject_and_says_when_a_group_is_too_small() -> None:
    results = [
        result("01", (0, 1), 0.9, 0.8),
        result("02", (2, 0), 0.7, 0.75),
        result("03", (9, 4), 0.6, 0.6),
    ]

    lines = results_text(results, 2).splitlines()

    assert lines[1].split() == ["01", "0,", "1", "0.900", "0.800"]
    assert lines[3].split() == ["03", "9,", "4", "0.600", "0.600"]
    mean_of_two = summarize([0.9, 0.7])
    assert any(
        line.startswith("At most 2 bad pairs")
        and f"{mean_of_two.mean:.3f}" in line
        and f"{mean_of_two.ci_low:.3f} to {mean_of_two.ci_high:.3f}" in line
        for line in lines
    )
    assert any(
        line.startswith("More than 2 bad pairs") and "too few subjects" in line for line in lines
    )
    assert sum(line.startswith("All subjects") for line in lines) == 3
