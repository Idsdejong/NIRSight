"""Tests for app/views/session.py: what the source provides, the protocol choices and table, the
montage and the baseline options, from synthetic sessions.

The synthetic recording has 8 channels (4 pairs at 760 and 850 nm) at 4 Hz with a montage, and
triggers 1 (baseline) at 0 s, 3 (task) at 20 s, 2 (rest) at 30 s, 3 at 45 s, …
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.app.protocol_files import ProtocolFile
from fnirs_analyses.app.views.common import Definition, Status, StatusLineView
from fnirs_analyses.app.views.session import (
    BaselineChoice,
    ChoiceKind,
    ProtocolChoice,
    SessionView,
    session_view,
)
from fnirs_analyses.core.baseline import FirstSeconds, ProtocolBaseline
from fnirs_analyses.core.protocol import Group, Protocol, Role, TriggerEntry
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.session.factory import FileSpec
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import Snapshot
from tests.fnirs_analyses import helpers

PROTOCOL = helpers.SYNTHETIC_PROTOCOL
SOURCE = FileSpec(Path("data") / "run.nirs")
FOLDER = Path("protocols")
GROUPED = Protocol(
    "grouped",
    (
        TriggerEntry(1, "baseline", Role.BASELINE, 20.0),
        TriggerEntry(2, "rest", Role.REST),
        TriggerEntry(3, "task", Role.TASK, 10.0),
    ),
    (Group("active", (3,)),),
)


@pytest.fixture(scope="module")
def recording() -> Recording:
    return helpers.classify_recording(np.random.default_rng(0))


def at(
    recording: Recording,
    seconds: float,
    protocol: Protocol | None = PROTOCOL,
    rule: FirstSeconds | ProtocolBaseline | None = None,
) -> Snapshot:
    settings = SessionSettings(protocol, rule or FirstSeconds(20.0))
    return helpers.session_at(recording, seconds, settings)


def view_of(
    snapshot: Snapshot, protocols: tuple[ProtocolFile, ...] = (), error: str | None = None
) -> SessionView:
    return session_view(snapshot, SOURCE, protocols, error)


# source


def test_the_sidebar_lists_what_the_source_provides(recording: Recording) -> None:
    snapshot = at(recording, 50.0)

    source = view_of(snapshot).source

    assert (source.kind, source.path) == ("File", str(SOURCE.path))
    assert source.provides == (
        Definition("Channels", "8 · 4 pairs at 760 and 850 nm"),
        Definition("Rate", "4.00 Hz"),
        Definition("Length", f"{snapshot.source.length_seconds:.1f} s"),
        Definition("Positions", "yes"),
        Definition("Triggers", "4 so far, values 1–3"),
    )


def test_triggers_before_any_and_without_a_marker_stream(recording: Recording) -> None:
    snapshot = at(recording, 50.0)
    silent = at(dataclasses.replace(recording, triggers=()), 50.0)

    none_yet = view_of(dataclasses.replace(snapshot, triggers=())).source.provides[-1]
    no_stream = view_of(silent).source.provides[-1]

    assert none_yet == Definition("Triggers", "none yet")
    assert no_stream == Definition("Triggers", "no marker stream")


def test_values_with_a_gap_are_listed(recording: Recording) -> None:
    triggers = (*recording.triggers[:3], dataclasses.replace(recording.triggers[3], value=9))
    snapshot = dataclasses.replace(at(recording, 50.0), triggers=triggers)

    assert view_of(snapshot).source.provides[-1].text == "4 so far, values 1, 2, 3, 9"


def test_without_a_montage_there_are_no_positions(recording: Recording) -> None:
    snapshot = at(recording, 50.0)
    source = dataclasses.replace(snapshot.source, montage=None)

    view = view_of(dataclasses.replace(snapshot, source=source))

    assert view.source.provides[3] == Definition("Positions", "no: Hb needs a montage (M8.2)")
    assert view.montage.text == "None: this source has no optode positions"
    assert view_of(snapshot).montage.text == "From the file"


# protocol


def test_the_session_protocol_is_matched_by_value(recording: Recording) -> None:
    same = dataclasses.replace(PROTOCOL, entries=tuple(PROTOCOL.entries))  # equal, not the same
    files = (
        ProtocolFile(FOLDER / "a.json", GROUPED, None),
        ProtocolFile(FOLDER / "b.json", same, None),
    )

    protocol = view_of(at(recording, 50.0), files).protocol

    assert protocol.choices == (
        ProtocolChoice("grouped · protocols/a.json", ChoiceKind.FILE, str(FOLDER / "a.json")),
        ProtocolChoice("synthetic · protocols/b.json", ChoiceKind.FILE, str(FOLDER / "b.json")),
        ProtocolChoice("None", ChoiceKind.NONE),
        ProtocolChoice("Other file…", ChoiceKind.OTHER),
    )
    assert protocol.selected == 1


def test_a_protocol_in_no_file_shows_as_in_use(recording: Recording) -> None:
    broken = ProtocolFile(FOLDER / "broken.json", None, "broken.json: Expecting value")

    protocol = view_of(at(recording, 50.0), (broken,)).protocol

    assert [(choice.label, choice.kind) for choice in protocol.choices] == [
        ("protocols/broken.json · can't be read", ChoiceKind.FILE),
        ("synthetic · in use", ChoiceKind.IN_USE),
        ("None", ChoiceKind.NONE),
        ("Other file…", ChoiceKind.OTHER),
    ]
    assert protocol.selected == 1


def test_without_a_protocol_none_is_selected_and_there_is_no_table(recording: Recording) -> None:
    files = (ProtocolFile(FOLDER / "a.json", PROTOCOL, None),)

    protocol = view_of(at(recording, 50.0, protocol=None), files).protocol

    assert protocol.choices[protocol.selected].kind is ChoiceKind.NONE
    assert (protocol.table, protocol.unlabelled) == (None, "")
    assert protocol.note.startswith("Without a protocol, triggers show as raw values")


def test_the_protocol_table(recording: Recording) -> None:
    table = view_of(at(recording, 50.0, protocol=GROUPED)).protocol.table

    assert [cell.text for cell in table.columns] == [
        "Value",
        "Name",
        "Role",
        "Duration (s)",
        "Group",
    ]
    assert [[cell.text for cell in row.cells] for row in table.rows] == [
        ["1", "baseline", "baseline", "20", ""],
        ["2", "rest", "rest", "–", ""],
        ["3", "task", "task", "10", "active"],
    ]
    assert table.rows[0].cells[0].mono


def test_unlabelled_values(recording: Recording) -> None:
    partial = Protocol("partial", PROTOCOL.entries[:2])

    assert view_of(at(recording, 50.0)).protocol.unlabelled == "Unlabelled values: none"
    assert (
        view_of(at(recording, 50.0, protocol=partial)).protocol.unlabelled == "Unlabelled values: 3"
    )


def test_a_file_that_cannot_be_used_shows_why(recording: Recording) -> None:
    error = view_of(at(recording, 50.0), error="broken.json: Expecting value").protocol.error

    assert error == StatusLineView(Status.BAD, "Not used", "broken.json: Expecting value")
    assert view_of(at(recording, 50.0)).protocol.error is None


# baseline


def test_the_protocol_baseline_option_shows_its_window(recording: Recording) -> None:
    baseline = view_of(at(recording, 50.0)).baseline

    assert baseline.protocol_option == "Protocol baseline trigger (1 · baseline): 0.0–20.0 s"
    assert baseline.protocol_enabled
    assert (baseline.selected, baseline.first_seconds) == (BaselineChoice.FIRST, 20.0)


def test_the_protocol_baseline_before_its_end_and_before_its_trigger(recording: Recording) -> None:
    running = view_of(at(recording, 10.0, rule=ProtocolBaseline())).baseline
    late = dataclasses.replace(recording, triggers=recording.triggers[1:])
    waiting = view_of(at(late, 10.0, rule=ProtocolBaseline())).baseline

    assert running.protocol_option == (
        "Protocol baseline trigger (1 · baseline): from 0.0 s to the next trigger"
    )
    assert running.selected is BaselineChoice.PROTOCOL
    assert running.first_seconds == 20.0
    assert waiting.protocol_option == "Protocol baseline trigger (1 · baseline): not found yet"


@pytest.mark.parametrize(
    ("protocol", "silent", "option"),
    [
        (None, False, "Protocol baseline trigger: needs a protocol"),
        (
            Protocol("plain", PROTOCOL.entries[1:]),
            False,
            "Protocol baseline trigger: protocol plain has no baseline trigger",
        ),
        (
            PROTOCOL,
            True,
            "Protocol baseline trigger: needs triggers, and this source has no marker stream",
        ),
    ],
)
def test_the_protocol_baseline_option_says_why_it_is_off(
    recording: Recording, protocol: Protocol | None, silent: bool, option: str
) -> None:
    source = dataclasses.replace(recording, triggers=()) if silent else recording

    baseline = view_of(at(source, 50.0, protocol=protocol)).baseline

    assert (baseline.protocol_option, baseline.protocol_enabled) == (option, False)


def test_the_first_seconds_option_shows_the_current_n(recording: Recording) -> None:
    baseline = view_of(at(recording, 50.0, rule=FirstSeconds(12.5))).baseline

    assert (baseline.selected, baseline.first_seconds) == (BaselineChoice.FIRST, 12.5)
