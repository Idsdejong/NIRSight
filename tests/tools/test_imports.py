"""Development modules can be inspected without running experiments or starting the app."""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest

from tests.fnirs_analyses.helpers import REPO_ROOT


@pytest.mark.parametrize(
    "module",
    (
        "tools.turbosatori.verify_exports",
        "tools.datasets.sport2_to_bids",
        "tools.datasets.finger_tapping_to_bids",
        "tools.diagnostics.render_review",
        "tools.diagnostics.colour_spacing_review",
        "tools.experiments.run_to_run_finger_tapping",
    ),
)
def test_launcher_import_has_no_runtime_side_effects(
    module: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def unexpected(*args: object, **kwargs: object) -> None:
        pytest.fail(f"Importing {module} attempted to start work")

    # Catch report writes, output-folder creation, UI/engine startup and spawned processes.
    import subprocess

    from fnirs_analyses.session.runner import SessionRunner

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(Path, "mkdir", unexpected)
    monkeypatch.setattr(Path, "write_text", unexpected)
    monkeypatch.setattr(SessionRunner, "start", unexpected)
    monkeypatch.setattr(subprocess, "Popen", unexpected)
    loaded = importlib.import_module(module)
    assert callable(loaded.main)
    if hasattr(loaded, "REPO_ROOT"):
        assert loaded.REPO_ROOT == REPO_ROOT
    if hasattr(loaded, "ROOT"):
        assert loaded.ROOT == REPO_ROOT
