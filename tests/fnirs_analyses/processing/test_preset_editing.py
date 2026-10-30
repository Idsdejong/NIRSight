"""Tests for processing/preset_editing.py: insert, remove, move, enable, method and parameter
edits, the insertable kinds, renaming and copying."""

from __future__ import annotations

import pytest

from fnirs_analyses.processing.butterworth_dspfilters import ButterworthParams
from fnirs_analyses.processing.filters import BandPassParams
from fnirs_analyses.processing.moving_average import MovingAverageParams
from fnirs_analyses.processing.preset_editing import (
    can_move,
    copy_preset,
    domain_at,
    insert_stage,
    insertable_kinds,
    move_stage,
    remove_stage,
    rename_preset,
    set_enabled,
    set_method,
    set_param,
)
from fnirs_analyses.processing.presets import REFERENCE, TS_INSPIRED, StageSettings

FILTER_KINDS = (
    "butterworth",
    "moving_average",
    "exponential_moving_average",
    "linear_detrend",
)


def kinds(preset) -> list[tuple[str, str, bool]]:
    return [(stage.kind, stage.method, stage.enabled) for stage in preset.stages]


@pytest.mark.parametrize(("index", "domain"), [(0, "raw"), (1, "od"), (2, "hb"), (3, "hb")])
def test_the_domain_follows_the_conversions(index: int, domain: str) -> None:
    assert domain_at(REFERENCE, index) == domain


def test_every_filter_kind_may_go_anywhere_but_conversions_never() -> None:
    for index in range(len(REFERENCE.stages) + 1):
        assert insertable_kinds(REFERENCE, index) == FILTER_KINDS


def test_a_position_outside_the_preset_raises() -> None:
    with pytest.raises(ValueError, match="has no position 5; it has 4"):
        domain_at(REFERENCE, 4)


def test_insert_adds_an_enabled_stage_with_the_methods_defaults() -> None:
    edited = insert_stage(REFERENCE, 2, "moving_average")

    assert kinds(edited)[2] == ("moving_average", "standard", True)
    assert edited.stages[2].params == MovingAverageParams()
    assert edited.stages[3] == REFERENCE.stages[2]
    assert edited.name == REFERENCE.name and len(REFERENCE.stages) == 3


def test_insert_takes_a_method() -> None:
    edited = insert_stage(REFERENCE, 3, "butterworth", "dspfilters")

    assert kinds(edited)[3] == ("butterworth", "dspfilters", True)


def test_a_conversion_cant_be_inserted() -> None:
    with pytest.raises(ValueError, match="Beer–Lambert can't be inserted at position 3"):
        insert_stage(REFERENCE, 2, "beer_lambert")


def test_remove_drops_a_filter() -> None:
    assert kinds(remove_stage(TS_INSPIRED, 2)) == kinds(TS_INSPIRED)[:2]


@pytest.mark.parametrize(("index", "label"), [(0, "Optical density"), (1, "Beer–Lambert")])
def test_a_conversion_cant_be_removed(index: int, label: str) -> None:
    with pytest.raises(ValueError, match=f"{label} can't be removed"):
        remove_stage(REFERENCE, index)


def test_a_missing_stage_raises() -> None:
    with pytest.raises(ValueError, match="has no stage 4; it has 3"):
        remove_stage(REFERENCE, 3)


def test_move_keeps_the_others_in_order() -> None:
    preset = insert_stage(REFERENCE, 3, "moving_average")

    moved = move_stage(preset, 3, 2)

    assert [stage.kind for stage in moved.stages] == [
        "optical_density",
        "beer_lambert",
        "moving_average",
        "butterworth",
    ]


def test_a_filter_may_move_before_the_conversions() -> None:
    moved = move_stage(REFERENCE, 2, 0)

    assert [stage.kind for stage in moved.stages] == [
        "butterworth",
        "optical_density",
        "beer_lambert",
    ]
    assert can_move(REFERENCE, 2, 0)


def test_a_conversion_cant_pass_the_other() -> None:
    assert not can_move(REFERENCE, 1, 0)
    assert not can_move(REFERENCE, 0, 1)
    assert can_move(REFERENCE, 1, 2)  # the band-pass then filters OD
    with pytest.raises(ValueError, match="can't take raw data"):
        move_stage(REFERENCE, 1, 0)


def test_a_move_outside_the_preset_is_not_possible() -> None:
    assert not can_move(REFERENCE, 2, 3)


def test_set_enabled_turns_a_filter_off_and_on() -> None:
    off = set_enabled(REFERENCE, 2, False)

    assert kinds(off)[2] == ("butterworth", "standard", False)
    assert set_enabled(off, 2, True) == REFERENCE


def test_a_conversion_cant_be_turned_off() -> None:
    with pytest.raises(ValueError, match="can't be turned off"):
        set_enabled(REFERENCE, 0, False)


def test_a_new_method_with_other_params_gets_its_defaults() -> None:
    edited = set_method(REFERENCE, 2, "ts_implementation")

    assert edited.stages[2] == StageSettings("butterworth", "ts_implementation")
    assert edited.stages[2].params == ButterworthParams()


def test_a_new_method_with_the_same_params_keeps_them() -> None:
    preset = set_param(set_method(REFERENCE, 2, "ts_implementation"), 2, "low_pass", True)

    edited = set_method(preset, 2, "dspfilters")

    assert edited.stages[2].method == "dspfilters"
    assert edited.stages[2].params == ButterworthParams(low_pass=True)


def test_an_unknown_method_raises() -> None:
    with pytest.raises(ValueError, match="Unknown Butterworth method 'ts'"):
        set_method(REFERENCE, 2, "ts")


def test_set_param_checks_the_value() -> None:
    edited = set_param(REFERENCE, 2, "high_hz", 0.3)

    assert edited.stages[2].params == BandPassParams(0.01, 0.3, 2)
    with pytest.raises(ValueError, match="0 < low_hz < high_hz"):
        set_param(REFERENCE, 2, "high_hz", 0.001)
    with pytest.raises(ValueError, match="has no parameter 'cutoff'"):
        set_param(REFERENCE, 2, "cutoff", 0.3)


def test_set_param_keeps_the_stage_disabled() -> None:
    edited = set_param(set_enabled(REFERENCE, 2, False), 2, "order", 3)

    assert kinds(edited)[2] == ("butterworth", "standard", False)
    assert edited.stages[2].params.order == 3


def test_rename_and_copy() -> None:
    assert rename_preset(REFERENCE, "  Mine ").name == "Mine"
    with pytest.raises(ValueError, match="needs a name"):
        rename_preset(REFERENCE, " ")

    copy = copy_preset(TS_INSPIRED, "TS-inspired copy")

    assert (copy.name, copy.copied_from, copy.stages) == (
        "TS-inspired copy",
        "TS-inspired",
        TS_INSPIRED.stages,
    )
