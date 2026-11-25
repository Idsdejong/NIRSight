"""RQ4's sweep record: the paired comparisons, the optimism, the resolution pairs and the peak
from the units' files, and the committed numbers from the committed record."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest

from tools.experiments import rq4_report
from tools.experiments.paper_numbers import read_rows
from tools.experiments.subject_statistics import holm, wilcoxon_test

TIMES = [f"t{t:+g}" for t in range(-5, 11)]


def selected_row(pool: str, model: str, subject: str, on_dev: float, level: float) -> dict:
    """A ``selected.csv`` row whose curve is ``level`` at every time, so its objective is too."""
    return {
        "pool": pool,
        "model": model,
        "configuration": f"{model}-id",
        "subject": subject,
        "objective_on_dev": str(on_dev),
        "objective": str(level),
        **{name: str(level) for name in TIMES},
    }


def test_development_objectives_average_each_subjects_splits() -> None:
    rows = [
        {"model": "lda", "configuration": "a", "subject": "02", "objective": "0.6"},
        {"model": "lda", "configuration": "a", "subject": "02", "objective": "0.8"},
        {"model": "svm", "configuration": "a", "subject": "02", "objective": "0.5"},
    ]
    found = rq4_report.development_objectives(rows)
    # The same id under another model is another configuration.
    assert found == {("lda", "a"): {"02": pytest.approx(0.7)}, ("svm", "a"): {"02": 0.5}}


def subjects_of(levels: dict[str, dict[str, float]], dev: dict[str, float]) -> list[dict]:
    """Return ``subject_rows`` for pools ``lda`` and ``logistic`` (the overall choice's model),
    with development scores for the subjects in ``dev``; 01 and 02 have good signal."""
    models = {"lda": "lda", "logistic": "logistic", "overall": "logistic"}
    development = {}
    selected = []
    for pool, model in models.items():
        on_dev = {subject: dev[subject] + (0.01 if model == "lda" else 0) for subject in dev}
        development[model, f"{model}-id"] = on_dev
        for subject, level in levels[model].items():
            selected.append(
                selected_row(pool, model, subject, np.mean(list(on_dev.values())), level)
            )
    return rq4_report.subject_rows(selected, development, ["01", "02"])


LEVELS = {
    "lda": {"01": 0.70, "02": 0.60, "03": 0.75, "04": 0.66},
    "logistic": {"01": 0.72, "02": 0.65, "03": 0.70, "04": 0.70},
}
DEV = {"02": 0.70, "03": 0.68, "04": 0.71}


def test_each_model_is_compared_with_the_overall_choice_and_holm_corrected() -> None:
    subjects = subjects_of(LEVELS, DEV)
    rows = {(row["comparison"], row["group"]): row for row in rq4_report.comparison_rows(subjects)}
    # The overall choice's own model isn't compared with itself.
    assert set(rows) == {
        ("lda minus overall", "all"),
        ("lda minus overall", "good"),
        ("optimism", "all"),
    }
    differences = np.array(
        [LEVELS["lda"][s] - LEVELS["logistic"][s] for s in sorted(LEVELS["lda"])]
    )
    found = rows["lda minus overall", "all"]
    assert found["mean"] == pytest.approx(differences.mean())
    assert found["p"] == pytest.approx(wilcoxon_test(differences).p_value)
    assert found["p_holm"] == pytest.approx(holm({"x": found["p"]})["x"])


def test_the_optimism_is_development_minus_test_for_the_development_subjects_only() -> None:
    subjects = subjects_of(LEVELS, DEV)
    (optimism,) = [
        row for row in rq4_report.comparison_rows(subjects) if row["comparison"] == "optimism"
    ]
    expected = [DEV[s] - LEVELS["logistic"][s] for s in DEV]
    assert optimism["n"] == 3
    assert optimism["mean"] == pytest.approx(np.mean(expected))
    assert optimism["positive"] == sum(value > 0 for value in expected)
    assert optimism["p_holm"] == ""
    (no_dev,) = [r for r in subjects if r["pool"] == "overall" and r["subject"] == "01"]
    assert no_dev["develop"] == "no" and no_dev["good"] == "yes"


def test_a_committed_choice_its_development_scores_dont_give_is_refused() -> None:
    selected = [selected_row("overall", "lda", "02", 0.9, 0.7)]
    with pytest.raises(ValueError, match="development objectives"):
        rq4_report.subject_rows(selected, {("lda", "lda-id"): {"02": 0.7}}, [])


def test_the_peak_is_the_highest_mean_from_onset_on() -> None:
    selected = []
    for subject in ("01", "02"):
        row = selected_row("overall", "lda", subject, 0.7, 0.5)
        row["t-5"] = "0.95"  # higher, but before onset
        row["t+4"], row["t+6"] = "0.8", "0.8"  # a tie: the first wins
        selected.append(row)
    rows = rq4_report.curve_rows(selected, ["01", "02"])
    peaks = [(row["group"], row["t_seconds"]) for row in rows if row["peak"] == "yes"]
    assert peaks == [("all", 4.0), ("good", 4.0)]


def factorial_row(
    model: str, window: str, resolution: str, objective: str, block="factorial"
) -> dict:
    return {
        "model": model,
        "block": block,
        "window_seconds": window,
        "features": "mean",
        "kept": "all",
        "common_average": "off",
        "resolution": resolution,
        "objective": objective,
    }


def test_the_resolution_pairs_differ_only_in_resolution_and_skip_failures() -> None:
    rows = [
        factorial_row("lda", "4.0", "second", "0.72"),
        factorial_row("lda", "4.0", "window", "0.70"),
        factorial_row("svm", "4.0", "second", "0.60"),  # svm's whole window is another model's
        factorial_row("lda", "10.0", "second", "nan"),  # failed: no pair
        factorial_row("lda", "10.0", "window", "0.65"),
        factorial_row("lda", "1.0", "window", "0.60"),  # one resolution at 1 s
        factorial_row("svm", "4.0", "window", "0.50", block="screen"),  # not the factorial
    ]
    (pair,) = rq4_report.resolution_rows("open-test", rows)
    assert (pair["model"], pair["window_seconds"]) == ("lda", "4.0")
    assert pair["difference"] == pytest.approx(0.02)
    assert pair["positive"] == 1


RECORD = rq4_report.RECORD


@pytest.mark.skipif(not (RECORD / "open-test" / "selected.csv").is_file(), reason="no record")
def test_the_committed_numbers_come_from_the_committed_record(tmp_path: Path) -> None:
    tables = rq4_report.write_record(RECORD, tmp_path)
    committed = (RECORD / rq4_report.NUMBERS_FILE).read_text(encoding="utf-8")
    assert (tmp_path / rq4_report.NUMBERS_FILE).read_text(encoding="utf-8") == committed
    assert committed.startswith("% Generated from the experiment records; don't edit by hand.\n")
    (chosen,) = [
        r
        for r in tables[rq4_report.CHOICES_FILE]
        if r["unit"] == "open-develop" and r["pool"] == "overall"
    ]
    assert (chosen["model"], chosen["configuration"]) == ("logistic", "d3db289f1a")
    assert chosen["objective_chosen_on"] == pytest.approx(0.718, abs=5e-4)
    assert chosen["objective_graded"] == pytest.approx(0.703, abs=5e-4)
    nested = {row["unit"]: row for row in tables[rq4_report.NESTED_FILE]}
    assert nested["own-balanced"]["objective"] == pytest.approx(0.700, abs=5e-4)
    assert nested["own-fixed"]["objective"] == pytest.approx(0.898, abs=5e-4)
    assert all(row["failed"] == 22 for row in tables[rq4_report.COUNTS_FILE])
    for name in rq4_report.CHOICES_FILE, rq4_report.COMPARISONS_FILE, rq4_report.NESTED_FILE:
        written = read_rows(tmp_path / name)
        assert written == read_rows(RECORD / name)
    assert not any(math.isnan(row["p"]) for row in tables[rq4_report.COMPARISONS_FILE])
