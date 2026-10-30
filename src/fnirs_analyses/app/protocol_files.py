"""Protocol files for the Session tab: the ``*.json`` files of a folder, read, saved and deleted
without Qt.

A file that can't be read keeps its error, so the tab can list it and say why when it is chosen.
Saving and deleting pass ``OSError`` on, for the tab to show. Protocols are small, so this runs on
the GUI thread.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from fnirs_analyses.core.protocol import Protocol, load_protocol, save_protocol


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


def save_protocol_file(protocol: Protocol, path: Path) -> ProtocolFile:
    """Write ``protocol`` to ``path`` (its folder is made if needed) and return the file as read
    back; raise ``OSError`` when it can't be written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    save_protocol(protocol, path)
    return read_protocol(path)


def delete_protocol_file(path: Path) -> None:
    """Delete the protocol file at ``path``; raise ``OSError`` when it can't be deleted."""
    path.unlink()


def suggested_path(folder: Path, name: str, *, fallback: str = "protocol") -> Path:
    """Return a free ``.json`` path in ``folder`` named after ``name``: lowercase words joined by
    ``_`` (``fallback`` when none are left), with ``_2``, ``_3``, … when taken."""
    stem = "_".join(re.findall(r"[a-z0-9]+", name.lower())) or fallback
    path = folder / f"{stem}.json"
    number = 2
    while path.exists():
        path = folder / f"{stem}_{number}.json"
        number += 1
    return path
