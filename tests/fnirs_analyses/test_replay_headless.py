"""Tests for the replay_headless launcher: S01R1 without a model ends with the M4 milestone line,
and S01R2 with a bundle trained by train_bundle.py on S01R1 ends with the prediction and scores."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from fnirs_analyses import replay_headless
from fnirs_analyses import train_bundle as train_launcher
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


@pytest.mark.data
def test_s01r2_replays_with_a_bundle_trained_on_s01r1(
    s01_nirs: Callable[[int], Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    bundle = tmp_path / "s01r1_lda"
    monkeypatch.setattr(train_launcher, "FILES", [s01_nirs(1)])
    monkeypatch.setattr(train_launcher, "OUTPUT", bundle)
    assert train_launcher.main() == 0
    monkeypatch.setattr(replay_headless, "FILE", s01_nirs(2))
    monkeypatch.setattr(replay_headless, "BUNDLE", bundle)
    monkeypatch.setattr(replay_headless, "SPEED", MAX_SPEED)
    monkeypatch.setattr(replay_headless, "PRINT_INTERVAL_SECONDS", 0.01)

    assert replay_headless.main() == 0

    lines = capsys.readouterr().out.splitlines()
    assert "rest: 156 windows" in lines
    assert "info: Bundle S01R1 LDA rest vs tapping loaded: rest vs tapping, lda" in lines
    assert "info: First prediction at 30.0 s" in lines
    assert lines[-1].startswith("349.7 / 349.7 s · finished")
    assert lines[-1].endswith(" of 31 blocks")
