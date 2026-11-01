"""The Session tab: a sidebar with the source and what it provides, then the protocol, montage,
baseline, method settings and recording cards (docs/program/ui.md "Session").

The protocol, the baseline rule, the participant's age and the processing sample rate apply to
the running session at once (``SetProtocol``, ``SetBaselineRule``, ``SetParticipantAge``,
``SetProcessingSampleRate``); the protocol card's actions are carried out by ``ProtocolEditing``.
Open… starts a new session through ``TabContext.open_source``; the window carries the protocol,
baseline rule, view preset and bundle over. Restart is in the transport row.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QVBoxLayout, QWidget

from fnirs_analyses.app.discovery import StreamDiscovery
from fnirs_analyses.app.montage_files import find_montages, read_montage_file
from fnirs_analyses.app.tabs.base import Tab, TabContext, page_layout, title_row
from fnirs_analyses.app.tabs.session.cards import BaselineCard
from fnirs_analyses.app.tabs.session.method_settings_card import MethodSettingsCard
from fnirs_analyses.app.tabs.session.montage_card import MontageCard
from fnirs_analyses.app.tabs.session.protocol_card import ProtocolCard
from fnirs_analyses.app.tabs.session.protocol_editing import ProtocolEditing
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
from fnirs_analyses.session.commands import SetMontage, StartRecording, StopRecording
from fnirs_analyses.session.factory import FileSpec, LslSpec, SourceSpec
from fnirs_analyses.session.snapshot import Snapshot

CARDS_BREAKPOINT_PX = 920  # the protocol card and the other cards side by side from this width
RECORDING_FILTER = "Recordings (*.nirs *.snirf)"


def choose_recording(parent: QWidget, start: Path) -> str:
    """Return the recording the user picks, starting in ``start``; ``""`` when cancelled."""
    return QFileDialog.getOpenFileName(parent, "Open recording", str(start), RECORDING_FILTER)[0]


class SessionTab(Tab):
    """The Session tab, rendering a ``SessionView``.

    The protocol files are listed when the tab is built and whenever one is chosen or saved; a
    chosen file is read again, and if it can't be used the card says why and the session keeps its
    protocol.
    """

    freezes = False

    def __init__(self, context: TabContext, *, discovery: StreamDiscovery | None = None) -> None:
        super().__init__()
        self._context = context
        self._editing = ProtocolEditing(context.submit, context.folders.protocols, self)
        self._snapshot: Snapshot | None = None
        self._view: SessionView | None = None
        self._source: SourceSpec | None = None
        self._kind = "file"
        self._discovery = discovery or StreamDiscovery(self)
        self._discovery.finished.connect(self._discovered)
        self._results = Discovery()
        self._searched = False
        self._choice = StreamChoice()
        self._montages = find_montages(context.folders.montages)
        self._montage_error: str | None = None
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
        self.protocol = ProtocolCard()
        self.montage = MontageCard()
        self.baseline = BaselineCard(context.submit)
        self.method_settings = MethodSettingsCard(context.submit)
        self.recording = RecordingCard()
        self.cards = ResponsiveRow(CARDS_BREAKPOINT_PX, TOKENS.card_gap)
        self.cards.add(self.protocol, 4)
        self.cards.add(self._settings_column(), 3)
        column.addWidget(self.cards)
        column.addStretch(1)
        self.sidebar.open_button.clicked.connect(self._open)
        self.sidebar.kind_chosen.connect(self._choose_kind)
        self.sidebar.marker_chosen.connect(self._choose_markers)
        self.montage.chosen.connect(self._choose_montage)
        self.recording.toggled.connect(self._record)
        self.recording.choose.connect(self._choose_recording_folder)
        self._connect_protocol()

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
            if isinstance(source, LslSpec):
                self._record_to = source.record_to
                if source.record_to is not None:
                    self._recording_root = source.record_to
        self._editing.follow(snapshot.settings.protocol)
        self._show()

    def update_view(self, view: SessionView) -> None:
        """Show ``view``."""
        if view == self._view:
            return
        self._view = view
        self.sidebar.update_view(view.source)
        self.protocol.update_view(view.protocol)
        self.montage.update_view(view.montage)
        self.baseline.update_view(view.baseline)
        self.method_settings.update_view(view.method_settings)
        self.recording.update_view(view.recording)
        self.streams.setVisible(view.streams is not None)
        if view.streams is not None:
            self.streams.update_view(view.streams)

    def unsaved_changes(self) -> str:
        """Return which protocol has unsaved changes, or ``""``."""
        draft = self._editing.draft
        if draft is None or not self._editing.unsaved:
            return ""
        return f"Protocol {draft.name.strip() or 'unnamed'} has unsaved changes."

    def _settings_column(self) -> QWidget:
        """Return the column of the montage, baseline, method settings and recording cards."""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(TOKENS.card_gap)
        for card in (self.montage, self.baseline, self.method_settings, self.recording):
            layout.addWidget(card)
        layout.addStretch(1)
        return widget

    def _connect_protocol(self) -> None:
        card, editing = self.protocol, self._editing
        card.chosen.connect(self._choose_protocol)
        card.edited.connect(lambda edit: self._act(editing.edit, edit))
        card.new.connect(lambda: self._act(editing.new, self._trigger_values()))
        card.save.connect(lambda: self._act(editing.save))
        card.save_as.connect(lambda: self._act(editing.save_as))
        card.delete.connect(lambda: self._act(editing.delete))
        card.revert.connect(lambda: self._act(editing.revert))

    def _show(self) -> None:
        if self._snapshot is None:
            return
        editing = self._editing
        self.update_view(
            session_view(
                self._snapshot,
                SessionInputs(
                    self._context.source(),
                    editing.files,
                    editing.draft,
                    editing.error,
                    self._kind,
                    self._results,
                    self._choice,
                    self._montages,
                    self._montage_error,
                    self._recording_root,
                    self._record_to,
                ),
            )
        )

    # actions

    def _open(self) -> None:
        path = choose_recording(self, self._context.folders.data)
        if not path:
            return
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

    def _choose_kind(self, index: int) -> None:
        self._kind = "lsl" if index else "file"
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

    def _choose_montage(self, index: int) -> None:
        if self._view is None or not 0 <= index < len(self._view.montage.choices):
            return
        choice = self._view.montage.choices[index]
        file = choice.file
        if choice.other:
            path = QFileDialog.getOpenFileName(
                self, "Choose montage", str(self._context.folders.montages), "Montages (*.json)"
            )[0]
            if not path:
                self.montage.update_view(self._view.montage)
                return
            file = read_montage_file(Path(path))
        elif file is not None:
            file = read_montage_file(file.path)
        self._montage_error = None if file is None else file.error
        if self._montage_error is None:
            self._context.submit(SetMontage(choice.montage if file is None else file.montage))
        self._montages = find_montages(self._context.folders.montages)
        if file is not None and file.path not in [f.path for f in self._montages]:
            self._montages = (*self._montages, file)
        self._view = None
        self._show()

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

    def _choose_protocol(self, index: int) -> None:
        if self._view is None:
            return
        changed = self._editing.choose(self._view.protocol.choices[index])
        self._show()
        if not changed:
            self.protocol.reset_selection()

    def _act(self, action: Callable[..., None], *args: object) -> None:
        action(*args)
        self._show()

    def _trigger_values(self) -> list[int]:
        triggers = () if self._snapshot is None else self._snapshot.triggers
        return [trigger.value for trigger in triggers]
