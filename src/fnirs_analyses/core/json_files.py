"""Reading and writing the package's JSON files, with their ``format`` and ``version`` header.

Every JSON file the package writes (protocols, montages, later presets and bundles) starts with
``{"format": ..., "version": ...}``. A type's ``to_dict()`` adds the header with ``header()`` and
its ``from_dict()`` checks it with ``check_header()``, so an unknown file or version is rejected
with a clear message.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from pathlib import Path


def header(format_name: str, version: int) -> dict[str, object]:
    """Return the header fields ``{"format": format_name, "version": version}``."""
    return {"format": format_name, "version": version}


def check_header(data: Mapping[str, object], format_name: str, version: int) -> None:
    """Raise ``ValueError`` unless ``data`` has the given format and version."""
    found_format = data.get("format")
    if found_format != format_name:
        raise ValueError(f"Expected a {format_name} file, got format {found_format!r}")
    found_version = data.get("version")
    if found_version != version:
        raise ValueError(
            f"{format_name} version {found_version!r} is not supported; "
            f"this code reads version {version}"
        )


def read_json(path: str | os.PathLike[str]) -> dict[str, object]:
    """Return the JSON object stored in a UTF-8 file."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a JSON object, got {type(data).__name__}")
    return data


def write_json(path: str | os.PathLike[str], data: Mapping[str, object]) -> None:
    """Write ``data`` as UTF-8 JSON, indented by 2, with real characters and a trailing newline."""
    text = json.dumps(data, indent=2, ensure_ascii=False)
    Path(path).write_text(text + "\n", encoding="utf-8")
