"""The Session tab: a sidebar with the dataset, its recordings, the source and what it provides,
then the markers, baseline and method settings cards and the Positions card (docs/program/ui.md
"Session"); for LSL, the Streams card above them.

The marker map, the baseline rule and the processing sample rate apply to the running session at
once (``SetMarkers``, ``SetBaselineRule``, ``SetProcessingSampleRate``); the Markers card's edits
are carried out by ``MarkersEditing``. Open starts a new session on the chosen recording through
``TabContext.open_source``; the window keeps the settings and model within a dataset and loads
another dataset's. Open file… opens a recording of a dataset under ``data/bids`` and imports any
other file first (``ImportDialog``, then ``session.dataset.import_file``). Connect captures the
chosen stream into the new recording set on the Streams card, in the sidebar's dataset. Restart,
Stop and Discard are in the transport row. Positions' From file… saves a checked ``optodes.tsv``
as the subject's and Edit on map… saves the edited positions (``session.dataset.save_positions``);
both send ``SetPositions``.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QMessageBox, QVBoxLayout, QWidget

from fnirs_analyses.app.discovery import StreamDiscovery
from fnirs_analyses.app.tabs.base import Tab, TabContext, page_layout, title_row
from fnirs_analyses.app.tabs.session.cards import BaselineCard
from fnirs_analyses.app.tabs.session.import_dialog import ImportDialog
from fnirs_analyses.app.tabs.session.markers_card import MarkersCard
from fnirs_analyses.app.tabs.session.markers_editing import MarkersEditing
from fnirs_analyses.app.tabs.session.method_settings_card import MethodSettingsCard
from fnirs_analyses.app.tabs.session.new_dataset_dialog import NewDatasetDialog
from fnirs_analyses.app.tabs.session.positions_card import PositionsCard
from fnirs_analyses.app.tabs.session.positions_editor import PositionsEditor
from fnirs_analyses.app.tabs.session.sidebar import SourceSidebar
from fnirs_analyses.app.tabs.session.streams_card import StreamsCard
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.session import (
    CONTEXT,
    TITLE,
    SessionInputs,
    SessionView,
    session_view,
)
from fnirs_analyses.app.views.session.streams import (
    Discovery,
    MarkerMode,
    StreamChoice,
    choose_row,
    chosen_streams,
    default_choice,
)
from fnirs_analyses.app.widgets.responsive import ResponsiveRow
from fnirs_analyses.core.channels import pairs
from fnirs_analyses.core.montage import Montage
from fnirs_analyses.core.stimulus import StimulusConfig
from fnirs_analyses.session.commands import SetPositions
from fnirs_analyses.session.dataset import (
    PositionsFacts,
    check_positions,
    dataset_of,
    has_positions,
    import_file,
    list_datasets,
    list_recordings,
    new_dataset,
    positions_facts,
    recording_path,
    save_positions,
    subject_facts,
)
from fnirs_analyses.session.factory import FileSpec, LslSpec, LslStream, SourceSpec
from fnirs_analyses.session.snapshot import Snapshot
from fnirs_analyses.session.stimulus import load_designs

CARDS_BREAKPOINT_PX = 920  # the Markers card and the other cards side by side from this width
RECORDING_FILTER = "Recordings (*.nirs *.snirf)"
OPTODES_FILTER = "Optode positions (*optodes.tsv)"


def choose_recording(parent: QWidget, start: Path) -> str:
    """Return the recording the user picks, starting in ``start``; ``""`` when cancelled."""
    return QFileDialog.getOpenFileName(parent, "Open recording", str(start), RECORDING_FILTER)[0]


def choose_optodes(parent: QWidget, start: Path) -> str:
    """Return the ``optodes.tsv`` the user picks, starting in ``start``; ``""`` when
    cancelled."""
    return QFileDialog.getOpenFileName(parent, "Positions from file", str(start), OPTODES_FILTER)[0]


def edit_positions(
    parent: QWidget, montage: Montage, names: tuple[str, ...], subject: str
) -> Montage | None:
    """Return the positions edited in the editor, or None when it is cancelled."""
    editor = PositionsEditor(montage, names, subject, parent)
    return editor.montage if editor.exec() else None


def confirm(parent: QWidget, title: str, text: str) -> bool:
    """Return whether the user goes ahead with ``text``."""
    answer = QMessageBox.question(parent, title, text)
    return answer == QMessageBox.StandardButton.Yes


class SessionTab(Tab):
    """The Session tab, rendering a ``SessionView``."""

    freezes = False

    def __init__(self, context: TabContext, *, discovery: StreamDiscovery | None = None) -> None:
        super().__init__()
        self._context = context
        self._editing = MarkersEditing(context.submit)
        self._snapshot: Snapshot | None = None
        self._view: SessionView | None = None
        self._source: SourceSpec | None = None
        self._kind = "file"
        self._discovery = discovery or StreamDiscovery(self)
        self._discovery.finished.connect(self._discovered)
        self._results = Discovery()
        self._searched = False
        self._choice = StreamChoice()
        self._marker_picked = False  # until the user picks a marker mode, it follows the dataset
        self._datasets: tuple[Path, ...] = ()
        self._dataset: Path | None = None
        self._recordings: tuple[Path, ...] = ()
        self._chosen: Path | None = None
        self._positions: PositionsFacts | None = None
        self.sidebar = SourceSidebar()
        column = page_layout(self, self.sidebar)
        row, _ = title_row(TITLE, CONTEXT)
        column.addLayout(row)
        self.streams = StreamsCard(subject_facts)
        self.streams.hide()
        self.streams.discover.connect(self._discover)
        self.streams.chosen.connect(self._choose_stream)
        self.streams.connect_requested.connect(self._connect_stream)
        column.addWidget(self.streams)
        self.markers = MarkersCard()
        self.baseline = BaselineCard(context.submit)
        self.method_settings = MethodSettingsCard(context.submit)
        self.cards = ResponsiveRow(CARDS_BREAKPOINT_PX, TOKENS.card_gap)
        self.cards.add(self.markers, 4)
        self.cards.add(self._settings_column(), 3)
        column.addWidget(self.cards)
        self.positions = PositionsCard()
        self.positions.hide()
        self.positions.from_file.connect(self._positions_from_file)
        self.positions.edit.connect(self._edit_positions)
        column.addWidget(self.positions)
        column.addStretch(1)
        self.sidebar.open_button.clicked.connect(self._open)
        self.sidebar.open_file_button.clicked.connect(self._open_file)
        self.sidebar.new_dataset_button.clicked.connect(self._new_dataset)
        self.sidebar.dataset_chosen.connect(self._choose_dataset)
        self.sidebar.recording_chosen.connect(self._choose_recording)
        self.sidebar.kind_chosen.connect(self._choose_kind)
        self.sidebar.marker_chosen.connect(self._choose_markers)
        self.markers.edited.connect(self._edit_markers)
        self._show_dataset(None)
        self._show()

    @property
    def view(self) -> SessionView | None:
        """Return the view shown."""
        return self._view

    def update_snapshot(self, snapshot: Snapshot) -> None:
        """Show ``snapshot``."""
        self._snapshot = snapshot
        source = self._context.source()
        if source != self._source:
            self._source = source
            self._kind = "lsl" if isinstance(source, LslSpec) else "file"
            if isinstance(source, FileSpec):
                self._show_dataset(dataset_of(source.path), Path(source.path).absolute())
            else:
                self._show_dataset(dataset_of(source.recording))
            self._choice = default_choice(
                self._results.streams, source, self._own(), self._marker_mode()
            )
            self.streams.fields.refresh()  # a capture or a finalized one takes a run
            self._positions = self._read_positions()
        self._editing.follow(snapshot.settings.markers)
        self._show()

    def update_view(self, view: SessionView) -> None:
        """Show ``view``."""
        if view == self._view:
            return
        self._view = view
        self.sidebar.update_view(view.source)
        self.cards.setVisible(view.markers is not None)
        if view.markers is not None:
            self.markers.update_view(view.markers)
            self.baseline.update_view(view.baseline)
            self.method_settings.update_view(view.method_settings)
        self.streams.setVisible(view.streams is not None)
        if view.streams is not None:
            self.streams.update_view(view.streams)
        self.positions.setVisible(view.positions is not None)
        if view.positions is not None:
            self.positions.update_view(view.positions)

    def _settings_column(self) -> QWidget:
        """Return the column of the baseline and method settings cards."""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(TOKENS.card_gap)
        for card in (self.baseline, self.method_settings):
            layout.addWidget(card)
        layout.addStretch(1)
        return widget

    def _show(self) -> None:
        self.update_view(
            session_view(
                self._snapshot,
                SessionInputs(
                    self._context.source(),
                    self._editing.draft,
                    self._kind,
                    self._results,
                    self._choice,
                    self._datasets,
                    self._dataset,
                    self._recordings,
                    self._chosen,
                    self._positions,
                    self._own(),
                ),
            )
        )

    def _own(self) -> LslStream | None:
        """Return the program's trigger stream, None when it is closed."""
        outlet = self._context.triggers.outlet
        return None if outlet is None else outlet.stream

    def _designs(self) -> StimulusConfig | None:
        """Return the sidebar dataset's run designs; None without a dataset or a readable
        ``stimulus.json``."""
        if self._dataset is None:
            return None
        try:
            return load_designs(self._dataset)
        except OSError, ValueError:
            return None

    def _marker_mode(self) -> MarkerMode:
        """Return the marker mode picked, else the Experiment tab's triggers for a dataset with
        run designs and same host for one without."""
        if self._marker_picked:
            return self._choice.marker_mode
        designs = self._designs()
        return MarkerMode.EXPERIMENT if designs and designs.designs else MarkerMode.SAME_HOST

    def _follow_dataset(self) -> None:
        """Choose the marker mode for the dataset now shown and open its trigger stream when
        it is the Experiment tab's."""
        self._choice = replace(self._choice, marker_mode=self._marker_mode())
        self._open_triggers()

    def _open_triggers(self) -> None:
        """Open the dataset's trigger stream when a stream's markers are to be the Experiment
        tab's triggers; say why when it can't be opened."""
        if self._kind != "lsl" or self._choice.marker_mode is not MarkerMode.EXPERIMENT:
            return
        designs = self._designs() or StimulusConfig()
        triggers = self._context.triggers
        if triggers.open(designs.trigger_stream) is None:
            self._context.report(triggers.error)

    # actions

    def _open(self) -> None:
        if self._chosen is not None:
            self._open_path(str(self._chosen))

    def _open_file(self) -> None:
        path = choose_recording(self, self._context.folders.data)
        if not path:
            return
        bids = self._context.folders.bids.absolute()
        if Path(path).absolute().is_relative_to(bids) and dataset_of(path) is not None:
            self._open_path(path)
        else:
            self._import(path)

    def _import(self, path: str) -> None:
        """Ask where the outside file ``path`` goes, import it and open the new recording."""
        report = self._context.report
        try:
            positions = has_positions(path)
        except (OSError, ValueError) as error:
            report(f"Could not read {path}: {error}")
            return
        self._show_dataset(self._dataset)
        dialog = ImportDialog(
            path,
            positions,
            self._datasets,
            self._dataset,
            facts=subject_facts,
            create=self._create_dataset,
            parent=self,
        )
        if not dialog.exec():
            return
        inputs = dialog.inputs
        try:
            recording = import_file(
                path,
                inputs.dataset,
                inputs.subject,
                inputs.run,
                age=inputs.age,
            )
        except (OSError, ValueError) as error:
            report(f"Could not import {Path(path).name}: {error}")
            return
        self._open_path(str(recording))

    def _create_dataset(self, name: str, task: str) -> Path:
        return new_dataset(self._context.folders.bids, name, task)

    def _open_path(self, path: str) -> None:
        progress = None if self._snapshot is None else self._snapshot.stream.progress
        source = self._context.source()
        speed = (
            progress.speed
            if progress is not None
            else source.speed
            if isinstance(source, FileSpec)
            else 1.0
        )
        self._context.open_source(FileSpec(path, speed))

    def _show_dataset(self, dataset: Path | None, chosen: Path | None = None) -> None:
        """List the datasets again and show ``dataset`` with its recordings."""
        found = list_datasets(self._context.folders.bids)
        self._datasets = tuple(path.absolute() for path in found)
        self._dataset = None if dataset is None else dataset.absolute()
        if self._dataset is not None and self._dataset not in self._datasets:
            self._datasets = (*self._datasets, self._dataset)
        self._recordings = (
            ()
            if self._dataset is None
            else tuple(path.absolute() for path in list_recordings(self._dataset))
        )
        self._chosen = chosen if chosen in self._recordings else None
        self.streams.fields.set_dataset(self._dataset)

    def _choose_dataset(self, index: int) -> None:
        if 0 <= index < len(self._datasets):
            self._show_dataset(self._datasets[index])
            self._follow_dataset()
            self._show()

    def _choose_recording(self, row: int) -> None:
        self._chosen = self._recordings[row] if 0 <= row < len(self._recordings) else None
        self._show()

    def _new_dataset(self) -> None:
        dialog = NewDatasetDialog(self._create_dataset, self)
        if dialog.exec() and dialog.dataset is not None:
            self._show_dataset(dialog.dataset)
            self._follow_dataset()
            self._show()

    def _choose_kind(self, index: int) -> None:
        self._kind = "lsl" if index else "file"
        if not index and not self._datasets:
            self._show_dataset(self._dataset)
        if index:
            self._follow_dataset()
            if not self._searched:
                self._discover()
        self._show()

    def _discover(self) -> None:
        self._searched = True
        self._results = replace(self._results, searching=True, error=None)
        self._discovery.start()
        self._show()

    def _discovered(self, result: Discovery) -> None:
        self._results = result
        if self._choice.data is None:
            self._choice = default_choice(
                result.streams, self._context.source(), self._own(), self._marker_mode()
            )
        self._show()

    def _choose_stream(self, row: int) -> None:
        self._choice = choose_row(self._choice, self._results.streams, row)
        self._show()

    def _choose_markers(self, mode: MarkerMode) -> None:
        self._marker_picked = True
        self._choice = replace(self._choice, marker_mode=mode)
        self._open_triggers()
        self._show()

    def _connect_stream(self) -> None:
        """Open the chosen streams, captured into the recording set on the Streams card; the
        Experiment tab's triggers are opened first when they are the markers."""
        self._open_triggers()
        chosen = chosen_streams(self._choice, self._results.streams, self._own())
        fields = self.streams.fields
        facts = fields.facts
        if chosen is None or facts is None or not fields.view.ready:
            return
        inputs = fields.inputs
        recording = recording_path(inputs.dataset, inputs.subject, facts.task, inputs.run)
        self._context.open_source(
            LslSpec(
                *chosen,
                str(recording.absolute()),
                None if facts.participant else inputs.age,
            )
        )
        fields.refresh()

    def _recording(self) -> Path:
        """Return the open source's recording: the file, or the stream's capture target."""
        source = self._context.source()
        return Path(source.path if isinstance(source, FileSpec) else source.recording).absolute()

    def _read_positions(self) -> PositionsFacts | None:
        try:
            return positions_facts(self._recording())
        except (OSError, ValueError) as error:
            self._context.report(f"Could not read the positions' files: {error}")
            return None

    def _positions_from_file(self) -> None:
        """Set the positions from an ``optodes.tsv`` the user picks, after checking it covers
        the source and, when the subject has positions, asking first."""
        if self._snapshot is None or self._view is None or self._view.positions is None:
            return
        folder = self._context.folders.montages
        folder.mkdir(parents=True, exist_ok=True)
        path = choose_optodes(self, folder)
        if not path:
            return
        channels = self._snapshot.source.channels
        report = self._context.report
        try:
            check_positions(path, channels)
        except (OSError, ValueError) as error:
            report(f"Could not use {Path(path).name}: {error}")
            return
        replaces = self._view.positions.replaces
        if replaces and not confirm(self, "Replace positions", f"{replaces} Go ahead?"):
            return
        self._save_positions(optodes=path)

    def _edit_positions(self) -> None:
        """Edit the positions' distances on the map, then save them, asking first when they
        replace the subject's."""
        snapshot, facts = self._snapshot, self._positions
        if snapshot is None or facts is None or snapshot.source.montage is None:
            return
        names = tuple(pairs(snapshot.source.channels))
        edited = edit_positions(self, snapshot.source.montage, names, facts.subject)
        if edited is None or edited == snapshot.source.montage:
            return
        replaces = "" if self._view.positions is None else self._view.positions.replaces
        if replaces and not confirm(self, "Replace positions", f"{replaces} Go ahead?"):
            return
        self._save_positions(montage=edited)

    def _save_positions(self, **given: object) -> None:
        """Save ``optodes`` or ``montage`` as the subject's positions and send them."""
        try:
            montage = save_positions(self._recording(), self._snapshot.source.channels, **given)
        except (OSError, ValueError) as error:
            self._context.report(f"Could not save the positions: {error}")
            return
        self._context.submit(SetPositions(montage))
        self._positions = self._read_positions()
        self._show()

    def _edit_markers(self, edit: object) -> None:
        self._editing.edit(edit)
        self._show()
