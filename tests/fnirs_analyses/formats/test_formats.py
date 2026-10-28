"""Tests for formats/__init__.py: picking the reader by file extension."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from fnirs_analyses import formats


def test_the_reader_is_picked_by_suffix_ignoring_case(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def reader(path: str | os.PathLike[str]) -> object:
        calls.append(path)
        return "recording"

    monkeypatch.setitem(formats.READERS, ".nirs", reader)

    assert formats.read_recording(Path("run.NIRS")) == "recording"
    assert calls == [Path("run.NIRS")]


def test_an_unknown_suffix_lists_the_supported_ones() -> None:
    with pytest.raises(ValueError, match=r"Can't read run\.xdf: supported file types are"):
        formats.read_recording("run.xdf")
    with pytest.raises(ValueError, match=r"\.nirs, \.snirf"):
        formats.read_recording("run")
