"""Tests for app/views/pipeline/draft.py: drafts of built-ins, files and new presets, the edits,
field problems and the parameter text."""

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
    built_in_draft,
    file_draft,
    format_param,
    new_draft,
    parse_param,
    unique_name,
)
from fnirs_analyses.processing.beer_lambert import BeerLambertParams
from fnirs_analyses.processing.filters import BandPassParams
from fnirs_analyses.processing.params import param_specs
from fnirs_analyses.processing.presets import REFERENCE, TS_INSPIRED

TAKEN = {"Reference", "TS-inspired"}
SPECS = {spec.name: spec for spec in param_specs(BandPassParams)}
DPF = param_specs(BeerLambertParams)[1]


def test_a_built_in_is_saved_and_read_only() -> None:
    draft = built_in_draft(TS_INSPIRED)

    assert (draft.built_in, draft.unsaved, draft.path) == (True, False, "")


def test_a_files_draft_is_unsaved_once_edited() -> None:
    draft = file_draft(REFERENCE, "presets/r.json")

    edited = apply_edit(draft, SetEnabled(2, False), TAKEN)

    assert not draft.unsaved and edited.unsaved
    assert (edited.path, edited.saved) == ("presets/r.json", REFERENCE)


def test_a_new_preset_converts_only_and_isnt_saved() -> None:
    draft = new_draft({"New preset"})

    assert draft.preset.name == "New preset 2"
    assert [stage.kind for stage in draft.preset.stages] == ["optical_density", "beer_lambert"]
    assert draft.unsaved and draft.saved is None


def test_unique_names_count_up() -> None:
    assert unique_name("Mine", ()) == "Mine"
    assert unique_name("Mine", {"Mine", "Mine 2"}) == "Mine 3"


def test_editing_a_built_in_makes_an_unsaved_copy() -> None:
    edited = apply_edit(
        built_in_draft(TS_INSPIRED), AddStage("linear_detrend"), {*TAKEN, "TS-inspired copy"}
    )

    assert edited.preset.name == "TS-inspired copy 2"
    assert edited.preset.copied_from == "TS-inspired"
    assert (edited.built_in, edited.path, edited.saved, edited.unsaved) == (False, "", None, True)
    assert edited.preset.stages[-1].kind == "linear_detrend"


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
    edited = apply_edit(PresetDraft(REFERENCE), edit, TAKEN)

    assert [stage.kind for stage in edited.preset.stages] == kinds


def test_an_edit_the_preset_cant_take_raises() -> None:
    with pytest.raises(ValueError, match="can't be removed"):
        apply_edit(PresetDraft(REFERENCE), RemoveStage(0), TAKEN)
    with pytest.raises(ValueError, match="has no parameter 'cutoff'"):
        apply_edit(PresetDraft(REFERENCE), SetParam(2, "cutoff", "1"), TAKEN)


def test_a_method_change_keeps_or_resets_the_params() -> None:
    edited = apply_edit(PresetDraft(REFERENCE), SetMethod(2, "dspfilters"), TAKEN)

    assert edited.preset.stages[2].method == "dspfilters"


def test_a_parameter_typed_wrong_is_a_problem_and_keeps_the_value() -> None:
    draft = PresetDraft(REFERENCE)

    wrong = apply_edit(draft, SetParam(2, "high_hz", "0.001"), TAKEN)
    text = apply_edit(wrong, SetParam(2, "order", "two"), TAKEN)
    fixed = apply_edit(text, SetParam(2, "high_hz", "0.3"), TAKEN)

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
    wrong = apply_edit(PresetDraft(REFERENCE), SetParam(2, "order", "x"), TAKEN)

    assert apply_edit(wrong, AddStage("moving_average"), TAKEN).problems == ()
    assert apply_edit(wrong, SetMethod(2, "dspfilters"), TAKEN).problems == ()
    assert apply_edit(wrong, SetEnabled(2, False), TAKEN).problems == wrong.problems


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
