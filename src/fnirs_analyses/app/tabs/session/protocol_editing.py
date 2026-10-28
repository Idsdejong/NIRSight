"""Protocol editing for the Session tab: the protocol files, the draft and the last file error,
and what each action of the protocol card does (choose, edit, New, Save, Save as…, Delete,
Revert).

The draft follows the session's protocol while it has no unsaved changes. A finished edit applies
to the session at once (``SetProtocol``) when the draft is a valid protocol; Save only writes the
file. Choosing another protocol or New asks before unsaved changes are dropped. The dialogs are
module functions, so tests can replace them.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QMessageBox, QWidget

from fnirs_analyses.app.protocol_files import (
    ProtocolFile,
    delete_protocol_file,
    find_protocols,
    read_protocol,
    save_protocol_file,
    suggested_path,
)
from fnirs_analyses.app.views.session.draft import (
    Edit,
    ProtocolDraft,
    apply_edit,
    check,
    draft_of,
    new_draft,
    unsaved,
)
from fnirs_analyses.app.views.session.protocol import ChoiceKind, ProtocolChoice
from fnirs_analyses.core.protocol import Protocol
from fnirs_analyses.session.commands import Command, SetProtocol

PROTOCOL_FILTER = "Protocols (*.json)"
_NOTHING = object()  # no SetProtocol waiting to reach the session


def choose_protocol_file(parent: QWidget, start: Path) -> str:
    """Return the protocol file the user picks, starting in ``start``; ``""`` when cancelled."""
    return QFileDialog.getOpenFileName(parent, "Protocol file", str(start), PROTOCOL_FILTER)[0]


def choose_protocol_save(parent: QWidget, start: Path) -> str:
    """Return where the user saves a protocol, suggesting ``start``; ``""`` when cancelled."""
    return QFileDialog.getSaveFileName(parent, "Save protocol as", str(start), PROTOCOL_FILTER)[0]


def confirm(parent: QWidget, title: str, text: str, action: str) -> bool:
    """Return whether the user confirms ``action`` (the button's text) after ``text``."""
    box = QMessageBox(QMessageBox.Icon.Question, title, text, parent=parent)
    yes = box.addButton(action, QMessageBox.ButtonRole.AcceptRole)
    box.addButton(QMessageBox.StandardButton.Cancel)
    box.exec()
    return box.clickedButton() is yes


class ProtocolEditing:
    """The protocol files of ``folder``, the draft and the last file error; each action changes
    them and sends ``SetProtocol`` through ``submit`` when the session's protocol should change.
    ``parent`` owns the dialogs."""

    def __init__(self, submit: Callable[[Command], None], folder: Path, parent: QWidget) -> None:
        self._submit = submit
        self._folder = folder
        self._parent = parent
        self._files = find_protocols(folder)
        self._draft: ProtocolDraft | None = None
        self._error: tuple[str, str] | None = None
        self._session: Protocol | None = None
        self._sent: object = _NOTHING

    @property
    def files(self) -> tuple[ProtocolFile, ...]:
        """Return the protocol files the combo lists."""
        return self._files

    @property
    def draft(self) -> ProtocolDraft | None:
        """Return the draft; None without a protocol."""
        return self._draft

    @property
    def error(self) -> tuple[str, str] | None:
        """Return the label and text of the last failed file action, or None."""
        return self._error

    @property
    def unsaved(self) -> bool:
        """Return whether the draft has changes its file doesn't have."""
        return self._draft is not None and unsaved(self._draft, check(self._draft))

    def follow(self, protocol: Protocol | None) -> None:
        """Note the session's ``protocol``; a draft without unsaved changes becomes a draft of it,
        in the file that holds it, once any protocol sent has reached the session."""
        self._session = protocol
        if self._sent is not _NOTHING:
            if protocol != self._sent:
                return
            self._sent = _NOTHING
        if self.unsaved:
            return
        if protocol is None:
            self._draft = None
        elif self._draft is None or self._draft.saved != protocol:
            self._draft = draft_of(protocol, self._path_of(protocol))

    # actions

    def choose(self, choice: ProtocolChoice) -> bool:
        """Use the protocol of ``choice``; return False when nothing changed (cancelled, or a
        file that can't be used)."""
        match choice.kind:
            case ChoiceKind.NONE:
                if not self._may_discard():
                    return False
                self._error = None
                self._draft = None
                self._apply(None)
                return True
            case ChoiceKind.FILE:
                return self._open(Path(choice.path))
            case ChoiceKind.OTHER:
                path = choose_protocol_file(self._parent, self._folder)
                return bool(path) and self._open(Path(path))
            case _:
                return False

    def edit(self, edit: Edit) -> None:
        """Apply ``edit`` to the draft; send the protocol when it is valid."""
        if self._draft is None:
            return
        self._draft = apply_edit(self._draft, edit)
        protocol = check(self._draft).protocol
        if protocol is not None:
            self._apply(protocol)

    def new(self, values: Sequence[int]) -> None:
        """Start a new draft with a row per trigger value in ``values``, and use it."""
        if not self._may_discard():
            return
        self._error = None
        self._draft = new_draft(values)
        self._apply(check(self._draft).protocol)

    def save(self) -> None:
        """Write the draft to its file."""
        if self._draft is not None and self._draft.path:
            self._write(Path(self._draft.path))

    def save_as(self) -> None:
        """Ask where to save the draft, suggesting a free name in the protocols folder, and write
        it there; the draft moves to that file."""
        protocol = None if self._draft is None else check(self._draft).protocol
        if protocol is None:
            return
        path = choose_protocol_save(self._parent, suggested_path(self._folder, protocol.name))
        if path:
            self._write(Path(path))

    def delete(self) -> None:
        """Delete the draft's file after asking; the session keeps the protocol, unsaved."""
        if self._draft is None or not self._draft.path:
            return
        path = Path(self._draft.path)
        text = f"Delete {path}? The session keeps using the protocol until you choose another."
        if not confirm(self._parent, "Delete protocol", text, "Delete"):
            return
        try:
            delete_protocol_file(path)
        except OSError as error:
            self._error = ("Not deleted", f"{path}: {error}")
            return
        self._error = None
        self._files = tuple(file for file in self._files if file.path != path)
        self._draft = replace(self._draft, path="", saved=None)

    def revert(self) -> None:
        """Go back to the draft's saved version, and use it."""
        if self._draft is None or self._draft.saved is None:
            return
        self._draft = draft_of(self._draft.saved, self._draft.path)
        self._apply(self._draft.saved)

    # helpers

    def _open(self, path: Path) -> bool:
        if not self._may_discard():
            return False
        file = read_protocol(path)
        self._files = _with_file(self._files, file)
        if file.protocol is None:
            self._error = ("Not used", file.error or "")
            return False
        self._error = None
        self._draft = draft_of(file.protocol, str(path))
        self._apply(file.protocol)
        return True

    def _write(self, path: Path) -> None:
        protocol = check(self._draft).protocol
        if protocol is None:
            return
        try:
            file = save_protocol_file(protocol, path)
        except OSError as error:
            self._error = ("Not saved", f"{path}: {error}")
            return
        self._error = None
        self._files = _with_file(self._files, file)
        self._draft = draft_of(protocol, str(path))

    def _apply(self, protocol: Protocol | None) -> None:
        """Send ``protocol`` unless the session has it, or will once a sent one arrives."""
        target = self._session if self._sent is _NOTHING else self._sent
        if protocol != target:
            self._submit(SetProtocol(protocol))
            self._sent = protocol

    def _may_discard(self) -> bool:
        if not self.unsaved:
            return True
        name = self._draft.name.strip() or "unnamed"
        text = f"Discard the unsaved changes to protocol {name}?"
        return confirm(self._parent, "Unsaved changes", text, "Discard")

    def _path_of(self, protocol: Protocol) -> str:
        return next((str(file.path) for file in self._files if file.protocol == protocol), "")


def _with_file(files: tuple[ProtocolFile, ...], file: ProtocolFile) -> tuple[ProtocolFile, ...]:
    """Return ``files`` with ``file`` in place of the one with its path, or added and sorted."""
    others = tuple(other for other in files if other.path != file.path)
    return tuple(sorted((*others, file), key=lambda each: each.path.name))
