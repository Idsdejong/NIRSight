"""Tests for app/views/experiment.py: the cue text, why Start and the test trigger are off, the
recording warnings, the order table and the balance line."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime

from fnirs_analyses.app.views.common import Status
from fnirs_analyses.app.views.experiment import (
    OutletState,
    SetupInputs,
    clock_text,
    countdown_progress_text,
    countdown_text,
    cue_text,
    last_run_text,
    progress_text,
    setup_view,
)
from fnirs_analyses.core.events import MarkerEntry, MarkerMap, Role
from fnirs_analyses.core.stimulus import Gap, Phase, RunDesign, Step, StimulusConfig, TrialOrder
from fnirs_analyses.session.stimulus import LogState, RunLog, SentTrigger

MARKERS = MarkerMap(
    (
        MarkerEntry("1", "start", Role.BASELINE),
        MarkerEntry("2", "pause", Role.IGNORE),
        MarkerEntry("3", "task a", Role.TASK),
        MarkerEntry("4", "task b", Role.TASK),
        MarkerEntry("8", "end", Role.IGNORE),
    )
)
SHUFFLED = RunDesign(
    "shuffled",
    Phase(1, 30.0),
    ((3, 2), (4, 2)),
    10.0,
    Gap(2, 12.0, 20.0),
    order=TrialOrder.SHUFFLED,
    end=Phase(8, 30.0),
)
FIXED = RunDesign(
    "fixed", Phase(1, 5.0), ((3, 1),), 10.0, None, TrialOrder.LISTED, end=Phase(8, 5.0)
)
CONFIG = StimulusConfig("Trigger", (SHUFFLED, FIXED))
READY = SetupInputs(
    dataset="study",
    config=CONFIG,
    design="fixed",
    seed=1,
    run=1,
    runs_in_session=3,
    markers=MARKERS,
    outlet=OutletState("Trigger", open=True, readers=True),
    capture="sub-01_task-motor_run-03_nirs.snirf",
    session_markers="Trigger",
)


def test_a_cue_shows_its_name_in_capitals_and_a_gap_the_cross() -> None:
    assert cue_text(Step(3, 10.0, True), MARKERS) == "TASK A"
    assert cue_text(Step(9, 10.0, True), MARKERS) == "9"
    assert cue_text(Step(2, 12.0, False), MARKERS) == "+"


def test_a_cue_with_its_own_text_shows_that_text() -> None:
    assert cue_text(Step(9, 10.0, True, "+"), MARKERS) == "+"


def test_a_phase_shows_its_own_text_and_a_countdown_its_seconds() -> None:
    assert cue_text(Step(1, 30.0, False, "INITIAL REST"), MARKERS) == "INITIAL REST"
    assert countdown_text(5) == "5"
    assert countdown_progress_text(5) == "Starts in 5 s · no trigger sent yet"


def test_times_read_as_minutes_and_seconds() -> None:
    assert clock_text(668.0) == "11:08"
    assert clock_text(59.6) == "1:00"


def test_progress_names_the_step_time_and_last_trigger() -> None:
    steps = (Step(1, 5.0, False), Step(3, 10.0, True), Step(8, 5.0, False))

    assert progress_text(1, steps, 6.2, 3, MARKERS) == (
        "Step 2 of 3 · 0:06 of 0:20 · last trigger 3 · task a"
    )
    assert progress_text(0, steps, 0.0, None, MARKERS).endswith("last trigger none yet")


def test_a_ready_setup_can_start_and_shows_the_order() -> None:
    view = setup_view(READY)

    assert view.start_enabled
    assert view.designs == ("shuffled", "fixed")
    assert view.design == "fixed"
    assert view.summary == "3 steps · 0:20 · listed order"
    assert [row.cells[2].text for row in view.order.rows] == ["+", "TASK A", "+"]
    assert [row.cells[0].text for row in view.order.rows] == ["0", "5", "15"]
    assert view.order.rows[1].cells[1].text == "3 · task a"
    assert view.stream.status is Status.GOOD
    assert [line.status for line in view.recording] == [Status.GOOD, Status.GOOD]
    assert view.recording[0].value == "sub-01_task-motor_run-03"
    assert not view.balance_enabled
    assert view.error == ""


def test_a_missing_design_falls_back_to_the_first() -> None:
    view = setup_view(replace(READY, design="gone"))

    assert view.design == "shuffled"
    assert view.balance_enabled
    assert view.balance.startswith(("Balanced", "Not balanced"))


def test_why_start_is_off() -> None:
    no_dataset = setup_view(replace(READY, dataset=None))
    no_designs = setup_view(replace(READY, config=StimulusConfig()))
    broken = setup_view(replace(READY, config=StimulusConfig(), config_error="bad file"))
    unnamed = setup_view(replace(READY, markers=MarkerMap(MARKERS.entries[:2])))
    closed = setup_view(replace(READY, outlet=OutletState("Trigger")))
    unread = setup_view(replace(READY, session_markers="Aurora Triggers"))
    no_markers = setup_view(replace(READY, session_markers=None))

    off = (no_dataset, no_designs, broken, unnamed, closed, unread, no_markers)
    assert not any(view.start_enabled for view in off)
    assert no_dataset.start_note == "Choose a dataset."
    assert "stimulus.json" in no_designs.start_note
    assert broken.error == "bad file" and "bad file" in broken.start_note
    assert "condition 3" in unnamed.start_note
    assert closed.start_note == "Start is off: the trigger stream is closed."
    assert closed.stream.status is None
    assert closed.stream.value == "closed"
    assert unread.start_note.startswith(
        "Start is off: the capture is not reading the trigger stream Trigger."
    )
    assert "Experiment tab's triggers" in no_markers.start_note
    assert [(line.status, line.value) for line in unread.recording] == [
        (Status.GOOD, "sub-01_task-motor_run-03"),
        (Status.BAD, "The session is not reading the trigger stream"),
    ]


def test_a_failed_open_says_why() -> None:
    view = setup_view(replace(READY, outlet=OutletState("Trigger", error="address in use")))

    assert view.stream.status is Status.BAD
    assert view.stream.value == "closed: address in use"
    assert view.stream_name == "Trigger"


def test_the_test_trigger_is_off_while_a_capture_runs() -> None:
    capturing = setup_view(READY)
    idle = setup_view(replace(READY, capture=None))

    assert not capturing.test_enabled
    assert "capture runs" in capturing.test_note
    assert idle.test_enabled


def test_a_dry_run_without_a_capture_can_start() -> None:
    view = setup_view(replace(READY, capture=None, session_markers=None))

    assert view.start_enabled
    assert [(line.status, line.value) for line in view.recording] == [
        (
            Status.WARNING,
            "No capture is running: the triggers go out but are not recorded here",
        ),
    ]


def test_an_open_stream_without_a_reader_warns() -> None:
    view = setup_view(replace(READY, outlet=OutletState("Trigger", open=True)))

    assert view.stream.status is Status.WARNING
    assert view.stream.value == "open · no reader yet"


def test_the_last_run_line_counts_what_the_session_received() -> None:
    steps = (Step(1, 5.0, False), Step(3, 10.0, True), Step(8, 5.0, False))
    log = RunLog(
        FIXED,
        1,
        1,
        1,
        "Trigger",
        datetime(2026, 11, 16, tzinfo=UTC),
        None,
        LogState.COMPLETED,
        steps,
        tuple(SentTrigger(float(n), 100.0 + n) for n in range(3)),
    )

    assert last_run_text(log, "x.json", None) == (
        "Last run completed: 3 of 3 triggers sent · log x.json"
    )
    assert last_run_text(log, "x.json", 2).endswith("· the session received 2 of 3")
    assert last_run_text(log, "x.json", 5).endswith("· the session received 3 of 3")


def test_the_summary_names_the_order_and_rounds_need_no_repeats() -> None:
    rounds = replace(SHUFFLED, name="rounds", order=TrialOrder.ROUNDS, max_in_a_row=1)
    config = StimulusConfig("Trigger", (rounds, SHUFFLED, FIXED))

    view = setup_view(replace(READY, config=config, design="rounds", runs_in_session=1))
    shuffled = setup_view(replace(READY, config=config, design="shuffled"))

    assert view.summary.endswith(" · shuffled rounds")
    assert shuffled.summary.endswith(" · all trials shuffled")
    assert view.balance_enabled and shuffled.balance_enabled
    assert "all 2 pairs" in view.balance or "of 2 pairs" in view.balance
    assert "all 4 pairs" in shuffled.balance or "of 4 pairs" in shuffled.balance
