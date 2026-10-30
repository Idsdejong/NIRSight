"""Tests for app/views/pipeline: the preset list, the stage cards, "+ Add stage", the frequency
response and the actions."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import numpy as np
import pytest

from fnirs_analyses.app.preset_files import PresetFile
from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.views.common import Status
from fnirs_analyses.app.views.pipeline import actions_view, pipeline_view
from fnirs_analyses.app.views.pipeline.draft import (
    PresetDraft,
    SetParam,
    apply_edit,
    built_in_draft,
    file_draft,
)
from fnirs_analyses.app.views.pipeline.sidebar import (
    DRAFT_KEY,
    built_in_key,
    file_key,
    sidebar_view,
    summary,
)
from fnirs_analyses.app.views.pipeline.stages import add_choices, stage_cards
from fnirs_analyses.core.baseline import FirstSeconds
from fnirs_analyses.core.recording import Recording
from fnirs_analyses.processing.preset_editing import insert_stage, set_enabled
from fnirs_analyses.processing.presets import REFERENCE, TS_INSPIRED, Preset
from fnirs_analyses.session.settings import SessionSettings
from fnirs_analyses.session.snapshot import Snapshot
from tests.fnirs_analyses import helpers

FOLDER = Path("presets")
MINE = Preset("Mine", TS_INSPIRED.stages, copied_from="TS-inspired")


@pytest.fixture(scope="module")
def recording() -> Recording:
    return helpers.as_recording(helpers.synthetic_recording())


@pytest.fixture(scope="module")
def snapshot(recording: Recording) -> Snapshot:
    return helpers.session_at(recording, 50.0, SessionSettings(None, FirstSeconds(20.0)))


def files() -> tuple[PresetFile, ...]:
    return (
        PresetFile(FOLDER / "broken.json", None, "presets/broken.json: bad JSON"),
        PresetFile(FOLDER / "mine.json", MINE, None),
    )


def with_view_preset(snapshot: Snapshot, preset: Preset) -> Snapshot:
    return dataclasses.replace(
        snapshot, settings=dataclasses.replace(snapshot.settings, view_preset=preset)
    )


# sidebar


def test_the_built_ins_and_files_are_listed_with_the_draft_selected(snapshot: Snapshot) -> None:
    view = sidebar_view(snapshot, built_in_draft(REFERENCE), files(), FOLDER)

    assert [(entry.key, entry.name, entry.detail, entry.selected) for entry in view.built_in] == [
        (built_in_key("Reference"), "Reference", "3 stages · view preset", True),
        (built_in_key("TS-inspired"), "TS-inspired", "3 stages", False),
    ]
    assert view.saved_group == "Saved · presets/*.json"
    assert [(entry.name, entry.detail) for entry in view.saved] == [
        ("broken.json", "Can't be read"),
        ("Mine", "3 stages"),
    ]
    assert view.saved[0].tooltip == "presets/broken.json: bad JSON"
    assert (view.can_rename, view.can_delete, view.can_use) == (False, False, False)
    assert view.note.endswith(
        "recomputes the whole history (50.0 s) as a live run with it would have."
    )


def test_a_files_draft_shows_its_edits_and_may_be_renamed_and_deleted(snapshot: Snapshot) -> None:
    draft = apply_edit(
        file_draft(MINE, str(FOLDER / "mine.json")), SetParam(2, "low_pass", False), set()
    )

    view = sidebar_view(snapshot, draft, files(), FOLDER)

    entry = view.saved[1]
    assert (entry.key, entry.name, entry.selected) == (file_key(FOLDER / "mine.json"), "Mine", True)
    assert entry.detail == "Copied from TS-inspired\n3 stages · unsaved edits"
    assert (view.can_rename, view.can_delete, view.can_use) == (True, True, False)


def test_an_unsaved_preset_is_listed_last_and_may_be_used_once_saved(snapshot: Snapshot) -> None:
    draft = PresetDraft(MINE)

    view = sidebar_view(snapshot, draft, files(), FOLDER)

    assert (view.saved[-1].key, view.saved[-1].detail) == (
        DRAFT_KEY,
        "Copied from TS-inspired\n3 stages · not saved",
    )
    assert sidebar_view(snapshot, file_draft(MINE, "mine.json"), (), FOLDER).can_use


def test_the_summary_counts_unchecked_methods(test_kinds: None) -> None:
    preset = insert_stage(REFERENCE, 3, "linear_detrend")

    assert summary(preset) == "4 stages · 1 unverified"
    assert summary(helpers.placeholder_preset()) == "4 stages · 1 placeholder"
    assert summary(set_enabled(preset, 3, False)) == "4 stages"


# stage cards


def test_a_card_per_stage_with_methods_status_and_params(snapshot: Snapshot) -> None:
    od, beer_lambert, moving_average = stage_cards(snapshot, built_in_draft(TS_INSPIRED))

    assert (od.title, od.flow, od.can_disable, od.can_remove) == (
        "Optical density",
        "raw intensities → OD",
        False,
        False,
    )
    assert od.method_labels == ("Standard", "TS implementation")
    assert od.methods[od.method_index] == "ts_implementation"
    assert (od.status, od.status_level) == ("verified", Status.GOOD)
    assert od.note == "The baseline is set in Session: 0.0 s to 20.0 s."
    assert beer_lambert.flow == "OD → Hb"
    assert beer_lambert.assumed and beer_lambert.params[0].label == "Scale factor"
    assert (moving_average.flow, moving_average.can_disable) == ("on Hb", True)
    assert [
        (param.label, param.kind, param.text, param.checked) for param in moving_average.params[:3]
    ] == [
        ("Low pass", "boolean", "", True),
        ("Low-pass order", "whole", "2", False),
        ("Low-pass cutoff (Hz)", "number", "0.4", False),
    ]


def test_a_card_says_where_it_may_move(snapshot: Snapshot) -> None:
    od, beer_lambert, band_pass = stage_cards(snapshot, built_in_draft(REFERENCE))

    assert (od.can_move_up, od.can_move_down) == (False, False)
    assert (beer_lambert.can_move_up, beer_lambert.can_move_down) == (False, True)
    assert (band_pass.can_move_up, band_pass.can_move_down) == (True, False)
    assert (band_pass.status, band_pass.status_level) == ("standard", None)
    assert band_pass.status_tip.startswith("Our textbook definition. Source: scipy.signal.butter")


def test_a_choice_and_a_field_problem(snapshot: Snapshot) -> None:
    draft = apply_edit(PresetDraft(REFERENCE), SetParam(2, "order", "x"), set())

    _, beer_lambert, band_pass = stage_cards(snapshot, draft)

    extinction = beer_lambert.params[0]
    assert (extinction.kind, extinction.choices[extinction.choice_index]) == ("choice", "prahl")
    assert beer_lambert.params[1].text == "760: 6, 850: 6"
    order = band_pass.params[2]
    assert (order.text, order.problem) == ("x", "Use a whole number, e.g. 2")


def test_the_layout_changes_with_the_method_only(snapshot: Snapshot) -> None:
    (*_, before) = stage_cards(snapshot, PresetDraft(REFERENCE))
    (*_, edited) = stage_cards(
        snapshot, apply_edit(PresetDraft(REFERENCE), SetParam(2, "order", "3"), set())
    )

    assert edited.layout == before.layout and edited != before


def test_every_filter_kind_may_be_added() -> None:
    assert [choice.label for choice in add_choices(PresetDraft(REFERENCE))] == [
        "Butterworth",
        "Moving average",
        "Exponential moving average",
        "Linear detrend",
    ]


# frequency response


def test_the_response_shows_each_filter_and_the_chain_against_the_view_preset(
    snapshot: Snapshot,
) -> None:
    draft = PresetDraft(insert_stage(TS_INSPIRED, 3, "linear_detrend"))

    view = pipeline_view(snapshot, draft, (), FOLDER).response

    labels = [curve.label for curve in view.plot.curves]
    assert labels == [
        "3. Moving average",
        "This preset",
        "View preset Reference, all stages (dashed)",
    ]
    assert view.notes == ("4. Linear detrend: no frequency response: it changes with every sample",)
    chain = view.plot.curves[1]
    np.testing.assert_array_equal(chain.y, view.plot.curves[0].y)
    assert (chain.color, chain.width_px) == (TOKENS.text, 3.0)
    assert view.plot.curves[2].dashed and view.plot.log_x
    assert view.plot.x_range == (0.001, 2.0)
    assert view.context == "input at 4.00 Hz"
    assert [item.text for item in view.chain_legend] == [
        "This preset, all stages",
        "View preset Reference, all stages (dashed)",
    ]
    assert [item.text for item in view.legend] == ["3. Moving average"]


def test_the_response_is_cached_and_names_the_processing_rate(snapshot: Snapshot) -> None:
    draft = built_in_draft(REFERENCE)
    faster = dataclasses.replace(
        snapshot,
        settings=dataclasses.replace(snapshot.settings, processing_sample_rate_hz=8.0),
    )

    first = pipeline_view(snapshot, draft, (), FOLDER).response

    assert pipeline_view(snapshot, draft, (), FOLDER).response is first
    assert [curve.label for curve in first.plot.curves] == ["3. Butterworth", "This preset"]
    assert pipeline_view(faster, draft, (), FOLDER).response.context == (
        "input at 4.00 Hz · per-sample filters at 8 Hz"
    )


# actions


def test_a_built_in_in_use_can_only_be_saved_as(snapshot: Snapshot) -> None:
    view = actions_view(snapshot, built_in_draft(REFERENCE))

    assert (view.state.label, view.state.value) == ("Built in", "the view preset")
    assert (view.can_revert, view.can_save, view.can_apply) == (False, False, False)
    assert view.apply_tip == "This is the view preset"


def test_an_edited_file_may_be_reverted_saved_and_applied(snapshot: Snapshot) -> None:
    draft = apply_edit(file_draft(MINE, "mine.json"), SetParam(2, "low_pass_order", "x"), set())
    draft = apply_edit(draft, SetParam(2, "low_pass", False), set())

    view = actions_view(snapshot, draft)

    assert (view.state.status, view.state.label) == (Status.WARNING, "1 field not used")
    assert view.state.value == "Unsaved changes · not applied"
    assert (view.can_revert, view.can_save, view.can_apply) == (True, True, True)


def test_a_new_preset_has_nothing_to_revert(snapshot: Snapshot) -> None:
    view = actions_view(with_view_preset(snapshot, MINE), PresetDraft(MINE))

    assert (view.state.label, view.state.value) == ("Not saved", "the view preset")
    assert (view.can_revert, view.can_save, view.can_apply) == (False, False, False)


def test_a_placeholder_cant_be_applied(snapshot: Snapshot, placeholder_preset: Preset) -> None:
    view = actions_view(snapshot, PresetDraft(placeholder_preset))

    assert not view.can_apply
    assert view.apply_tip == "Can't apply: Test placeholder (placeholder) not written yet"


def test_the_whole_view(snapshot: Snapshot) -> None:
    view = pipeline_view(
        snapshot, built_in_draft(TS_INSPIRED), files(), FOLDER, ("Not saved", "disk full")
    )

    assert (view.title, view.context) == (
        "TS-inspired",
        "stages run top to bottom · each stage picks a method",
    )
    assert len(view.cards) == 3 and len(view.add) == 4
    assert (view.error.status, view.error.label, view.error.value) == (
        Status.BAD,
        "Not saved",
        "disk full",
    )
