"""Tests for app/views/session/import_form.py: the new recording's name, the run prefill, the age
and positions notes, and why it can't be made yet."""

from __future__ import annotations

from pathlib import Path

from fnirs_analyses.app.views.session.import_form import (
    NO_POSITIONS,
    TargetInputs,
    import_form_view,
    target_view,
)
from fnirs_analyses.session.dataset import SubjectFacts

STUDY = Path("bids/study")
FACTS = SubjectFacts("motor", frozenset({1, 2}))
INPUTS = TargetInputs(STUDY, "01")


def test_the_run_is_the_next_free_one_until_another_is_chosen() -> None:
    view = target_view(INPUTS, FACTS)

    assert view.run == 3
    assert view.name == "sub-01_task-motor_run-03"
    assert view.ready
    chosen = target_view(TargetInputs(STUDY, "01", run=7), FACTS)
    assert (chosen.run, chosen.name) == (7, "sub-01_task-motor_run-07")


def test_a_taken_run_is_refused_with_the_free_one() -> None:
    view = target_view(TargetInputs(STUDY, "01", run=2), FACTS)

    assert view.problem == "Run 02 of sub-01 exists; run 03 is free"
    assert not view.ready


def test_the_problems_come_in_the_order_the_fields_are_filled() -> None:
    assert target_view(TargetInputs(), None).problem == "Choose a dataset"
    assert target_view(TargetInputs(STUDY), None).problem == "Enter a subject label"
    assert "only letters and digits" in target_view(TargetInputs(STUDY, "0-1"), None).problem
    assert target_view(INPUTS, None, error="nirsight.json: bad").problem == "nirsight.json: bad"
    assert target_view(INPUTS, None).name == ""


def test_a_known_participant_keeps_its_age() -> None:
    known = SubjectFacts("motor", participant=True, age=30)

    view = target_view(TargetInputs(STUDY, "01", age=40), known)

    assert not view.age_enabled
    assert view.age_note == "From participants.tsv: 30 years"
    unknown = target_view(INPUTS, SubjectFacts("motor", participant=True))
    assert unknown.age_note == "From participants.tsv: unknown"
    assert target_view(INPUTS, FACTS).age_enabled


def test_an_optode_file_is_asked_only_without_other_positions() -> None:
    subject = target_view(INPUTS, SubjectFacts("motor", positions=True))
    assert (subject.positions, subject.asks_optodes) == ("From sub-01's optodes.tsv", False)
    file = target_view(INPUTS, FACTS, file_positions=True)
    assert not file.asks_optodes and file.positions.startswith("From the file")
    neither = target_view(INPUTS, FACTS)
    assert (neither.positions, neither.asks_optodes) == (NO_POSITIONS, True)
    given = target_view(TargetInputs(STUDY, "01", optodes="x/sub-01_optodes.tsv"), FACTS)
    assert given.positions == "From sub-01_optodes.tsv"


def test_the_form_shows_the_file_and_the_chosen_dataset() -> None:
    other = Path("bids/other")
    target = target_view(INPUTS, FACTS)

    view = import_form_view("raw/S01R1.nirs", (other, STUDY), STUDY, target)

    assert (view.file, view.datasets, view.dataset) == ("raw/S01R1.nirs", ("other", "study"), 1)
    assert import_form_view("f", (other,), None, target).dataset == -1
