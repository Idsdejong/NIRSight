"""F4's panel a: each configuration at its filter's group delay at 0.1 Hz, without W/2."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import pytest

from tools.figures import make_figures, rq4_figure

RECORD = rq4_figure.RECORD


def test_the_open_access_choice_sits_at_its_filter_delay() -> None:
    points = rq4_figure.read_points(RECORD / "open-test")
    with open(RECORD / "choices.csv", newline="", encoding="utf-8") as file:
        (chosen,) = [
            row
            for row in csv.DictReader(file)
            if (row["unit"], row["pool"]) == ("open-develop", "overall")
        ]

    delay, _ = rq4_figure.fair_result("open-test", RECORD / "open-test", points)

    assert delay == pytest.approx(float(chosen["group_delay_seconds"]))
    assert (
        f"{delay:.1f}" == make_figures.read_macros(RECORD / "numbers.tex")["sweepChosenFilterDelay"]
    )


def test_every_known_filter_delay_plus_half_the_window_is_the_records_total() -> None:
    for unit, _, _ in rq4_figure.DATASETS:
        points = rq4_figure.read_points(RECORD / unit)
        assert all(rq4_figure.adds_up(item) for item in points)
        scored = [item for item in points if not math.isnan(item.objective)]
        assert rq4_figure.left_out(scored) == 180


def write_nested(folder: Path, delays: dict[str, float | None]) -> Path:
    """Write an own recording's settings and nested choices: one fold per configuration."""
    folder.mkdir()
    settings = {
        "configurations": [
            {"model": "lda", "id": name, "group_delay_seconds": delay}
            for name, delay in delays.items()
        ],
        "nested": {"objective": 0.7, "mean_total_delay_seconds": 0.0},
    }
    (folder / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
    with open(folder / "nested-choices.csv", "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["graded_run", "pool", "model", "configuration"])
        for run, name in enumerate(delays, start=1):
            writer.writerow([run, "lda", "lda", name])
            writer.writerow([run, "overall", "lda", name])
    return folder


def test_a_fold_without_a_known_filter_delay_counts_zero(tmp_path: Path) -> None:
    folder = write_nested(tmp_path / "own", {"a": 1.0, "b": 2.0, "detrend": None})

    delay, unknown = rq4_figure.nested_filter_delay(folder)

    assert (delay, unknown) == (pytest.approx(1.0), 1)  # (1 + 2 + 0) / 3: a lower bound
    assert rq4_figure.fair_result("own", folder, []) == (pytest.approx(1.0), 0.7)


def test_the_jitter_is_small_and_the_same_every_time() -> None:
    points = rq4_figure.read_points(RECORD / "own-fixed")

    shifts = [rq4_figure.jitter(item) for item in points]

    assert shifts == [rq4_figure.jitter(item) for item in points]
    assert max(abs(shift) for shift in shifts) <= rq4_figure.JITTER_SECONDS
    assert len(set(shifts)) > len(shifts) // 2


def test_check_f4_stops_when_the_choice_isnt_at_the_records_filter_delay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    read_macros = make_figures.read_macros

    def shifted(path: Path) -> dict[str, str]:
        return read_macros(path) | {"sweepChosenFilterDelay": "2.4"}  # 1.9 + W/2 at W = 1

    monkeypatch.setattr(make_figures, "read_macros", shifted)
    checks = make_figures.Checks()
    make_figures.check_f4(checks)

    assert checks.failed == [
        "F4a open-access choice at its filter delay (\\sweepChosenFilterDelay): 1.9 against 2.4"
    ]
