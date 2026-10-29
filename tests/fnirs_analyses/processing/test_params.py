"""Tests for processing/params.py: specs from field metadata, the checks and strict JSON."""

from __future__ import annotations

from dataclasses import dataclass, field

import pytest

from fnirs_analyses.processing.beer_lambert import BeerLambertParams
from fnirs_analyses.processing.filters import BandPassParams
from fnirs_analyses.processing.params import (
    ParamSpec,
    check_params,
    param,
    param_specs,
    params_from_dict,
    params_to_dict,
)
from fnirs_analyses.processing.ts.moving_average import MovingAverageParams


def test_specs_follow_the_fields_metadata_and_types() -> None:
    assert param_specs(BandPassParams)[0] == ParamSpec("low_hz", "Low edge", "Hz", "number", (), "")
    assert [spec.kind for spec in param_specs(BandPassParams)] == ["number", "number", "whole"]
    extinction, dpf = param_specs(BeerLambertParams)
    assert (extinction.kind, extinction.choices) == ("choice", ("prahl",))
    assert dpf.kind == "per_wavelength"
    assert param_specs(MovingAverageParams)[0].kind == "boolean"


@dataclass(frozen=True, slots=True)
class NoDefault:
    value: float = field(metadata=param("Value"))


@dataclass(frozen=True, slots=True)
class NoMetadata:
    value: float = 1.0


@dataclass(frozen=True, slots=True)
class UnknownType:
    value: list = field(default=(), metadata=param("Value"))


@dataclass(frozen=True, slots=True)
class TextWithoutChoices:
    value: str = field(default="a", metadata=param("Value"))


@pytest.mark.parametrize(
    ("params_type", "message"),
    [
        (NoDefault, "NoDefault.value needs a default"),
        (NoMetadata, "NoMetadata.value needs param"),
        (UnknownType, "UnknownType.value has type"),
        (TextWithoutChoices, "a str field needs choices"),
    ],
)
def test_a_params_class_that_cant_be_edited_raises(params_type: type, message: str) -> None:
    with pytest.raises(TypeError, match=message):
        param_specs(params_type)


def test_check_params_stores_numbers_as_floats_and_sorts_wavelengths() -> None:
    params = MovingAverageParams(low_pass_hz=1)

    assert params.low_pass_hz == 1.0
    assert isinstance(params.low_pass_hz, float)
    assert BeerLambertParams(dpf={850: 5, 760: 6}).dpf == ((760.0, 6.0), (850.0, 5.0))


@pytest.mark.parametrize(
    ("make", "message"),
    [
        (lambda: MovingAverageParams(low_pass=1), "low_pass must be true or false"),
        (lambda: MovingAverageParams(low_pass_order=True), "low_pass_order must be a whole"),
        (lambda: MovingAverageParams(low_pass_order=2.0), "low_pass_order must be a whole"),
        (lambda: MovingAverageParams(low_pass_hz="0.4"), "low_pass_hz must be a number"),
        (lambda: BeerLambertParams(extinction="mne"), "extinction must be one of prahl"),
        (lambda: BeerLambertParams(dpf=(760, 6)), "dpf must be"),
        (lambda: BeerLambertParams(dpf={760: -6}), "both must be > 0"),
    ],
)
def test_check_params_names_the_bad_parameter(make, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        make()


@dataclass(frozen=True, slots=True)
class Plain:
    count: int = field(default=1, metadata=param("Count"))

    def __post_init__(self) -> None:
        check_params(self)


def test_params_round_trip_through_json_data() -> None:
    params = BeerLambertParams(dpf={760: 6.2, 850: 5.5})

    data = params_to_dict(params)

    assert data == {"extinction": "prahl", "dpf": {"760": 6.2, "850": 5.5}}
    assert params_from_dict(BeerLambertParams, data, "The params") == params
    assert params_from_dict(Plain, {"count": 3}, "The params") == Plain(3)


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"extinction": "prahl"}, "The params is missing dpf"),
        ({"extinction": "prahl", "dpf": {}, "x": 1}, r"unknown keys \['x'\]"),
        ({"extinction": "prahl", "dpf": [[760, 6]]}, "dpf must be an object"),
        ({"extinction": "prahl", "dpf": {"760nm": 6}}, "'760nm' is not in nm"),
    ],
)
def test_params_from_dict_is_strict(data: dict, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        params_from_dict(BeerLambertParams, data, "The params")
