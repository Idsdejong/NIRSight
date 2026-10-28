"""Tests for app/theme.py: the stylesheet uses the color tokens; the data colors are distinct;
the time hues cycle; colors mix."""

from __future__ import annotations

import dataclasses
import re

import pytest

from fnirs_analyses.app.theme import (
    DATA_COLORS,
    NEUTRAL_CLASS,
    PAINTED_COLORS,
    TOKENS,
    Tokens,
    mix,
    stylesheet,
    time_color,
)

HEX = re.compile(r"#[0-9a-f]{6}")
COLOR_TOKENS = [
    field.name for field in dataclasses.fields(Tokens) if HEX.fullmatch(str(field.default))
]


@pytest.mark.parametrize("name", [name for name in COLOR_TOKENS if name not in PAINTED_COLORS])
def test_the_stylesheet_uses_each_color_token(name: str) -> None:
    tokens = dataclasses.replace(TOKENS, **{name: "#010203"})

    assert "#010203" in stylesheet(tokens)


def test_the_painted_colors_are_color_tokens() -> None:
    assert PAINTED_COLORS <= set(COLOR_TOKENS)


def test_the_data_colors_are_eight_distinct_colors() -> None:
    assert len(set(DATA_COLORS)) == 8
    assert all(HEX.fullmatch(color) for color in DATA_COLORS)
    assert NEUTRAL_CLASS not in DATA_COLORS


def test_the_stylesheet_uses_the_control_height() -> None:
    tokens = dataclasses.replace(TOKENS, control_height=40)

    assert "min-height: 38px" in stylesheet(tokens)


def test_the_time_color_is_cyclic() -> None:
    assert time_color(0.0) == time_color(120.0) == time_color(-120.0)
    assert time_color(37.5) == time_color(157.5)
    assert time_color(10.0, period_seconds=60.0) == time_color(70.0, period_seconds=60.0)


def test_each_second_of_a_cycle_has_its_own_color() -> None:
    colors = [time_color(float(second)) for second in range(120)]

    assert len(set(colors)) == 120
    assert all(HEX.fullmatch(color) for color in colors)
    assert not set(colors) & {*DATA_COLORS, NEUTRAL_CLASS}


def test_mix_goes_from_one_color_to_the_other() -> None:
    assert mix("#000000", "#ffffff", 0.0) == "#000000"
    assert mix("#000000", "#ffffff", 1.0) == "#ffffff"
    assert mix("#102030", "#304050", 0.5) == "#203040"
    assert mix("#000000", "#ffffff", 1.5) == "#ffffff"
    assert mix("#000000", "#ffffff", -1.0) == "#000000"
