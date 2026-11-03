"""Tests for app/tabs/session: the Markers editor applies valid edits at once and marks invalid
ones, the draft follows the session, the baseline and method controls send their commands, the
sidebar lists the datasets and recordings, Open and Open file… open a source (importing a file
from outside data/bids first), and New dataset… makes one."""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from fnirs_analyses.app.tabs import session as session_module
from fnirs_analyses.app.tabs.base import AppFolders, TabContext
from fnirs_analyses.app.tabs.session import SessionTab
from fnirs_analyses.app.tabs.session.import_dialog import ImportDialog
from fnirs_analyses.app.tabs.session.new_dataset_dialog import NewDatasetDialog
from fnirs_analyses.app.tabs.session.positions_editor import PositionsEditor
from fnirs_analyses.app.views.session.draft import Column
from fnirs_analyses.app.views.session.import_form import TargetInputs
from fnirs_analyses.core.baseline import BaselineMarkers, FirstSeconds
from fnirs_analyses.core.events import MarkerEntry, MarkerMap, Role
from fnirs_analyses.core.montage import End, with_distance
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.formats.bids.read import read_bids_recording
from fnirs_analyses.session.commands import (
    Command,
    SetBaselineRule,
    SetMarkers,
    SetPositions,
    SetProcessingSampleRate,
)
from fnirs_analyses.session.dataset import list_recordings, new_dataset, subject_facts
from fnirs_analyses.session.factory import FileSpec, SourceSpec
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import Snapshot
from fnirs_analyses.sources.file import Progress
from tests.fnirs_analyses import helpers

pytestmark = pytest.mark.qt

MARKERS = helpers.SYNTHETIC_MARKERS
SOURCE = FileSpec("run.nirs", 2.0)


@pytest.fixture(scope="module")
def recording() -> Recording:
    return helpers.classify_recording(np.random.default_rng(0))


@pytest.fixture(scope="module")
def first_20(recording: Recording) -> Snapshot:
    return helpers.session_at(recording, 50.0, SessionSettings(MARKERS, FirstSeconds(20.0)))


@pytest.fixture(scope="module")
def by_markers(recording: Recording) -> Snapshot:
    return helpers.session_at(recording, 50.0, SessionSettings(MARKERS, BaselineMarkers()))


class Calls:
    """What the tab sent: commands and opened sources."""

    def __init__(self) -> None:
        self.commands: list[Command] = []
        self.opened: list[SourceSpec | None] = []
        self.reports: list[str] = []


@pytest.fixture
def calls() -> Calls:
    return Calls()


@pytest.fixture
def tab(
    qtbot: QtBot,
    themed: QApplication,
    folders: AppFolders,
    calls: Calls,
    first_20: Snapshot,
) -> SessionTab:
    context = TabContext(calls.commands.append, calls.opened.append, lambda: SOURCE, folders)
    tab = SessionTab(context)
    qtbot.addWidget(tab)
    tab.resize(1200, 900)
    tab.update_snapshot(first_20)
    return tab


def type_into(tab: SessionTab, row: int, column: Column, text: str) -> None:
    """Type ``text`` into a cell of the editor and finish editing, as the user would."""
    field = tab.markers.editor.cell(row, column)
    field.setText(text)
    field.editingFinished.emit()


# markers


def test_the_tab_renders_the_session(tab: SessionTab) -> None:
    assert not tab.grab().isNull()
    assert tab.sidebar.path == "run.nirs"
    assert tab.markers.editor.row_count == 3
    assert tab.markers.editor.cell(1, Column.NAME).text() == MARKERS.entries[1].name


def test_a_finished_edit_applies_at_once(tab: SessionTab, calls: Calls) -> None:
    type_into(tab, 1, Column.NAME, "pause")

    renamed = calls.commands[-1].markers
    assert renamed.entries[1].name == "pause"
    assert renamed.entries[0] == MARKERS.entries[0]
    assert tab.view.markers.state is None


def test_an_edit_that_changes_nothing_sends_nothing(tab: SessionTab, calls: Calls) -> None:
    type_into(tab, 1, Column.NAME, MARKERS.entries[1].name)

    assert calls.commands == []


def test_an_invalid_cell_is_marked_and_not_applied(tab: SessionTab, calls: Calls) -> None:
    type_into(tab, 0, Column.VALUE, "2")

    field = tab.markers.editor.cell(0, Column.VALUE)
    assert calls.commands == []
    assert field.property("invalid")
    assert field.toolTip() == "Value 2 is used twice"
    assert tab.view.markers.state.value.startswith("2 problems · the session keeps")

    type_into(tab, 0, Column.VALUE, "1")

    assert not field.property("invalid")
    assert calls.commands == []  # back to the map the session has


