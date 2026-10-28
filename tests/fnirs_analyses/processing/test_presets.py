"""Tests for processing/presets.py: the built-ins, the JSON file, validation and the registries."""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from dataclasses import fields
from pathlib import Path

import numpy as np
import pytest
from scipy.signal import butter

from fnirs_analyses.core.channels import describe_channels
from fnirs_analyses.processing.base import PipelineContext, TapInfo
from fnirs_analyses.processing.filters import SosFilter
from fnirs_analyses.processing.presets import (
    BUILT_IN_PRESETS,
    REFERENCE,
    STAGES,
    TS_INSPIRED,
    BandPassSettings,
    BeerLambertSettings,
    Preset,
    build_beer_lambert,
    build_filter,
    filter_from_dict,
    filter_to_dict,
    load_preset,
    save_preset,
)

REFERENCE_DICT = {
    "format": "fnirs-analyses/preset",
    "version": 1,
    "name": "Reference",
    "beer_lambert": {"method": "standard", "extinction": "prahl", "dpf": {"760": 6.0, "850": 6.0}},
    "filters": [
        {
            "kind": "bandpass",
            "enabled": True,
            "method": "standard",
            "params": {"low_hz": 0.01, "high_hz": 0.2, "order": 2},
        }
    ],
}
HB_TAP = TapInfo(describe_channels(["S1_D1 hbo", "S1_D1 hbr", "S1_D1 hbt"]), "µM")
CONTEXT = PipelineContext(describe_channels(["S1_D1 760", "S1_D1 850"]), 4.0)


def test_reference_is_the_spec_chain() -> None:
    assert REFERENCE.beer_lambert == BeerLambertSettings("standard", "prahl", ((760, 6), (850, 6)))
    assert REFERENCE.filters == (BandPassSettings(True, "standard", 0.01, 0.2, 2),)
    assert BUILT_IN_PRESETS == {"Reference": REFERENCE, "TS-inspired": TS_INSPIRED}


def test_reference_to_dict_is_the_documented_json() -> None:
    assert REFERENCE.to_dict() == REFERENCE_DICT


@pytest.mark.parametrize("preset", [REFERENCE, TS_INSPIRED], ids=lambda preset: preset.name)
def test_built_ins_round_trip(preset: Preset) -> None:
    assert Preset.from_dict(preset.to_dict()) == preset


def test_save_then_load_gives_an_equal_preset(tmp_path: Path) -> None:
    preset = Preset(
        "Mine",
        BeerLambertSettings(dpf={850: 5.5, 760: 6.2}),
        (BandPassSettings(low_hz=0.02, high_hz=0.5, order=3), BandPassSettings(enabled=False)),
        copied_from="Reference",
    )
    path = tmp_path / "mine.json"

    save_preset(preset, path)

    assert load_preset(path) == preset
    assert json.loads(path.read_text(encoding="utf-8"))["copied_from"] == "Reference"


def test_copied_from_is_left_out_when_none() -> None:
    assert "copied_from" not in REFERENCE.to_dict()


def changed(edit: Callable[[dict], None]) -> dict:
    data = copy.deepcopy(REFERENCE_DICT)
    edit(data)
    return data


