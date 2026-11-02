"""Tests for the replay_headless launcher: S01R1 without a model ends with the M4 milestone line."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from fnirs_analyses import replay_headless
from fnirs_analyses.sources.file import MAX_SPEED


@pytest.mark.data
def test_s01r1_replays_to_the_end(
    s01_nirs: Callable[[int], Path],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(replay_headless, "FILE", s01_nirs(1))
    monkeypatch.setattr(replay_headless, "BUNDLE", None)
    monkeypatch.setattr(replay_headless, "SPEED", MAX_SPEED)
    monkeypatch.setattr(replay_headless, "PRINT_INTERVAL_SECONDS", 0.01)

    assert replay_headless.main() == 0

    lines = capsys.readouterr().out.splitlines()
    assert lines[-1] == (
        "349.7 / 349.7 s · finished · backlog 0.0 s · baseline 0.0–20.0 s · "
        "47 good, 1 check, 0 bad · trigger 8 · final rest at 330.0 s"
    )
    assert "info: Quality flags from the baseline: 47 good, 1 check, 0 bad" in lines
