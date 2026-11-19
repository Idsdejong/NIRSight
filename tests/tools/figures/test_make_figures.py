"""The paper's figures and tables, made from the committed records."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tools.figures import make_figures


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


def test_t2_types_no_number(tmp_path: Path) -> None:
    make_figures.make(tmp_path / "figures", tmp_path / "tables", lambda _: None)

    table = (tmp_path / "tables" / "t2-regimes.tex").read_text(encoding="utf-8")
    body = "\n".join(line for line in table.splitlines() if not line.startswith("%"))
    macros = make_figures.read_macros(
        make_figures.REGIMES_RECORD / "numbers.tex"
    ) | make_figures.read_macros(make_figures.SWEEP_RECORD / "numbers.tex")
    used = re.findall(r"\\((?:regimes|sweepSelection)[A-Za-z]+)", body)
    assert used and all(name in macros for name in used)
    # Digits only in units, spacing and column specs: no value is typed by hand.
    assert not re.search(r"\d\.\d", body)


def test_a_value_that_differs_from_its_record_stops_before_writing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(make_figures, "RECORD_TOTALS", {"Chosen": "3.8", "Default": "6.6"})

    with pytest.raises(SystemExit, match="F4 chosen total"):
        make_figures.make(tmp_path / "figures", tmp_path / "tables", lambda _: None)
    assert not (tmp_path / "figures").exists()
    assert not (tmp_path / "tables").exists()
