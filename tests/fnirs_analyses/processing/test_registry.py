"""Tests for processing/registry.py: every kind and method is complete and round-trips."""

from __future__ import annotations

import pytest

from fnirs_analyses.processing.base import DOMAINS, Status
from fnirs_analyses.processing.params import param_specs
from fnirs_analyses.processing.presets import StageSettings
from fnirs_analyses.processing.registry import STAGES, stage_kind

METHODS = [(kind, method) for kind, stage in STAGES.items() for method in stage.methods]


def test_the_kinds_and_methods_are_the_specs() -> None:
    assert {kind: list(stage.methods) for kind, stage in STAGES.items()} == {
        "optical_density": ["standard", "ts_implementation"],
        "beer_lambert": ["standard", "ts_implementation"],
        "butterworth": ["standard", "ts_implementation", "dspfilters"],
        "moving_average": ["standard"],
        "exponential_moving_average": ["standard"],
        "linear_detrend": ["standard"],
        "common_average": ["standard"],
        "cbsi": ["standard"],
    }


def test_conversions_take_one_domain_and_filters_every_domain() -> None:
    assert (STAGES["optical_density"].domains, STAGES["optical_density"].converts_to) == (
        ("raw",),
        "od",
    )
    assert (STAGES["beer_lambert"].domains, STAGES["beer_lambert"].converts_to) == (("od",), "hb")
    for kind in ("butterworth", "moving_average", "exponential_moving_average", "linear_detrend"):
        assert (STAGES[kind].domains, STAGES[kind].converts_to) == (DOMAINS, None)
    # Referencing needs comparable channels, CBSI each pair's HbO and HbR.
    assert (STAGES["common_average"].domains, STAGES["common_average"].converts_to) == (
        ("od", "hb"),
        None,
    )
    assert (STAGES["cbsi"].domains, STAGES["cbsi"].converts_to) == (("hb",), None)


@pytest.mark.parametrize(("kind", "method"), METHODS)
def test_every_method_is_complete(kind: str, method: str) -> None:
    info = STAGES[kind].methods[method]
    defaults = info.params()

    param_specs(info.params)
    settings = StageSettings(kind, method)
    assert settings.params == defaults
    assert StageSettings.from_dict(settings.to_dict()) == settings
    assert info.source
    assert (info.build is None) == (info.status is Status.PLACEHOLDER)
    assert info.status is not Status.STANDARD or method == "standard"


def test_an_unknown_kind_or_method_raises() -> None:
    with pytest.raises(ValueError, match="Unknown stage kind 'notch'; use one of optical_density"):
        stage_kind("notch")
    with pytest.raises(ValueError, match="Unknown Moving average method 'ts'; use one of standard"):
        STAGES["moving_average"].method("ts")
