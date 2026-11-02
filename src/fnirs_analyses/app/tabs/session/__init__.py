"""The Session tab: a sidebar with the dataset, its recordings, the source and what it provides,
then the markers, baseline, method settings and recording cards (docs/program/ui.md "Session").

The marker map, the baseline rule and the processing sample rate apply to the running session at
once (``SetMarkers``, ``SetBaselineRule``, ``SetProcessingSampleRate``); the Markers card's edits
are carried out by ``MarkersEditing``. Open starts a new session on the chosen recording through
``TabContext.open_source``; the window keeps the settings and model within a dataset and loads
another dataset's. Restart is in the transport row.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QVBoxLayout, QWidget

from fnirs_analyses.app.discovery import StreamDiscovery
from fnirs_analyses.app.tabs.base import Tab, TabContext, page_layout, title_row
from fnirs_analyses.app.tabs.session.cards import BaselineCard
from fnirs_analyses.app.tabs.session.markers_card import MarkersCard
from fnirs_analyses.app.tabs.session.markers_editing import MarkersEditing
from fnirs_analyses.app.tabs.session.method_settings_card import MethodSettingsCard
from fnirs_analyses.app.tabs.session.new_dataset_dialog import NewDatasetDialog
from fnirs_analyses.app.tabs.session.recording_card import RecordingCard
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
    default_choice,
    lsl_spec,
)
from fnirs_analyses.app.widgets.responsive import ResponsiveRow
from fnirs_analyses.session.commands import StartRecording, StopRecording
from fnirs_analyses.session.dataset import dataset_of, list_datasets, list_recordings, new_dataset
from fnirs_analyses.session.factory import FileSpec, LslSpec, SourceSpec
from fnirs_analyses.session.snapshot import Snapshot

CARDS_BREAKPOINT_PX = 920  # the Markers card and the other cards side by side from this width
RECORDING_FILTER = "Recordings (*.nirs *.snirf)"


def choose_recording(parent: QWidget, start: Path) -> str:
    """Return the recording the user picks, starting in ``start``; ``""`` when cancelled."""
    return QFileDialog.getOpenFileName(parent, "Open recording", str(start), RECORDING_FILTER)[0]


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
        self._datasets: tuple[Path, ...] = ()
        self._dataset: Path | None = None
        self._recordings: tuple[Path, ...] = ()
        self._chosen: Path | None = None
        self._recording_root = str(context.folders.recordings)
        self._record_to: str | None = self._recording_root
        self.sidebar = SourceSidebar()
        column = page_layout(self, self.sidebar)
        row, _ = title_row(TITLE, CONTEXT)
        column.addLayout(row)
        self.streams = StreamsCard()
        self.streams.hide()
        self.streams.discover.connect(self._discover)
        self.streams.chosen.connect(self._choose_stream)
        self.streams.connect_requested.connect(self._connect_stream)
        column.addWidget(self.streams)
        self.markers = MarkersCard()
        self.baseline = BaselineCard(context.submit)
        self.method_settings = MethodSettingsCard(context.submit)
        self.recording = RecordingCard()
        self.cards = ResponsiveRow(CARDS_BREAKPOINT_PX, TOKENS.card_gap)
        self.cards.add(self.markers, 4)
        self.cards.add(self._settings_column(), 3)
        column.addWidget(self.cards)
        column.addStretch(1)
        self.sidebar.open_button.clicked.connect(self._open)
        self.sidebar.open_file_button.clicked.connect(self._open_file)
        self.sidebar.new_dataset_button.clicked.connect(self._new_dataset)
        self.sidebar.dataset_chosen.connect(self._choose_dataset)
        self.sidebar.recording_chosen.connect(self._choose_recording)
        self.sidebar.kind_chosen.connect(self._choose_kind)
        self.sidebar.marker_chosen.connect(self._choose_markers)
        self.recording.toggled.connect(self._record)
        self.recording.choose.connect(self._choose_recording_folder)
        self.markers.edited.connect(self._edit_markers)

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
            self._choice = default_choice(self._results.streams, source)
            if isinstance(source, FileSpec):
                self._show_dataset(dataset_of(source.path), Path(source.path).absolute())
            if isinstance(source, LslSpec):
                self._record_to = source.record_to
                if source.record_to is not None:
                    self._recording_root = source.record_to
        self._editing.follow(snapshot.settings.markers)
        self._show()

    def update_view(self, view: SessionView) -> None:
        """Show ``view``."""
        if view == self._view:
            return
        self._view = view
        self.sidebar.update_view(view.source)
        self.markers.update_view(view.markers)
        self.baseline.update_view(view.baseline)
        self.method_settings.update_view(view.method_settings)
        self.recording.update_view(view.recording)
        self.streams.setVisible(view.streams is not None)
        if view.streams is not None:
            self.streams.update_view(view.streams)

    def _settings_column(self) -> QWidget:
        """Return the column of the baseline, method settings and recording cards."""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(TOKENS.card_gap)
        for card in (self.baseline, self.method_settings, self.recording):
            layout.addWidget(card)
        layout.addStretch(1)
        return widget

    def _show(self) -> None:
        if self._snapshot is None:
            return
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
                    self._recording_root,
                    self._record_to,
                ),
            )
        )

    # actions

    def _open(self) -> None:
        if self._chosen is not None:
            self._open_path(str(self._chosen))

    def _open_file(self) -> None:
        path = choose_recording(self, self._context.folders.bids)
        if path:
            self._open_path(path)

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

    def _choose_dataset(self, index: int) -> None:
        if 0 <= index < len(self._datasets):
            self._show_dataset(self._datasets[index])
            self._show()

    def _choose_recording(self, row: int) -> None:
        self._chosen = self._recordings[row] if 0 <= row < len(self._recordings) else None
        self._show()

    def _new_dataset(self) -> None:
        def create(name: str, task: str) -> Path:
            return new_dataset(self._context.folders.bids, name, task)

        dialog = NewDatasetDialog(create, self)
        if dialog.exec() and dialog.dataset is not None:
            self._show_dataset(dialog.dataset)
            self._show()

    def _choose_kind(self, index: int) -> None:
        self._kind = "lsl" if index else "file"
        if not index and not self._datasets:
            self._show_dataset(self._dataset)
        if index and not self._searched:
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
            self._choice = default_choice(result.streams, self._context.source())
        self._show()

    def _choose_stream(self, row: int) -> None:
        self._choice = choose_row(self._choice, self._results.streams, row)
        self._show()

    def _choose_markers(self, mode: MarkerMode) -> None:
        self._choice = replace(self._choice, marker_mode=mode)
        self._show()

    def _connect_stream(self) -> None:
        spec = lsl_spec(self._choice, self._results.streams)
        if spec is not None:
            recording = None if self._snapshot is None else self._snapshot.recording
            root = (
                recording.root
                if recording is not None and recording.error is None
                else self._record_to
                if self._snapshot is None or self._snapshot.source.kind != "lsl"
                else None
            )
            self._context.open_source(replace(spec, record_to=root))

    def _record(self, on: bool) -> None:
        if self._snapshot is not None and self._snapshot.source.kind == "lsl":
            self._context.submit(StartRecording(self._recording_root) if on else StopRecording())
        else:
            self._record_to = self._recording_root if on else None
        self._show()

    def _choose_recording_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Recording folder", self._recording_root)
        if folder:
            self._recording_root = folder
            if self._record_to is not None:
                self._record_to = folder
            self._show()

    def _edit_markers(self, edit: object) -> None:
        self._editing.edit(edit)
        self._show()
