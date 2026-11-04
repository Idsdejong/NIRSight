"""A paper's numbers: from a record's CSV, or not at all."""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.experiments.paper_numbers import NamedNumber, compute_number, write_numbers


def write_csv(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def record(tmp_path: Path) -> Path:
    """Return a folder with a small ``selected.csv``."""
    write_csv(
        tmp_path / "selected.csv",
        "subject,scheme,t_seconds,balanced_accuracy\n"
        "01,L1,1.0,0.6\n"
        "02,L1,1.0,0.8\n"
        "03,L1,1.0,0.7\n"
        "01,L2,1.0,0.3\n"
        "02,L2,1.0,nan\n",
    )
    return tmp_path


def test_a_number_is_a_statistic_of_the_rows_it_names(record: Path) -> None:
    mean = NamedNumber("meanLOne", where={"scheme": "L1"})

    assert compute_number(record, mean) == pytest.approx(0.7)
    assert compute_number(record, NamedNumber("a", where={"scheme": "L1"}, statistic="max")) == 0.8
    assert compute_number(record, NamedNumber("a", where={"scheme": "L1"}, statistic="count")) == 3
    assert compute_number(record, NamedNumber("a", where={"subject": "01"}, statistic="min")) == 0.3
    assert compute_number(
        record, NamedNumber("a", where={"scheme": "L1"}, statistic="sd")
    ) == pytest.approx(0.1)


@pytest.mark.parametrize(
    ("number", "message"),
    [
        (NamedNumber("a", where={"scheme": "L9"}), "no row of selected.csv has"),
        (NamedNumber("a", where={"nope": "L1"}), "has no column 'nope'"),
        (NamedNumber("a", column="nope"), "has no column 'nope'"),
        (NamedNumber("a", where={"scheme": "L2"}), "has a value that isn't finite"),
        (NamedNumber("a", statistic="mode"), "unknown statistic 'mode'"),
        (NamedNumber("a", where={"subject": "03"}, statistic="sd"), "two or more values; got 1"),
        (NamedNumber("a", file="curves.csv"), "curves.csv is missing"),
    ],
    ids=[
        "no-row",
        "no-where-column",
        "no-value-column",
        "nan",
        "statistic",
        "sd-of-one-row",
        "no-file",
    ],
)
def test_a_number_that_cant_come_from_the_data_is_refused(
    record: Path, number: NamedNumber, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        compute_number(record, number)


def test_the_numbers_become_new_commands(record: Path, tmp_path: Path) -> None:
    path = tmp_path / "paper" / "numbers.tex"

    write_numbers(
        path,
        record,
        [
            NamedNumber("meanLOne", where={"scheme": "L1"}),
            NamedNumber(
                "subjectsLOne", where={"scheme": "L1"}, statistic="count", number_format=".0f"
            ),
        ],
    )

    assert path.read_text(encoding="utf-8").splitlines()[1:] == [
        r"\newcommand{\meanLOne}{0.700}",
        r"\newcommand{\subjectsLOne}{3}",
    ]


@pytest.mark.parametrize(
    ("numbers", "message"),
    [
        ([NamedNumber("mean1")], "letters only"),
        ([NamedNumber("a", where={"scheme": "L1"})] * 2, "named twice"),
        ([NamedNumber("a", where={"scheme": "L9"})], "no row"),
    ],
    ids=["digit", "twice", "no-row"],
)
def test_no_file_is_written_when_a_number_fails(
    record: Path, tmp_path: Path, numbers: list[NamedNumber], message: str
) -> None:
    path = tmp_path / "numbers.tex"

    with pytest.raises(ValueError, match=message):
        write_numbers(path, record, numbers)

    assert not path.exists()