def test_a_role_choice_applies(tab: SessionTab, calls: Calls) -> None:
    combo = tab.markers.editor.cell(2, Column.ROLE)

    combo.setCurrentIndex(combo.findText("ignore"))
    combo.activated.emit(combo.currentIndex())

    assert calls.commands[-1].markers.entries[2].role is Role.IGNORE


def test_rows_can_be_added_and_removed(tab: SessionTab, calls: Calls) -> None:
    tab.markers.add_button.click()

    assert tab.markers.editor.row_count == 4
    assert calls.commands[-1].markers.entries[-1] == MarkerEntry("4", "marker 4", Role.IGNORE)

    tab.markers.editor.remove_button(0).click()

    assert tab.markers.editor.row_count == 3
    assert [entry.value for entry in calls.commands[-1].markers.entries] == ["2", "3", "4"]


def test_unmapped_values_can_be_added(tab: SessionTab, calls: Calls) -> None:
    type_into(tab, 2, Column.VALUE, "7")  # leaves the markers with value 3 unmapped
    button = tab.markers.add_unmapped_button
    assert button.isVisibleTo(tab)
    assert button.text() == "Add unmapped values 3"

    button.click()

    assert [entry.value for entry in calls.commands[-1].markers.entries] == ["1", "2", "7", "3"]
    assert not button.isVisibleTo(tab)


def test_the_draft_follows_the_session_while_it_is_valid(
    tab: SessionTab, recording: Recording
) -> None:
    other = MarkerMap((MarkerEntry("1", "start", Role.BASELINE),))

    tab.update_snapshot(helpers.session_at(recording, 50.0, SessionSettings(other)))

    assert tab.markers.editor.row_count == 1
    assert tab.markers.editor.cell(0, Column.NAME).text() == "start"


def test_an_invalid_draft_is_kept_when_the_session_changes(
    tab: SessionTab, calls: Calls, recording: Recording
) -> None:
    type_into(tab, 0, Column.NAME, "")
    other = MarkerMap((MarkerEntry("1", "start", Role.BASELINE),))

    tab.update_snapshot(helpers.session_at(recording, 50.0, SessionSettings(other)))

    assert tab.markers.editor.row_count == 3
    assert calls.commands == []


def test_an_edit_waits_for_the_session_before_following_it(
    tab: SessionTab, calls: Calls, first_20: Snapshot
) -> None:
    type_into(tab, 1, Column.NAME, "pause")

    tab.update_snapshot(first_20)  # the session hasn't applied it yet

    assert tab.markers.editor.cell(1, Column.NAME).text() == "pause"
    assert calls.commands == [SetMarkers(calls.commands[-1].markers)]


# baseline


def test_the_markers_radio_submits_the_markers_rule(tab: SessionTab, calls: Calls) -> None:
    tab.baseline.markers_button.click()

    assert calls.commands == [SetBaselineRule(BaselineMarkers())]


def test_the_first_radio_submits_first_n_seconds(
    tab: SessionTab, calls: Calls, by_markers: Snapshot
) -> None:
    tab.update_snapshot(by_markers)

    tab.baseline.first_button.click()

    assert calls.commands == [SetBaselineRule(FirstSeconds(20.0))]


def test_editing_n_submits_it_while_first_n_seconds_is_chosen(
    tab: SessionTab, calls: Calls, by_markers: Snapshot
) -> None:
    field = tab.baseline.seconds_field

    field.setValue(30.0)
    field.editingFinished.emit()
    tab.update_snapshot(by_markers)
    field.setValue(40.0)
    field.editingFinished.emit()

    assert calls.commands == [SetBaselineRule(FirstSeconds(30.0))]


# Method settings


def test_the_rate_is_sent_when_editing_ends(tab: SessionTab, calls: Calls) -> None:
    card = tab.method_settings

    card.rate_field.setValue(10.172772)
    card.rate_field.editingFinished.emit()

    assert calls.commands == [SetProcessingSampleRate(10.172772)]