def first_filter(data: dict) -> dict:
    return data["filters"][0]


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        (
            lambda d: first_filter(d).update(kind="notch"),
            "Unknown filter kind 'notch'; use one of bandpass",
        ),
        (lambda d: first_filter(d).update(method="fancy"), "Unknown Band-pass method 'fancy'"),
        (lambda d: d["beer_lambert"].update(method="fancy"), "Unknown Beer–Lambert method"),
        (lambda d: d["beer_lambert"].update(extinction="moaveni"), "Unknown extinction table"),
        (
            lambda d: first_filter(d)["params"].update(width=1),
            r"params has unknown keys \['width'\]",
        ),
        (lambda d: first_filter(d)["params"].pop("order"), "params is missing order"),
        (lambda d: d.update(colour="red"), r"A preset has unknown keys \['colour'\]"),
        (lambda d: d.pop("filters"), "A preset is missing filters"),
        (lambda d: d["beer_lambert"].pop("dpf"), "settings is missing dpf"),
        (lambda d: first_filter(d).pop("enabled"), "A filter stage is missing enabled"),
        (lambda d: first_filter(d)["params"].update(low_hz=0.3), "0 < low_hz < high_hz"),
        (lambda d: first_filter(d)["params"].update(low_hz="0.01"), "low_hz must be a number"),
        (lambda d: first_filter(d)["params"].update(order=0), "order must be a whole number"),
        (lambda d: first_filter(d)["params"].update(order=2.5), "order must be a whole number"),
        (lambda d: first_filter(d)["params"].update(order=True), "order must be a whole number"),
        (lambda d: first_filter(d).update(enabled="yes"), "'enabled' must be true or false"),
        (lambda d: d["beer_lambert"]["dpf"].update({"850": 0}), "both must be > 0"),
        (lambda d: d["beer_lambert"]["dpf"].update({"red": 6}), "'red' is not a wavelength"),
        (lambda d: d.update(name=" "), "A preset needs a name"),
        (lambda d: d.update(format="fnirs-analyses/montage"), "Expected a fnirs-analyses/preset"),
        (lambda d: d.update(version=2), "version 2 is not supported"),
    ],
)
def test_an_invalid_preset_raises(edit: Callable[[dict], None], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        Preset.from_dict(changed(edit))


def test_load_preset_names_the_file(tmp_path: Path) -> None:
    path = tmp_path / "broken.json"
    path.write_text(json.dumps(changed(lambda d: d.update(version=2))), encoding="utf-8")

    with pytest.raises(ValueError, match="broken.json: .*version 2"):
        load_preset(path)


def test_a_dpf_given_twice_raises() -> None:
    with pytest.raises(ValueError, match="760 nm is given twice"):
        BeerLambertSettings(dpf=((760, 6.0), (760.0, 5.0)))


def test_beer_lambert_settings_are_not_filter_settings() -> None:
    with pytest.raises(ValueError, match="BeerLambertSettings is not filter settings"):
        Preset("Odd", filters=(BeerLambertSettings(),))


def test_dpf_is_stored_sorted_as_floats() -> None:
    settings = BeerLambertSettings(dpf={850: 5, 760: 6})

    assert settings.dpf == ((760.0, 6.0), (850.0, 5.0))
    assert settings.dpf_by_wavelength() == {760.0: 6.0, 850.0: 5.0}


def test_unimplemented_lists_enabled_placeholder_stages() -> None:
    disabled = Preset("Off", filters=(BandPassSettings(enabled=False, method="ts"),))

    assert REFERENCE.unimplemented() == ()
    assert TS_INSPIRED.unimplemented() == ("Beer–Lambert (ts)", "Band-pass (ts)")
    assert disabled.unimplemented() == ()


def test_build_filter_gives_scipys_band_pass() -> None:
    stage = build_filter(BandPassSettings(), HB_TAP, CONTEXT)

    assert isinstance(stage, SosFilter)
    np.testing.assert_array_equal(
        stage.sos, butter(2, [0.01, 0.2], btype="bandpass", fs=4.0, output="sos")
    )
    assert stage.output_channels == HB_TAP.channels
    assert stage.output_unit == "µM"


def test_placeholder_methods_raise_when_built() -> None:
    od_tap = TapInfo(CONTEXT.channels, "OD")

    with pytest.raises(NotImplementedError, match="Band-pass method 'ts' is a placeholder"):
        build_filter(BandPassSettings(method="ts"), HB_TAP, CONTEXT)
    with pytest.raises(NotImplementedError, match="Beer–Lambert method 'ts' is a placeholder"):
        build_beer_lambert(BeerLambertSettings(method="ts"), od_tap, CONTEXT)


@pytest.mark.parametrize("kind", list(STAGES))
def test_every_stage_kind_is_complete(kind: str) -> None:
    stage_kind = STAGES[kind]
    defaults = stage_kind.settings()

    assert stage_kind.settings.kind == kind
    assert [f.name for f in fields(stage_kind.settings)][:2] == ["enabled", "method"]
    assert filter_from_dict(filter_to_dict(defaults)) == defaults
    assert stage_kind.methods["standard"] is not None
