"""Protocol files for the Session tab: the ``*.json`` files of a folder, read without Qt.

A file that can't be read keeps its error, so the tab can list it and say why when it is chosen.
Protocols are small, so they are read on the GUI thread.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fnirs_analyses.core.protocol import Protocol, load_protocol


@dataclass(frozen=True, slots=True)
class ProtocolFile:
    """A protocol file: the protocol in it, or why it can't be read (``protocol`` None)."""

    path: Path
    protocol: Protocol | None
    error: str | None


def read_protocol(path: Path) -> ProtocolFile:
    """Return the protocol in ``path``, or the error that reading it raised."""
    try:
        return ProtocolFile(path, load_protocol(path), None)
    except (OSError, ValueError) as error:
        return ProtocolFile(path, None, str(error))


def find_protocols(folder: Path) -> tuple[ProtocolFile, ...]:
    """Return the ``*.json`` files in ``folder``, sorted by name, each read; none for a folder
    that doesn't exist."""
    if not folder.is_dir():
        return ()
    return tuple(read_protocol(path) for path in sorted(folder.glob("*.json")))