def test_the_reset_button_sets_ts_rate_back_to_the_sources(
    tab: SessionTab, calls: Calls, recording: Recording
) -> None:
    card = tab.method_settings
    assert not card.reset_rate_button.isEnabled()
    settings = SessionSettings(MARKERS, FirstSeconds(20.0), processing_sample_rate_hz=10.172772)
    tab.update_snapshot(helpers.session_at(recording, 50.0, settings))

    card.reset_rate_button.click()

    assert calls.commands == [SetProcessingSampleRate(None)]
    assert card.rate_field.text() == "source's 4 Hz"


# datasets and sources


@pytest.fixture
def runs(dataset: Path) -> list[Path]:
    return [path.absolute() for path in list_recordings(dataset)]


@pytest.fixture
def in_dataset(
    qtbot: QtBot,
    themed: QApplication,
    folders: AppFolders,
    calls: Calls,
    first_20: Snapshot,
    runs: list[Path],
) -> SessionTab:
    """The tab on the first run of the ``dataset`` fixture."""
    source = FileSpec(runs[0], 2.0)
    context = TabContext(
        calls.commands.append,
        calls.opened.append,
        lambda: source,
        folders,
        report=calls.reports.append,
    )
    tab = SessionTab(context)
    qtbot.addWidget(tab)
    tab.update_snapshot(first_20)
    return tab


def test_the_sidebar_shows_the_dataset_and_its_recordings(in_dataset: SessionTab) -> None:
    sidebar = in_dataset.sidebar

    assert sidebar.datasets.currentText() == "study"
    assert [sidebar.recordings.item(i).text() for i in range(2)] == [
        "sub-01_task-motor_run-01",
        "sub-01_task-motor_run-02",
    ]
    assert sidebar.recordings.currentRow() == 0
    assert sidebar.open_button.isEnabled()


def test_open_starts_a_session_on_the_chosen_recording(
    in_dataset: SessionTab, calls: Calls, first_20: Snapshot, runs: list[Path]
) -> None:
    in_dataset.sidebar.recordings.setCurrentRow(1)
    in_dataset.sidebar.open_button.click()
    progress = Progress(10.0, 100.0, 10.0, paused=False)
    stream = dataclasses.replace(first_20.stream, progress=progress)
    in_dataset.update_snapshot(dataclasses.replace(first_20, stream=stream))
    in_dataset.sidebar.open_button.click()

    assert calls.opened == [FileSpec(runs[1], 2.0), FileSpec(runs[1], 10.0)]


