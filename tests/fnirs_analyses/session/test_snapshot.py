"""Tests for session/snapshot.py: the re-exports app/ relies on."""

from __future__ import annotations

from fnirs_analyses.session import commands, snapshot


def test_every_exported_name_exists() -> None:
    for module in (snapshot, commands):
        missing = [name for name in module.__all__ if not hasattr(module, name)]
        assert not missing, f"{module.__name__} lacks {missing}"


def test_the_types_app_needs_are_exported() -> None:
    assert {"SourceInfo", "Progress", "Preset", "Tap", "TAPS", "Flag", "BaselineQuality"} <= set(
        snapshot.__all__
    )


def test_the_model_types_app_needs_are_exported() -> None:
    model_types = {
        "ModelStatus",
        "ModelState",
        "ModelNow",
        "ExpectedNow",
        "BundleInfo",
        "Check",
        "ChannelUse",
        "Classes",
        "Predictions",
        "Scores",
        "BlockScore",
        "SwitchKind",
        "Behaviour",
        "NO_CLASS",
    }
    assert model_types <= set(snapshot.__all__)
    assert {"LoadBundle", "StopModel"} <= set(commands.__all__)
