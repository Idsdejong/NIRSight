"""Tests for batch/summary.py: means over groups, seed averaging, paired differences, the p rule
and errors, on hand-made results rows."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from scipy.stats import wilcoxon

from fnirs_analyses.batch import summary
from fnirs_analyses.batch.summary import MIN_GROUPS_FOR_P, summarize, summary_markdown
from fnirs_analyses.core.json_files import write_json

RECORD = {
    "name": "test",
    "evaluation": "last_run_held_out",
    "reference": "svm",
    "candidates": [{"name": "svm"}, {"name": "lda"}],
    "tasks": [{"name": "rest vs task"}],
    "seeds": [0],
    "git_commit": "0123456789abcdef0123456789abcdef01234567",
    "git_dirty": True,
    "started": "2026-10-29T12:00:00+00:00",
    "groups_without_a_fold": [
        {"group": "S15", "reason": "1 usable run(s); last_run_held_out needs more"}
    ],
}


def row(candidate: str, group: str, value: float, **changes: object) -> dict[str, str]:
    values = {
        "candidate": candidate,
        "task": "rest vs task",
        "seed": "0",
        "group": group,
        "fold": group,
        "balanced_accuracy": value,
        "accuracy": value,
        "chance": 0.5,
        "blocks_right": 3,
        "blocks_completed": 4,
        "median_switch_seconds": 6.0,
        "switches_per_minute": 2.0,
        "n_scored": 300,
        "error": "",
        **changes,
    }
    return {key: str(value) for key, value in values.items()}


def table_line(text: str, first_cell: str, after: str = "") -> list[str]:
    """Return the cells of the first table row starting with ``first_cell`` after ``after``."""
    start = text.index(after) if after else 0
    for line in text[start:].splitlines():
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if line.startswith("|") and cells[0] == first_cell:
            return cells
    raise AssertionError(f"no row {first_cell!r}")


def test_means_over_groups_with_chance() -> None:
    rows = [row("svm", "S01", 0.6), row("svm", "S02", 0.8), row("lda", "S01", 0.7)]

    text = summary_markdown(rows, RECORD)

    assert text.startswith("# Batch test: summary\n")
    assert "git 0123456 (with uncommitted changes)" in text
    assert "Groups without a fold: S15: 1 usable run(s); last_run_held_out needs more." in text
    assert "## rest vs task (chance 0.50)" in text
    svm = table_line(text, "svm")
    assert svm[:3] == ["svm", "2", f"0.700 ± {np.std([0.6, 0.8], ddof=1):.3f}"]
    assert svm[4] == "0.75 ± 0.00"  # 3 of 4 blocks in both groups
    assert table_line(text, "lda")[:3] == ["lda", "1", "0.700"]


def test_seeds_are_averaged_per_group_first() -> None:
    rows = [
        row("svm", "S01", 0.6, seed=0),
        row("svm", "S01", 0.8, seed=1),
        row("svm", "S02", 0.9),
        row("lda", "S01", 0.7),
    ]

    text = summary_markdown(rows, {**RECORD, "seeds": [0, 1]})

    assert table_line(text, "svm")[:3] == ["svm", "2", f"0.800 ± {np.std([0.7, 0.9], ddof=1):.3f}"]


def test_paired_differences_against_the_reference() -> None:
    svm = [0.60, 0.70, 0.80]
    lda = [0.70, 0.70, 0.75]
    rows = [row("svm", f"S0{i}", value) for i, value in enumerate(svm, start=1)]
    rows += [row("lda", f"S0{i}", value) for i, value in enumerate(lda, start=1)]
    rows.append(row("lda", "S09", 0.9))  # no svm result for S09: not paired

    text = summary_markdown(rows, RECORD)

    paired = table_line(text, "lda", after="### Balanced accuracy: paired against svm")
    differences = np.array(lda) - np.array(svm)
    assert paired == [
        "lda",
        "3",
        f"{differences.mean():+.3f} ± {np.std(differences, ddof=1):.3f}",
        "1 / 1 / 1",
        "–",
    ]
    per_group = table_line(text, "S09", after="### Balanced accuracy: paired against svm")
    assert per_group == ["S09", "–", "0.900"]


def test_a_lower_switch_delay_counts_as_better() -> None:
    metric = next(m for m in summary.METRICS if m.label == "Median switch delay")

    cells = summary._paired_cells("lda", np.array([-1.0, -2.0, 0.5]), metric)

    assert cells[3] == "2 / 0 / 1"


def test_a_p_value_from_six_groups_on() -> None:
    n = MIN_GROUPS_FOR_P
    svm = np.linspace(0.6, 0.8, n)
    lda = svm + np.array([0.05, 0.02, 0.04, -0.01, 0.03, 0.06])
    rows = [row("svm", f"S{i:02d}", value) for i, value in enumerate(svm)]
    rows += [row("lda", f"S{i:02d}", value) for i, value in enumerate(lda)]

    text = summary_markdown(rows, RECORD)

    expected = wilcoxon(lda - svm, zero_method="wilcox").pvalue
    paired = table_line(text, "lda", after="### Balanced accuracy: paired against svm")
    assert paired[4] == f"{expected:.3f}"
    fewer = summary_markdown(rows[: n - 1] + rows[n : 2 * n - 1], RECORD)
    assert table_line(fewer, "lda", after="paired against svm")[4] == "–"


def test_without_a_reference_there_are_no_paired_differences() -> None:
    rows = [row("svm", "S01", 0.6), row("lda", "S01", 0.7)]

    text = summary_markdown(rows, {**RECORD, "reference": None})

    assert "paired against" not in text
    assert table_line(text, "lda")[0] == "lda"


def test_errors_are_listed_and_left_out_of_the_means() -> None:
    rows = [
        row("svm", "S01", 0.6),
        row("lda", "S01", 0.7),
        row("lda", "S02", 0.0, balanced_accuracy="", error="Class 1 has no training windows"),
    ]

    text = summary_markdown(rows, RECORD)

    assert table_line(text, "lda")[:3] == ["lda", "1", "0.700"]
    assert "## Errors\n\n- lda · rest vs task · S02: Class 1 has no training windows" in text


def test_empty_values_are_left_out_of_the_means() -> None:
    rows = [
        row("svm", "S01", 0.6),
        row("svm", "S02", 0.8, median_switch_seconds="", blocks_completed=0),
        row("lda", "S01", 0.7),
    ]

    text = summary_markdown(rows, RECORD)

    svm = table_line(text, "svm")
    assert svm[4] == "0.75"  # S02 completed no block
    assert svm[5] == "6.0 s"


def test_a_task_without_results() -> None:
    text = summary_markdown([], {**RECORD, "tasks": [{"name": "rest vs task"}]})

    assert "## rest vs task\n\nNo results." in text


def test_summarize_reads_the_folder(tmp_path: Path) -> None:
    rows = [row("svm", "S01", 0.6), row("lda", "S01", 0.7)]
    columns = list(rows[0])
    lines = [",".join(columns), *(",".join(r[c] for c in columns) for r in rows)]
    (tmp_path / "results.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_json(tmp_path / "settings.json", RECORD)

    path = summarize(tmp_path)

    assert path == tmp_path / "summary.md"
    assert path.read_text(encoding="utf-8") == summary_markdown(rows, RECORD)


@pytest.mark.parametrize("value", ["", "nan", "x"])
def test_unreadable_numbers_are_empty(value: str) -> None:
    rows = [row("svm", "S01", 0.6), row("lda", "S01", 0.7, accuracy=value)]

    assert table_line(summary_markdown(rows, RECORD), "lda")[3] == "–"