def test_a_new_dataset_is_created_and_shown(
    in_dataset: SessionTab, folders: AppFolders, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Accepting:
        def __init__(self, create: Callable[[str, str], Path], parent: object) -> None:
            self.dataset = create("other", "motor")

        def exec(self) -> bool:
            return True

    monkeypatch.setattr(session_module, "NewDatasetDialog", Accepting)

    in_dataset.sidebar.new_dataset_button.click()

    sidebar = in_dataset.sidebar
    assert sidebar.datasets.currentText() == "other"
    assert sidebar.recordings.count() == 0
    assert not sidebar.open_button.isEnabled()
    assert (folders.bids / "other" / "nirsight.json").is_file()


def test_the_new_dataset_dialog_shows_why_it_cant_create(
    qtbot: QtBot, themed: QApplication, folders: AppFolders
) -> None:
    dialog = NewDatasetDialog(lambda name, task: new_dataset(folders.bids, name, task))
    qtbot.addWidget(dialog)
    dialog.name.setText("study")
    dialog.task.setText("finger tap")

    dialog.accept()

    assert dialog.dataset is None
    assert "only letters and digits" in dialog.error.text()
    dialog.task.setText("motor")
    dialog.accept()
    assert dialog.dataset == folders.bids / "study"


def test_open_file_opens_a_recording_of_a_dataset_directly(
    in_dataset: SessionTab, calls: Calls, runs: list[Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(session_module, "choose_recording", lambda parent, start: str(runs[1]))

    in_dataset.sidebar.open_file_button.click()

    assert calls.opened == [FileSpec(str(runs[1]), 2.0)]


def test_open_file_imports_an_outside_file_and_opens_it(
    in_dataset: SessionTab,
    calls: Calls,
    folders: AppFolders,
    dataset: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    outside = folders.data / "raw" / "S01R1.nirs"
    outside.parent.mkdir(parents=True)
    helpers.write_nirs(outside, helpers.synthetic_recording())
    monkeypatch.setattr(session_module, "choose_recording", lambda parent, start: str(outside))
    shown = []

    def accept(dialog: ImportDialog) -> bool:
        shown.append(dialog.view)
        dialog.fields.subject.textEdited.emit("02")
        return True

    monkeypatch.setattr(ImportDialog, "exec", accept)

    in_dataset.sidebar.open_file_button.click()

    target = (dataset / "sub-02" / "nirs" / "sub-02_task-motor_run-01_nirs.snirf").absolute()
    assert shown[0].datasets == ("study",) and shown[0].dataset == 0
    assert calls.opened == [FileSpec(str(target), 2.0)]
    assert target.is_file()
    in_dataset.sidebar.open_file_button.click()
    assert calls.opened[-1] == FileSpec(str(target.with_name(target.name.replace("01", "02"))), 2.0)


def test_an_import_that_fails_is_reported(
    in_dataset: SessionTab, calls: Calls, folders: AppFolders, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(session_module, "choose_recording", lambda parent, start: "missing.nirs")

    in_dataset.sidebar.open_file_button.click()

    assert calls.opened == []
    assert calls.reports[0].startswith("Could not read missing.nirs")


def test_the_import_dialog_needs_a_free_run_and_can_make_a_dataset(
    qtbot: QtBot, themed: QApplication, folders: AppFolders, dataset: Path
) -> None:
    def create(name: str, task: str) -> Path:
        return new_dataset(folders.bids, name, task)

    dialog = ImportDialog(
        "raw/S01R1.nirs",
        True,
        (dataset.absolute(),),
        None,
        facts=subject_facts,
        create=create,
    )
    qtbot.addWidget(dialog)
    assert dialog.view.target.problem == "Enter a subject label"
    assert not dialog.import_button.isEnabled()
    dialog.fields.subject.textEdited.emit("01")
    assert dialog.fields.run.value() == 3
    assert dialog.import_button.isEnabled()
    assert not dialog.fields.age.isEnabled()  # sub-01 has a row: 30 years
    dialog.fields.run.setValue(2)
    assert not dialog.import_button.isEnabled()
    assert "run 03 is free" in dialog.fields.problem.text()
    dialog.fields.subject.textEdited.emit("02")
    assert dialog.fields.run.value() == 1
    assert dialog.fields.age.isEnabled()
    dialog.fields.age.setValue(25)
    assert dialog.inputs == TargetInputs(dataset.absolute(), "02", 1, 25)

    class Accepting:
        def __init__(self, create: Callable[[str, str], Path], parent: object) -> None:
            self.dataset = create("other", "rest")

        def exec(self) -> bool:
            return True

    session_module.import_dialog.NewDatasetDialog, original = (
        Accepting,
        session_module.import_dialog.NewDatasetDialog,
    )
    try:
        dialog.new_dataset.click()
    finally:
        session_module.import_dialog.NewDatasetDialog = original
    assert dialog.datasets.currentText() == "other"
    assert dialog.view.target.name == "sub-02_task-rest_run-01"


# positions


def _preset(folder: Path, name: str, detectors_x: tuple[float, ...]) -> Path:
    """Write a preset whose source k sits at (100·k, 0, 0) and detector k at the given x."""
    folder.mkdir(parents=True, exist_ok=True)
    rows = [f"S{k}\tsource\t{100.0 * k}\t0\t0" for k in range(1, 5)]
    rows += [f"D{k}\tdetector\t{x}\t0\t0" for k, x in enumerate(detectors_x, start=1)]
    tsv = folder / f"{name}_optodes.tsv"
    tsv.write_text("\n".join(["name\ttype\tx\ty\tz", *rows]) + "\n", encoding="utf-8")
    (folder / f"{name}_coordsystem.json").write_text('{"NIRSCoordinateUnits": "mm"}', "utf-8")
    return tsv


def test_positions_from_a_file_are_checked_saved_and_sent(
    qtbot: QtBot,
    themed: QApplication,
    folders: AppFolders,
    calls: Calls,
    runs: list[Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = FileSpec(runs[0], 2.0)
    context = TabContext(
        calls.commands.append,
        calls.opened.append,
        lambda: source,
        folders,
        report=calls.reports.append,
    )
    tab = SessionTab(context)
    qtbot.addWidget(tab)
    recording = helpers.as_recording(helpers.synthetic_recording())
    tab.update_snapshot(helpers.session_at(recording, 30.0))
    card = tab.positions
    assert not card.isHidden()
    assert card.view.origin == "From sub-01's optodes.tsv · 3D, in mm"
    assert [mark.label for mark in card.map.view.marks] == ["30.0"] * 4
    small = _preset(folders.montages, "small", (130.0,))
    chosen = []

    def choose(parent: object, start: Path) -> str:
        chosen.append(start)
        return str(small)

    monkeypatch.setattr(session_module, "choose_optodes", choose)
    card.from_file_button.click()

    assert chosen == [folders.montages]
    assert calls.reports[-1].startswith(
        "Could not use small_optodes.tsv: small_optodes.tsv has no positions for S2_D2"
    )
    assert calls.commands == []
    farther = _preset(folders.montages, "farther", (140.0, 240.0, 340.0, 440.0))
    asked = []
    monkeypatch.setattr(session_module, "choose_optodes", lambda parent, start: str(farther))
    monkeypatch.setattr(
        session_module, "confirm", lambda parent, title, text: asked.append(text) or True
    )
    card.from_file_button.click()

    assert asked == ["Replaces sub-01's positions, used by its 2 runs. Go ahead?"]
    (command,) = calls.commands
    assert isinstance(command, SetPositions)
    assert command.montage.distances_mm(command.montage.pairs).tolist() == [40.0] * 4
    assert read_bids_recording(runs[1]).montage == command.montage


def test_no_positions_card_for_a_source_outside_a_dataset(tab: SessionTab) -> None:
    assert tab.view.positions is None and tab.positions.isHidden()


def test_the_editor_moves_the_chosen_end_previews_and_scales(
    qtbot: QtBot, themed: QApplication
) -> None:
    montage = helpers.as_recording(helpers.synthetic_recording()).montage
    editor = PositionsEditor(montage, montage.pairs, "01")
    qtbot.addWidget(editor)
    segment = editor.map.view.layout.segments[0]
    editor.resize(1100, 640)
    editor.show()
    a, b = editor.map.widget_point(segment.source), editor.map.widget_point(segment.detector)
    middle = QPoint(round((a.x() + b.x()) / 2), round((a.y() + b.y()) / 2))

    qtbot.mouseClick(editor.map, Qt.MouseButton.LeftButton, pos=middle)
    assert editor.view.pair == "S1_D1" and editor.view.end is End.DETECTOR
    editor.distance.setValue(35.0)
    assert editor.view.preview == "Moves D1: S1_D1 30.0 → 35.0 mm"
    assert not editor.save_button.isEnabled()
    qtbot.keyClick(editor.distance, Qt.Key.Key_Return)

    assert editor.isVisible()  # Enter applies; it doesn't save
    assert editor.montage.distances_mm(("S1_D1",)).tolist() == pytest.approx([35.0])
    assert editor.save_button.isEnabled()
    editor.scale.setValue(25.0)
    editor.scale_button.click()
    assert editor.montage.distances_mm(montage.pairs).tolist() == pytest.approx([25.0] * 4)
    editor.reset_button.click()
    assert editor.montage == montage


def test_edit_on_map_saves_the_edited_positions_and_sends_them(
    qtbot: QtBot,
    themed: QApplication,
    folders: AppFolders,
    calls: Calls,
    runs: list[Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = FileSpec(runs[0], 2.0)
    context = TabContext(
        calls.commands.append,
        calls.opened.append,
        lambda: source,
        folders,
        report=calls.reports.append,
    )
    tab = SessionTab(context)
    qtbot.addWidget(tab)
    recording = helpers.as_recording(helpers.synthetic_recording())
    tab.update_snapshot(helpers.session_at(recording, 30.0))
    edited = with_distance(recording.montage, "S2_D2", 35.0, End.DETECTOR)
    monkeypatch.setattr(session_module, "edit_positions", lambda *args: edited)
    monkeypatch.setattr(session_module, "confirm", lambda parent, title, text: True)

    tab.positions.edit_button.click()

    (command,) = calls.commands
    assert command == SetPositions(edited)
    saved = read_bids_recording(runs[1]).montage
    assert saved.distances_mm(("S2_D2",)).tolist() == pytest.approx([35.0])


def test_edit_on_map_is_off_without_positions(
    qtbot: QtBot, themed: QApplication, folders: AppFolders, calls: Calls, runs: list[Path]
) -> None:
    source = FileSpec(runs[0], 2.0)
    context = TabContext(calls.commands.append, calls.opened.append, lambda: source, folders)
    tab = SessionTab(context)
    qtbot.addWidget(tab)
    recording = dataclasses.replace(
        helpers.as_recording(helpers.synthetic_recording()), montage=None
    )
    tab.update_snapshot(helpers.session_at(recording, 30.0))

    assert not tab.positions.edit_button.isEnabled()
    assert tab.positions.edit_note.text() == "Start from a file: the editor needs a layout"
