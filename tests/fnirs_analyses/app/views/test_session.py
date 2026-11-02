"""Tests for app/views/session: what the source provides, the protocol card (choices, editor,
actions and state), the montage and the baseline options, from synthetic sessions.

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
from fnirs_analyses.app.views.session import SessionInputs, SessionView, session_view
from fnirs_analyses.app.views.session.baseline import BaselineChoice
from fnirs_analyses.app.views.session.draft import (
    Column,
    EditCell,
    ProtocolDraft,
    Rename,
    apply_edit,
    draft_of,
    new_draft,
)
from fnirs_analyses.app.views.session.protocol import (
    ChoiceKind,
    EditorRow,
    ProtocolActions,
    ProtocolChoice,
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
    snapshot: Snapshot,
    protocols: tuple[ProtocolFile, ...] = (),
    error: tuple[str, str] | None = None,
    draft: ProtocolDraft | None | bool = True,
) -> SessionView:
    """Return the tab's view; by default the draft mirrors the session's protocol, in the file
    that holds it."""
    if draft is True:
        protocol = snapshot.settings.protocol
        path = next((str(f.path) for f in protocols if f.protocol == protocol), "")
        draft = None if protocol is None else draft_of(protocol, path)
    return session_view(snapshot, SessionInputs(SOURCE, protocols, draft, error))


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

    assert view.source.provides[3] == Definition("Positions", "none")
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


def test_a_protocol_in_no_file_shows_as_not_saved(recording: Recording) -> None:
    broken = ProtocolFile(FOLDER / "broken.json", None, "broken.json: Expecting value")

    protocol = view_of(at(recording, 50.0), (broken,)).protocol

    assert [(choice.label, choice.kind) for choice in protocol.choices] == [
        ("protocols/broken.json · can't be read", ChoiceKind.FILE),
        ("synthetic · not saved", ChoiceKind.IN_USE),
        ("None", ChoiceKind.NONE),
        ("Other file…", ChoiceKind.OTHER),
    ]
    assert protocol.selected == 1


def test_without_a_protocol_none_is_selected_and_there_is_no_editor(
    recording: Recording,
) -> None:
    files = (ProtocolFile(FOLDER / "a.json", PROTOCOL, None),)

    protocol = view_of(at(recording, 50.0, protocol=None), files).protocol

    assert protocol.choices[protocol.selected].kind is ChoiceKind.NONE
    assert (protocol.editor, protocol.state, protocol.unlabelled) == (None, None, "")
    assert protocol.actions == ProtocolActions(False, False, False, False)
    assert protocol.note.startswith("Without a protocol, triggers show as raw values")


def test_the_editor_shows_the_draft(recording: Recording) -> None:
    files = (ProtocolFile(FOLDER / "g.json", GROUPED, None),)

    protocol = view_of(at(recording, 50.0, protocol=GROUPED), files).protocol
    editor = protocol.editor

    assert editor.name == "grouped"
    assert editor.rows == (
        EditorRow(("1", "baseline", "baseline", "20", ""), ("",) * 5),
        EditorRow(("2", "rest", "rest", "", ""), ("",) * 5),
        EditorRow(("3", "task", "task", "10", "active"), ("",) * 5),
    )
    assert editor.roles == ("baseline", "rest", "task", "ignore")
    assert editor.groups == "Groups: active (3)"
    assert (editor.problems, editor.add_values) == ((), ())
    assert protocol.state is None
    assert protocol.actions == ProtocolActions(
        can_save=False, can_save_as=True, can_delete=True, can_revert=False
    )


def test_an_edited_draft_is_unsaved_and_in_use(recording: Recording) -> None:
    files = (ProtocolFile(FOLDER / "a.json", PROTOCOL, None),)
    draft = apply_edit(draft_of(PROTOCOL, str(FOLDER / "a.json")), Rename("renamed"))

    protocol = view_of(at(recording, 50.0), files, draft=draft).protocol

    assert protocol.choices[protocol.selected].label == "synthetic · protocols/a.json · edited"
    assert protocol.state == StatusLineView(None, "Unsaved changes", "in use by the session")
    assert protocol.actions == ProtocolActions(
        can_save=True, can_save_as=True, can_delete=True, can_revert=True
    )


def test_an_invalid_draft_marks_its_cells_and_is_not_applied(recording: Recording) -> None:
    draft = draft_of(PROTOCOL, "")
    draft = apply_edit(draft, EditCell(1, Column.DURATION, "-3"))
    draft = apply_edit(draft, Rename(" "))

    protocol = view_of(at(recording, 50.0), draft=draft).protocol
    editor = protocol.editor

    assert protocol.state == StatusLineView(
        Status.BAD, "Not applied", "2 problems · the session keeps the last valid version"
    )
    assert editor.name_problem == "Give the protocol a name"
    assert editor.rows[1].problems == ("", "", "", "Use a positive number of seconds, or none", "")
    assert editor.problems == (
        StatusLineView(Status.BAD, "Protocol", "Give the protocol a name"),
        StatusLineView(Status.BAD, "Row 2", "Use a positive number of seconds, or none"),
    )
    assert protocol.actions == ProtocolActions(
        can_save=False, can_save_as=False, can_delete=False, can_revert=True
    )


def test_a_new_draft_is_not_saved(recording: Recording) -> None:
    draft = new_draft([1, 2])

    protocol = view_of(at(recording, 50.0), draft=draft).protocol

    assert protocol.choices[protocol.selected] == ProtocolChoice(
        "New protocol · not saved", ChoiceKind.IN_USE
    )
    assert protocol.editor.add_values == (3,)
    assert protocol.unlabelled == "Unlabelled values: 3"
    assert protocol.actions == ProtocolActions(
        can_save=False, can_save_as=True, can_delete=False, can_revert=False
    )


def test_unlabelled_values(recording: Recording) -> None:
    partial = Protocol("partial", PROTOCOL.entries[:2])

    assert view_of(at(recording, 50.0)).protocol.unlabelled == "Unlabelled values: none"
    assert (
        view_of(at(recording, 50.0, protocol=partial)).protocol.unlabelled == "Unlabelled values: 3"
    )


def test_a_file_that_cannot_be_used_shows_why(recording: Recording) -> None:
    failed = ("Not used", "broken.json: Expecting value")

    error = view_of(at(recording, 50.0), error=failed).protocol.error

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


# Method settings


def test_the_method_settings_card_shows_unset_settings_with_a_note(recording: Recording) -> None:
    card = view_of(at(recording, 50.0)).method_settings

    assert (card.age_years, card.rate_hz) == (None, None)
    assert card.unset_rate == "source's 4 Hz"
    assert not card.can_reset_rate
    assert card.reset_rate_tip == "Reset to the source's rate (4 Hz)"
    assert card.age_note == (
        "Age not set: Beer–Lambert's TS implementation is unavailable until it is."
    )
    assert card.note.startswith("The age goes into the DPF of Beer–Lambert's TS implementation.")


def test_the_method_settings_card_shows_the_session_settings(recording: Recording) -> None:
    settings = SessionSettings(
        PROTOCOL, FirstSeconds(20.0), participant_age_years=30, processing_sample_rate_hz=10.172772
    )

    card = view_of(helpers.session_at(recording, 50.0, settings)).method_settings

    assert (card.age_years, card.rate_hz, card.age_note) == (30, 10.172772, "")
    assert card.can_reset_rate
