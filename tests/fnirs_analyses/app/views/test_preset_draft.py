"""Tests for app/views/pipeline/draft.py: the edits, the name of an edited built-in, field
problems and the parameter text."""

from __future__ import annotations

import pytest

from fnirs_analyses.app.views.pipeline.draft import (
    AddStage,
    FieldProblem,
    MoveStage,
    PresetDraft,
    RemoveStage,
    SetEnabled,
    SetMethod,
    SetParam,
    apply_edit,
    format_param,
    parse_param,
)
from fnirs_analyses.processing.beer_lambert import BeerLambertParams
from fnirs_analyses.processing.filters import BandPassParams
from fnirs_analyses.processing.params import param_specs
from fnirs_analyses.processing.presets import REFERENCE, TS_INSPIRED, Preset

SPECS = {spec.name: spec for spec in param_specs(BandPassParams)}
DPF = param_specs(BeerLambertParams)[1]


def test_editing_a_built_in_names_it_edited_once() -> None:
    edited = apply_edit(PresetDraft(TS_INSPIRED), AddStage("linear_detrend"))
    again = apply_edit(edited, SetEnabled(3, False))

    assert edited.preset.name == "TS-inspired (edited)"
    assert edited.preset.stages[-1].kind == "linear_detrend"
    assert again.preset.name == "TS-inspired (edited)"


def test_a_preset_that_isnt_built_in_keeps_its_name() -> None:
    mine = Preset("Mine", REFERENCE.stages)

    assert apply_edit(PresetDraft(mine), SetEnabled(2, False)).preset.name == "Mine"


@pytest.mark.parametrize(
    ("edit", "kinds"),
    [
        (RemoveStage(2), ["optical_density", "beer_lambert"]),
        (MoveStage(2, 1), ["optical_density", "butterworth", "beer_lambert"]),
        (
            AddStage("moving_average"),
            ["optical_density", "beer_lambert", "butterworth", "moving_average"],
        ),
    ],
)
def test_structural_edits(edit: object, kinds: list[str]) -> None:
    edited = apply_edit(PresetDraft(REFERENCE), edit)

    assert [stage.kind for stage in edited.preset.stages] == kinds


def test_an_edit_the_preset_cant_take_raises() -> None:
    with pytest.raises(ValueError, match="can't be removed"):
        apply_edit(PresetDraft(REFERENCE), RemoveStage(0))
    with pytest.raises(ValueError, match="has no parameter 'cutoff'"):
        apply_edit(PresetDraft(REFERENCE), SetParam(2, "cutoff", "1"))


def test_a_method_change_keeps_or_resets_the_params() -> None:
    edited = apply_edit(PresetDraft(REFERENCE), SetMethod(2, "dspfilters"))

    assert edited.preset.stages[2].method == "dspfilters"


def test_a_parameter_typed_wrong_is_a_problem_and_keeps_the_value() -> None:
    draft = PresetDraft(REFERENCE)

    wrong = apply_edit(draft, SetParam(2, "high_hz", "0.001"))
    text = apply_edit(wrong, SetParam(2, "order", "two"))
    fixed = apply_edit(text, SetParam(2, "high_hz", "0.3"))

    assert wrong.preset == REFERENCE
    assert wrong.problems == (
        FieldProblem(
            2, "high_hz", "0.001", "A band-pass needs 0 < low_hz < high_hz; got 0.01 and 0.001 Hz"
        ),
    )
    assert [problem.name for problem in text.problems] == ["high_hz", "order"]
    assert text.problems[1].problem == "Use a whole number, e.g. 2"
    assert fixed.preset.stages[2].params.high_hz == 0.3
    assert [problem.name for problem in fixed.problems] == ["order"]


def test_structural_edits_drop_the_problems() -> None:
    wrong = apply_edit(PresetDraft(REFERENCE), SetParam(2, "order", "x"))

    assert apply_edit(wrong, AddStage("moving_average")).problems == ()
    assert apply_edit(wrong, SetMethod(2, "dspfilters")).problems == ()
    assert apply_edit(wrong, SetEnabled(2, False)).problems == wrong.problems


@pytest.mark.parametrize(
    ("spec", "text", "value"),
    [
        (SPECS["low_hz"], " 0.25 ", 0.25),
        (SPECS["order"], "3", 3),
        (DPF, "760: 6, 850: 5.5", ((760.0, 6.0), (850.0, 5.5))),
    ],
)
def test_parameter_text_reads_back(spec, text: str, value: object) -> None:
    assert parse_param(spec, text) == value


@pytest.mark.parametrize(
    ("spec", "text", "message"),
    [
        (SPECS["low_hz"], "fast", "Use a number"),
        (SPECS["low_hz"], "nan", "Use a number"),
        (SPECS["order"], "2.5", "Use a whole number"),
        (DPF, "760 6", "Use wavelength: value pairs"),
    ],
)
def test_bad_parameter_text_says_how_to_write_it(spec, text: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_param(spec, text)


def test_parameters_format_as_typed() -> None:
    assert format_param(SPECS["low_hz"], 0.01) == "0.01"
    assert format_param(SPECS["order"], 2) == "2"
    assert format_param(DPF, ((760.0, 6.0), (850.0, 6.0))) == "760: 6, 850: 6"
