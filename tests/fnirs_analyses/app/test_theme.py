"""Tests for app/theme.py: the stylesheet uses the color tokens; the data colors are distinct."""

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
    stylesheet,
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
