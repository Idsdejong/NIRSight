"""The sweep record's post hoc numbers: selection optimism against the right default, and two
groups of subjects compared, from the files the report writes."""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.experiments import sweep_report
from tools.experiments.paper_numbers import compute_number
from tools.experiments.subject_statistics import mann_whitney_test

SUBJECTS = ["02", "04", "05"]
PROGRAM_DEFAULT = ("lda", "lda-default")
POOLS = {"lda": ("lda", "lda-chosen"), "logistic": ("logistic", "lr-chosen")}
POOLS["overall"] = POOLS["logistic"]
DEFAULTS = {"lda": "lda-default", "logistic": "lr-default"}


def by_subject(*values: float) -> dict[str, float]:
    return dict(zip(SUBJECTS, values, strict=True))


DEV = {
    PROGRAM_DEFAULT: by_subject(0.60, 0.70, 0.65),
    ("lda", "lda-chosen"): by_subject(0.65, 0.72, 0.70),
    ("logistic", "lr-default"): by_subject(0.55, 0.60, 0.65),
    ("logistic", "lr-chosen"): by_subject(0.70, 0.75, 0.72),
}
TESTED = {
    PROGRAM_DEFAULT: by_subject(0.62, 0.66, 0.64),
    ("lda", "lda-chosen"): by_subject(0.60, 0.70, 0.66),
    ("logistic", "lr-default"): by_subject(0.58, 0.61, 0.63),
    ("logistic", "lr-chosen"): by_subject(0.63, 0.64, 0.70),
}


def test_the_optimism_is_the_development_gain_minus_the_test_gain_against_the_right_default() -> (
    None
):
    rows = sweep_report.selection_rows(
        POOLS, PROGRAM_DEFAULT, DEFAULTS, DEV, TESTED, SUBJECTS, None, None, None
    )

    assert {row["metric"] for row in rows} == {"objective"}  # no curves: no values at 3 or 6 s
    overall = {row["subject"]: row for row in rows if row["pool"] == "overall"}
    # The overall choice against the program's default (LDA), not its own model's.
    assert overall["02"]["default_configuration"] == "lda-default"
    assert overall["02"]["dev_gain"] == pytest.approx(0.70 - 0.60)
    assert overall["02"]["test_gain"] == pytest.approx(0.63 - 0.62)
    assert overall["02"]["optimism"] == pytest.approx(0.10 - 0.01)
    logistic = {row["subject"]: row for row in rows if row["pool"] == "logistic"}
    assert logistic["04"]["default_configuration"] == "lr-default"  # that model's own default
    assert logistic["04"]["optimism"] == pytest.approx((0.75 - 0.60) - (0.64 - 0.61))


def test_the_values_at_3_and_6_s_come_from_both_stages_curves() -> None:
    def curve(value: float) -> dict[str, dict[float, float]]:
        return {s: {float(t): value for t in range(-5, 16)} for s in SUBJECTS}

    dev_curves = {
        key: curve(DEV[key]["02"]) for key in (POOLS["overall"], PROGRAM_DEFAULT)
    }  # flat curves: each subject's value at every t
    dev = {key: {s: DEV[key]["02"] for s in SUBJECTS} for key in DEV}
    rows = sweep_report.selection_rows(
        POOLS, PROGRAM_DEFAULT, DEFAULTS, dev, TESTED, SUBJECTS, dev_curves,
        {"overall": curve(0.68)}, curve(0.66),
    )  # fmt: skip

    at_three = [row for row in rows if row["metric"] == "t3"]
    assert {row["pool"] for row in at_three} == {"overall"}
    assert at_three[0]["dev_gain"] == pytest.approx(0.70 - 0.60)
    assert at_three[0]["test_gain"] == pytest.approx(0.68 - 0.66)


def test_a_development_curve_that_doesnt_give_its_objective_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "curves-two.csv"
    lines = ["subject,split,model,configuration,round,t_seconds,balanced_accuracy"]
    lines += [f"02,run-1-to-3,lda,lda-default,all,{t}.0,0.6" for t in range(1, 11)]
    lines += [f"02,run-3-to-1,lda,lda-default,all,{t}.0,0.8" for t in range(1, 11)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    found = sweep_report.develop_curves(path, {PROGRAM_DEFAULT: {"02": 0.7}})

    assert found[PROGRAM_DEFAULT]["02"][3.0] == pytest.approx(0.7)  # the mean of the two splits
    with pytest.raises(ValueError, match="curve and objective differ"):
        sweep_report.develop_curves(path, {PROGRAM_DEFAULT: {"02": 0.71}})
    assert sweep_report.develop_curves(tmp_path / "none.csv", {}) is None


def test_the_post_hoc_numbers_come_from_the_files_written(tmp_path: Path) -> None:
    subjects = ["01", "02", "03", "04", "05"]
    tested = {
        POOLS["overall"]: dict(zip(subjects, (0.80, 0.75, 0.60, 0.55, 0.65), strict=True)),
        PROGRAM_DEFAULT: dict(zip(subjects, (0.70, 0.72, 0.62, 0.60, 0.61), strict=True)),
    }
    dev = {key: {s: values[s] + 0.05 for s in subjects} for key, values in tested.items()}
    selection = sweep_report.selection_rows(
        {"overall": POOLS["overall"]}, PROGRAM_DEFAULT, {}, dev, tested, subjects, None, None, None
    )
    quality = sweep_report.quality_rows(
        POOLS["overall"], PROGRAM_DEFAULT, tested, subjects, ["01", "02"]
    )
    sweep_report.write_csv(tmp_path / sweep_report.SELECTION_FILE, selection)
    sweep_report.write_csv(tmp_path / sweep_report.QUALITY_FILE, quality)

    numbers = {item.name: item for item in sweep_report.post_hoc_numbers(selection)}

    assert len(numbers) == 7 * 3 + 3 + 2 * (2 * 3 + 2)  # objective only, then the two groups
    gain = compute_number(tmp_path, numbers["sweepSelectionDevGainObjectiveMean"])
    assert gain == pytest.approx(0.67 - 0.65)  # 0.05 added to both on development: no optimism
    assert compute_number(tmp_path, numbers["sweepSelectionOptimismObjectiveMean"]) == (
        pytest.approx(0.0)
    )
    assert compute_number(tmp_path, numbers["sweepQualityChosenGoodMean"]) == pytest.approx(0.775)
    assert compute_number(tmp_path, numbers["sweepQualityChosenDifference"]) == pytest.approx(
        0.775 - 0.60
    )
    expected = mann_whitney_test([0.80, 0.75], [0.60, 0.55, 0.65]).p_value
    assert compute_number(tmp_path, numbers["sweepQualityChosenP"]) == pytest.approx(expected)
