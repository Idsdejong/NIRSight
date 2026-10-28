"""Reading and writing the package's JSON files, with their ``format`` and ``version`` header.

Every JSON file the package writes (protocols, montages, later presets and bundles) starts with
``{"format": ..., "version": ...}``. A type's ``to_dict()`` adds the header with ``header()`` and
its ``from_dict()`` checks it with ``check_header()``, so an unknown file or version is rejected
with a clear message. ``check_keys()`` and the ``require_*()`` functions check the rest of a strict
file's shape.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterable, Mapping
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


def check_keys(
    data: Mapping[str, object],
    required: Iterable[str],
    what: str,
    optional: Iterable[str] = (),
) -> None:
    """Raise ``ValueError`` naming the unknown keys of ``data``, or the missing required ones.

    ``what`` starts the message, e.g. ``"A preset"``. For files whose saved copies must be
    complete, so that a default never silently fills a gap.
    """
    required = tuple(required)
    known = (*required, *optional)
    unknown = [key for key in data if key not in known]
    if unknown:
        raise ValueError(f"{what} has unknown keys {unknown}; use {', '.join(known)}")
    missing = [key for key in required if key not in data]
    if missing:
        raise ValueError(f"{what} is missing {', '.join(missing)}")


def require_object(value: object, what: str) -> Mapping[str, object]:
    """Return ``value`` if it is a JSON object (a mapping); else raise ``ValueError``."""
    if not isinstance(value, Mapping):
        raise ValueError(f"{what} must be an object; got {type(value).__name__}")
    return value


def require_list(value: object, what: str) -> list[object]:
    """Return ``value`` if it is a JSON list; else raise ``ValueError``."""
    if not isinstance(value, list):
        raise ValueError(f"{what} must be a list; got {type(value).__name__}")
    return value


def require_text(value: object, what: str) -> str:
    """Return ``value`` if it is a string; else raise ``ValueError``."""
    if not isinstance(value, str):
        raise ValueError(f"{what} must be text; got {value!r}")
    return value


def require_number(value: object, what: str) -> float:
    """Return ``value`` as a float if it is an int or a float (not a bool); else raise."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"{what} must be a number; got {value!r}")
    return float(value)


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
