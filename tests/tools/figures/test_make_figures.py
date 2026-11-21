"""The paper's figures and tables, made from the committed records."""

from __future__ import annotations

import csv
import re
from pathlib import Path

import numpy as np
import pytest

from tools.figures import make_figures

TIMES = np.arange(-5.0, 11.0)
WORDS = {"L1": "LOne", "L1 matched": "LOneMatched"}


def write_own_record(
    folder: Path,
    prefix: str,
    rise: dict[str, str] | None = None,
    *,
    before_onset: dict[str, str] | None = None,
    matched: bool = True,
) -> Path:
    """Write a small own-recording record in the committed records' schema: two curves under the
    chosen configuration (only L1 without ``matched``), their objectives (and a rise and a
    before-onset row when given) and the macros T2 names."""
    folder.mkdir(parents=True)
    curves = {"L1": 0.5 + 0.02 * np.clip(TIMES, 0, None)}
    if matched:
        curves["L1 matched"] = 0.55 + 0.01 * np.clip(TIMES, 0, None)
    with (folder / "curves-schemes.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(
            ["configuration", "curve", "chance", "t_seconds", "balanced_accuracy"]
            + ["ci_low", "ci_high", "trials"]
        )
        for name, values in curves.items():
            for t, value in zip(TIMES, values, strict=True):
                writer.writerow(["chosen", name, 0.5, t, value, value - 0.05, value + 0.05, 100])
    header = ["configuration", "curve", "quantity", "chance", "value", "ci_low", "ci_high"]
    header += ["t_seconds", "trials", "test", "against", "p", "p_holm"]
    with (folder / "comparisons.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, header, restval="")
        writer.writeheader()
        for name, values in curves.items():
            objective = float(values[(TIMES >= 1) & (TIMES <= 10)].mean())
            writer.writerow(
                {"configuration": "chosen", "curve": name, "quantity": "objective"}
                | {"chance": 0.5, "value": objective}
            )
        if rise is not None:
            writer.writerow({"configuration": "chosen", "curve": "L1", "quantity": "rise"} | rise)
        if before_onset is not None:
            writer.writerow(
                {"configuration": "chosen", "curve": "L1", "quantity": "before_onset"}
                | before_onset
            )
    lines = []
    for name, values in curves.items():
        stem = f"\\{prefix}{WORDS[name]}"
        inside = (TIMES >= 0) & (TIMES <= 10)
        best = int(np.flatnonzero(inside)[np.argmax(values[inside])])
        for quantity, value in (
            ("ObjectiveMean", f"{values[(TIMES >= 1) & (TIMES <= 10)].mean():.3f}"),
            ("BeforeOnsetMean", f"{values[(TIMES >= -5) & (TIMES <= -1)].mean():.3f}"),
            ("AtZeroMean", f"{values[TIMES == 0][0]:.3f}"),
            ("PeakMean", f"{values[best]:.3f}"),
            ("PeakTime", f"{TIMES[best]:.0f}"),
        ):
            lines.append(f"\\newcommand{{{stem}{quantity}}}{{{value}}}")
    (folder / "numbers.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return folder


@pytest.fixture
def predictable_only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A small predictable-order record in place of the committed one; no balanced or fixed-order
    record."""
    record = write_own_record(tmp_path / "own-recording-predictable", "pred")
    monkeypatch.setattr(make_figures, "PREDICTABLE_RECORD", record)
    monkeypatch.setattr(make_figures, "BALANCED_RECORD", tmp_path / "own-recording-balanced")
    monkeypatch.setattr(make_figures, "FIXED_RECORD", tmp_path / "own-recording-fixed-order")
    return record


def test_the_figures_and_tables_come_from_the_committed_records(tmp_path: Path) -> None:
    figures, tables = tmp_path / "figures", tmp_path / "tables"
    lines: list[str] = []

    written = make_figures.make(figures, tables, lines.append)

    assert {path.name for path in written} == {
        "f2-time.pdf",
        "f2-time.png",
        "f3-sweep.pdf",
        "f3-sweep.png",
        "numbers.tex",
        "t2-regimes.tex",
    }
    assert lines and lines[-1].endswith("checks against the records passed.")
    for stem in ("f2-time", "f3-sweep"):
        pdf = (figures / f"{stem}.pdf").read_bytes()
        assert b"/FontFile2" in pdf  # TrueType (Type 42) fonts, embedded
        assert b"/Type3" not in pdf
        assert (figures / f"{stem}.png").stat().st_size > 0
    numbers = (figures / "numbers.tex").read_text(encoding="utf-8")
    assert "\\newcommand{\\delayChosenTotal}{3.9}" in numbers
    assert "\\newcommand{\\delayDefaultTotal}{6.6}" in numbers
    assert "\\newcommand{\\curveCausalAllAtZero}{0.492}" in numbers
    assert "\\newcommand{\\curveKFoldAllPeakTime}{4}" in numbers


def test_t2_types_no_number(tmp_path: Path, predictable_only: Path) -> None:
    make_figures.make(tmp_path / "figures", tmp_path / "tables", lambda _: None)

    table = (tmp_path / "tables" / "t2-regimes.tex").read_text(encoding="utf-8")
    body = "\n".join(line for line in table.splitlines() if not line.startswith("%"))
    macros = (
        make_figures.read_macros(make_figures.REGIMES_RECORD / "numbers.tex")
        | make_figures.read_macros(predictable_only / "numbers.tex")
        | make_figures.read_macros(tmp_path / "figures" / "numbers.tex")
    )
    used = re.findall(r"\\((?:regimes|curve|pred|bal|fix)[A-Za-z]+)", body)
    assert used and all(name in macros for name in used)
    assert {name[:4] for name in used} >= {"regi", "curv", "pred", "balL", "fixL"}
    # Digits only in units, spacing and column specs: no value is typed by hand.
    assert not re.search(r"\d\.\d", body)


def test_a_value_that_differs_from_its_record_stops_before_writing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, predictable_only: Path
) -> None:
    monkeypatch.setattr(make_figures, "RECORD_TOTALS", {"Chosen": "3.8", "Default": "6.6"})

    with pytest.raises(SystemExit, match="F4 chosen total"):
        make_figures.make(tmp_path / "figures", tmp_path / "tables", lambda _: None)
    assert not (tmp_path / "figures").exists()
    assert not (tmp_path / "tables").exists()


def test_without_the_balanced_record_its_macros_are_the_predictable_records(
    tmp_path: Path,
) -> None:
    predictable = write_own_record(tmp_path / "predictable", "pred")

    lines = make_figures.balanced_macros(predictable, tmp_path / "balanced").splitlines()

    names = make_figures.read_macros(predictable / "numbers.tex")
    assert lines[0] == "\\newcommand{\\balIsStandIn}{1}"
    assert lines[1:] == [f"\\newcommand{{\\bal{n[4:]}}}{{\\{n}}}" for n in names]
    assert "\\newcommand{\\balLOneAtZeroMean}{\\predLOneAtZeroMean}" in lines
    assert not (tmp_path / "balanced").exists()


def test_with_the_balanced_record_its_outcome_and_no_aliases(tmp_path: Path) -> None:
    predictable = write_own_record(tmp_path / "predictable", "pred")
    balanced = write_own_record(
        tmp_path / "balanced", "bal", {"value": "0.1", "ci_low": "0.04", "p_holm": "0.01"}
    )
    before = {path.name: path.read_bytes() for path in balanced.iterdir()}

    lines = make_figures.balanced_macros(predictable, balanced).splitlines()

    assert lines == ["\\newcommand{\\balIsStandIn}{0}", "\\newcommand{\\balOutcome}{A}"]
    assert {path.name: path.read_bytes() for path in balanced.iterdir()} == before


@pytest.mark.parametrize(
    ("ci_low", "p_holm", "outcome"),
    [
        ("0.04", "0.01", "A"),  # survives Holm, CI above zero
        ("0.04", "0.06", "B"),  # doesn't survive Holm
        ("-0.01", "0.01", "B"),  # CI reaches zero
    ],
)
def test_the_balanced_outcome(tmp_path: Path, ci_low: str, p_holm: str, outcome: str) -> None:
    record = write_own_record(
        tmp_path / "balanced", "bal", {"value": "0.1", "ci_low": ci_low, "p_holm": p_holm}
    )

    assert make_figures.balanced_outcome(record) == outcome


def test_the_balanced_outcome_needs_its_rise_row(tmp_path: Path) -> None:
    missing = write_own_record(tmp_path / "missing", "bal")
    empty = write_own_record(tmp_path / "empty", "bal", {"value": "0.1", "ci_low": "0.04"})

    with pytest.raises(ValueError, match="rise rows"):
        make_figures.balanced_outcome(missing)
    with pytest.raises(ValueError, match="no Holm p"):
        make_figures.balanced_outcome(empty)


def test_t2_puts_the_fixed_order_first_among_the_own_rows_and_pending() -> None:
    checks = make_figures.Checks()

    table = make_figures.t2_table({}, checks)  # every macro missing: each named once

    assert any("\\fixLOneBeforeOnsetMean exists" in line for line in checks.failed)
    assert not any("fixLOneMatched" in line for line in checks.failed)
    rows = [line for line in table.splitlines() if line.endswith("\\\\")]
    own = [row.split(" & ")[0] for row in rows[-4:]]
    assert own == ["Fixed order", "Predictable order", "Matched control", "Balanced order"]
    fixed = rows[-4]
    assert "\\pending{\\pctn{\\fixLOneBeforeOnsetMean}}" in fixed
    assert fixed.count("\\pending") == 4


def test_without_the_fixed_record_its_macros_are_the_predictable_records_but_matched(
    tmp_path: Path,
) -> None:
    predictable = write_own_record(tmp_path / "predictable", "pred")

    lines = make_figures.fixed_macros(predictable, tmp_path / "fixed").splitlines()

    names = [n for n in make_figures.read_macros(predictable / "numbers.tex") if "Matched" not in n]
    assert lines[0] == "\\newcommand{\\fixIsStandIn}{1}"
    assert lines[1:] == [f"\\newcommand{{\\fix{n[4:]}}}{{\\{n}}}" for n in names]
    assert "\\newcommand{\\fixLOneBeforeOnsetMean}{\\predLOneBeforeOnsetMean}" in lines
    assert not any("Matched" in line for line in lines)
    assert not (tmp_path / "fixed").exists()


def test_with_the_fixed_record_its_outcome_and_no_aliases(tmp_path: Path) -> None:
    predictable = write_own_record(tmp_path / "predictable", "pred")
    fixed = write_own_record(
        tmp_path / "fixed", "fix", before_onset={"value": "0.4", "p_holm": "0.01"}, matched=False
    )
    before = {path.name: path.read_bytes() for path in fixed.iterdir()}

    lines = make_figures.fixed_macros(predictable, fixed).splitlines()

    assert lines == ["\\newcommand{\\fixIsStandIn}{0}", "\\newcommand{\\fixOutcome}{R}"]
    assert {path.name: path.read_bytes() for path in fixed.iterdir()} == before


@pytest.mark.parametrize(
    ("value", "p_holm", "outcome"),
    [
        ("0.4", "0.01", "R"),  # below chance, survives Holm
        ("0.4", "0.06", "N"),  # doesn't survive Holm
        ("0.6", "0.01", "N"),  # above chance
    ],
)
def test_the_fixed_outcome(tmp_path: Path, value: str, p_holm: str, outcome: str) -> None:
    record = write_own_record(
        tmp_path / "fixed", "fix", before_onset={"value": value, "p_holm": p_holm}, matched=False
    )

    assert make_figures.fixed_outcome(record) == outcome


def test_the_fixed_outcome_needs_its_before_onset_row(tmp_path: Path) -> None:
    missing = write_own_record(tmp_path / "missing", "fix", matched=False)
    empty = write_own_record(
        tmp_path / "empty", "fix", before_onset={"value": "0.4"}, matched=False
    )

    with pytest.raises(ValueError, match="before-onset rows"):
        make_figures.fixed_outcome(missing)
    with pytest.raises(ValueError, match="no Holm p"):
        make_figures.fixed_outcome(empty)


def test_a_record_without_the_matched_control_checks_rest_vs_tap_only(tmp_path: Path) -> None:
    record = write_own_record(tmp_path / "fixed", "fix", matched=False)
    checks = make_figures.Checks()

    curves = make_figures.check_own(checks, record, "fix", make_figures.FIXED_CURVES)

    assert set(curves) == {"L1"}
    assert checks.passed and not checks.failed
    assert any("\\fixLOnePeakTime" in line for line in checks.passed)
    with pytest.raises(KeyError):
        make_figures.check_own(make_figures.Checks(), record, "fix")
