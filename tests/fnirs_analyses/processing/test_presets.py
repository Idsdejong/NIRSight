"""Tests for processing/presets.py: the built-ins, the JSON form, the chain checks and building."""

from __future__ import annotations

import copy
from collections.abc import Callable

import numpy as np
import pytest
from scipy.signal import butter

from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.processing.base import PipelineContext, TapInfo
from fnirs_analyses.processing.beer_lambert import BeerLambertParams
from fnirs_analyses.processing.beer_lambert_ts_implementation import (
    BeerLambertTsImplementationParams,
)
from fnirs_analyses.processing.filters import BandPassParams, SosFilter
from fnirs_analyses.processing.moving_average import MovingAverageParams
from fnirs_analyses.processing.presets import (
    BUILT_IN_PRESETS,
    REFERENCE,
    SWEEP,
    TS_INSPIRED,
    Preset,
    StageSettings,
)
from tests.fnirs_analyses import helpers

REFERENCE_DICT = {
    "format": "fnirs-analyses/preset",
    "version": 2,
    "name": "Reference",
    "stages": [
        {"kind": "optical_density", "method": "standard", "enabled": True, "params": {}},
        {
            "kind": "beer_lambert",
            "method": "standard",
            "enabled": True,
            "params": {"extinction": "prahl", "dpf": {"760": 6.0, "850": 6.0}},
        },
        {
            "kind": "butterworth",
            "method": "standard",
            "enabled": True,
            "params": {"low_hz": 0.01, "high_hz": 0.2, "order": 2},
        },
    ],
}
HB_TAP = TapInfo(describe_channels(["S1_D1 hbo", "S1_D1 hbr", "S1_D1 hbt"]), "µM")
CONTEXT = PipelineContext(describe_channels(["S1_D1 760", "S1_D1 850"]), 4.0)
OD, BEER_LAMBERT = REFERENCE.stages[:2]


def test_reference_is_the_spec_chain() -> None:
    assert [(s.kind, s.method, s.enabled) for s in REFERENCE.stages] == [
        ("optical_density", "standard", True),
        ("beer_lambert", "standard", True),
        ("butterworth", "standard", True),
    ]
    assert BEER_LAMBERT.params == BeerLambertParams("prahl", ((760, 6), (850, 6)))
    assert REFERENCE.stages[2].params == BandPassParams(0.01, 0.2, 2)
    assert BUILT_IN_PRESETS == {
        "Reference": REFERENCE,
        "TS-inspired": TS_INSPIRED,
        "Sweep preset": SWEEP,
    }


def test_the_sweep_preset_is_reference_with_the_high_pass_at_0_02_hz() -> None:
    assert SWEEP.stages[:2] == REFERENCE.stages[:2]
    assert (SWEEP.stages[2].kind, SWEEP.stages[2].method) == ("butterworth", "standard")
    assert SWEEP.stages[2].params == BandPassParams(0.02, 0.2, 2)


def test_ts_inspired_is_ts_default_preprocessing() -> None:
    assert [(s.kind, s.method, s.enabled) for s in TS_INSPIRED.stages] == [
        ("optical_density", "ts_implementation", True),
        ("beer_lambert", "ts_implementation", True),
        ("moving_average", "standard", True),
    ]
    assert TS_INSPIRED.stages[1].params == BeerLambertTsImplementationParams(200.0)
    assert TS_INSPIRED.stages[2].params == MovingAverageParams(True, 2, 0.4, True, 2, 0.03)
    assert TS_INSPIRED.unimplemented() == ()


def test_reference_to_dict_is_the_documented_json() -> None:
    assert REFERENCE.to_dict() == REFERENCE_DICT


@pytest.mark.parametrize("preset", [REFERENCE, TS_INSPIRED], ids=lambda preset: preset.name)
def test_built_ins_round_trip(preset: Preset) -> None:
    assert Preset.from_dict(preset.to_dict()) == preset


def test_a_custom_preset_round_trips() -> None:
    preset = Preset(
        "Mine",
        (
            OD,
            StageSettings("beer_lambert", params=BeerLambertParams(dpf={850: 5.5, 760: 6.2})),
            StageSettings("butterworth", params=BandPassParams(0.02, 0.5, 3)),
            StageSettings("moving_average", "standard", enabled=False),
        ),
    )

    assert Preset.from_dict(preset.to_dict()) == preset


def changed(edit: Callable[[dict], None]) -> dict:
    data = copy.deepcopy(REFERENCE_DICT)
    edit(data)
    return data


