"""Tests for session/presets.py: the re-exports the Pipeline tab needs."""

from __future__ import annotations

from fnirs_analyses.session import presets


def test_every_exported_name_exists() -> None:
    missing = [name for name in presets.__all__ if not hasattr(presets, name)]

    assert not missing, f"session.presets lacks {missing}"


def test_the_editing_and_response_functions_are_exported() -> None:
    assert {
        "insert_stage",
        "remove_stage",
        "move_stage",
        "set_enabled",
        "set_method",
        "set_param",
        "insertable_kinds",
        "stage_gains",
        "chain_gain",
        "param_specs",
        "STAGES",
        "BUILT_IN_PRESETS",
    } <= set(presets.__all__)