def stage(data: dict, index: int) -> dict:
    return data["stages"][index]


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        (lambda d: stage(d, 2).update(kind="notch"), "Unknown stage kind 'notch'"),
        (lambda d: stage(d, 2).update(method="fancy"), "Unknown Butterworth method 'fancy'"),
        (lambda d: stage(d, 1).update(method="fancy"), "Unknown Beer–Lambert method"),
        (
            lambda d: stage(d, 1)["params"].update(extinction="moaveni"),
            "extinction must be one of prahl",
        ),
        (
            lambda d: stage(d, 2)["params"].update(width=1),
            r"params has unknown keys \['width'\]",
        ),
        (lambda d: stage(d, 2)["params"].pop("order"), "params is missing order"),
        (lambda d: d.update(colour="red"), r"A preset has unknown keys \['colour'\]"),
        (lambda d: d.pop("stages"), "A preset is missing stages"),
        (lambda d: stage(d, 1)["params"].pop("dpf"), "params is missing dpf"),
        (lambda d: stage(d, 2).pop("enabled"), "A stage is missing enabled"),
        (lambda d: stage(d, 2)["params"].update(low_hz=0.3), "0 < low_hz < high_hz"),
        (lambda d: stage(d, 2)["params"].update(low_hz="0.01"), "low_hz must be a number"),
        (lambda d: stage(d, 2)["params"].update(order=0), "order must be a whole number"),
        (lambda d: stage(d, 2)["params"].update(order=2.5), "order must be a whole number"),
        (lambda d: stage(d, 2)["params"].update(order=True), "order must be a whole number"),
        (lambda d: stage(d, 2).update(enabled="yes"), "'enabled' must be true or false"),
        (lambda d: stage(d, 1)["params"]["dpf"].update({"850": 0}), "both must be > 0"),
        (lambda d: stage(d, 1)["params"]["dpf"].update({"red": 6}), "'red' is not in nm"),
        (lambda d: d.update(name=" "), "A preset needs a name"),
        (lambda d: d.update(format="fnirs-analyses/montage"), "Expected a fnirs-analyses/preset"),
        (lambda d: d.update(version=3), "version 3 is not supported"),
        (lambda d: d.update(version=1), r"old format \(version 1\).*retrain the model"),
        (lambda d: d["stages"].pop(0), "Beer–Lambert, can't take raw data"),
        (lambda d: d["stages"].pop(1), "ends with od data"),
        (lambda d: stage(d, 1).update(enabled=False), "Beer–Lambert can't be turned off"),
        (
            lambda d: d["stages"].insert(1, stage(d, 0)),
            "stage 2, Optical density, can't take od data",
        ),
    ],
)
def test_an_invalid_preset_raises(edit: Callable[[dict], None], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        Preset.from_dict(changed(edit))


def test_a_stage_without_params_gets_its_methods_defaults() -> None:
    assert StageSettings("moving_average", "standard").params == MovingAverageParams()


def test_params_of_another_method_raise() -> None:
    with pytest.raises(ValueError, match="params must be MovingAverageParams"):
        StageSettings("moving_average", "standard", params=BandPassParams())


def test_a_non_stage_raises() -> None:
    with pytest.raises(ValueError, match="BandPassParams is not a stage"):
        Preset("Odd", (OD, BEER_LAMBERT, BandPassParams()))


def test_a_dpf_given_twice_raises() -> None:
    with pytest.raises(ValueError, match="760 nm is given twice"):
        BeerLambertParams(dpf=((760, 6.0), (760.0, 5.0)))


def test_dpf_is_stored_sorted_as_floats() -> None:
    params = BeerLambertParams(dpf={850: 5, 760: 6})

    assert params.dpf == ((760.0, 6.0), (850.0, 5.0))
    assert params.dpf_by_wavelength() == {760.0: 6.0, 850.0: 5.0}


def test_unimplemented_lists_enabled_placeholder_stages(test_kinds: None) -> None:
    placeholder = StageSettings(helpers.PLACEHOLDER_KIND, "placeholder")
    disabled = StageSettings(helpers.PLACEHOLDER_KIND, "placeholder", enabled=False)

    assert REFERENCE.unimplemented() == ()
    assert Preset("On", (OD, BEER_LAMBERT, placeholder)).unimplemented() == (
        "Test placeholder (placeholder)",
    )
    assert Preset("Off", (OD, BEER_LAMBERT, disabled)).unimplemented() == ()


def test_build_gives_scipys_band_pass() -> None:
    built = REFERENCE.stages[2].build(HB_TAP, CONTEXT)

    assert isinstance(built, SosFilter)
    np.testing.assert_array_equal(
        built.sos, butter(2, [0.01, 0.2], btype="bandpass", fs=4.0, output="sos")
    )
    assert built.output_channels == HB_TAP.channels
    assert built.output_unit == "µM"


def test_a_placeholder_method_raises_when_built(test_kinds: None) -> None:
    with pytest.raises(
        NotImplementedError, match="Test placeholder method 'placeholder' is a placeholder"
    ):
        StageSettings(helpers.PLACEHOLDER_KIND, "placeholder").build(HB_TAP, CONTEXT)
