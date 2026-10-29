"""Tests for app/theme.py: the stylesheet uses the color tokens; the data colors are distinct;
the time hues cycle; colors mix."""

from __future__ import annotations

import dataclasses
import re
from typing import TYPE_CHECKING

import pytest

from fnirs_analyses.app.theme import (
    CHANNEL_COLORS,
    DATA_COLORS,
    NEUTRAL_CLASS,
    PAINTED_COLORS,
    TOKENS,
    Tokens,
    mix,
    qss_gradient,
    stylesheet,
    time_color,
)

if TYPE_CHECKING:
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QColor, QImage
    from PySide6.QtWidgets import QApplication, QWidget
    from pytestqt.qtbot import QtBot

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


def test_channel_colors_contrast_with_both_plot_surfaces() -> None:
    def luminance(color: str) -> float:
        rgb = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb]
        return sum(v * weight for v, weight in zip(linear, (0.2126, 0.7152, 0.0722)))

    assert len(set(CHANNEL_COLORS)) == 8
    for color in CHANNEL_COLORS:
        assert HEX.fullmatch(color)
        for background in (TOKENS.bg_card, TOKENS.plot_band):
            assert (luminance(color) + 0.05) / (luminance(background) + 0.05) > 4.5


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


@pytest.mark.parametrize("name", ("header_gradient", "active_gradient"))
def test_stylesheet_uses_custom_gradient_stops(name: str) -> None:
    stops = ((0.0, "#010203"), (0.4, "#040506"), (1.0, "#070809"))
    tokens = dataclasses.replace(TOKENS, **{name: stops})

    assert qss_gradient(stops) in stylesheet(tokens)
    assert "stop:0.4 #040506" in qss_gradient(stops)


def _active_control(qtbot: QtBot, app: QApplication, kind: str) -> tuple[QWidget, QWidget, QRect]:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QTabWidget, QWidget

    from fnirs_analyses.app.widgets.outlined import PushButton, TabBar, ToolButton
    from fnirs_analyses.app.widgets.segmented import Segmented

    if kind == "tab":
        host = QTabWidget()
        host.setTabBar(TabBar())
        host.addTab(QWidget(), "Signals")
        host.addTab(QWidget(), "Quality")
        host.resize(400, 120)
        target = host.tabBar()
    elif kind == "segment":
        host = Segmented(("First", "Second"))
        host.set_selected(1)
        host.resize(240, 40)
        target = host.button(1)
    else:
        target = ToolButton() if kind == "emphasis" else PushButton()
        target.setText("Action")
        target.setProperty(kind, True)
        target.setFixedSize(220, 36)
        host = target
    target.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    qtbot.addWidget(host)
    host.show()
    app.processEvents()
    target.clearFocus()
    app.processEvents()
    rect = target.tabRect(0).adjusted(3, 4, -3, -4) if kind == "tab" else target.rect()
    return host, target, rect


def _pixel(image: QImage, x: float, y: float) -> QColor:
    ratio = image.devicePixelRatio()
    return image.pixelColor(round(x * ratio), round(y * ratio))


@pytest.mark.qt
@pytest.mark.parametrize("kind", ("tab", "segment", "emphasis", "primary"))
def test_active_outline_has_dark_interior_and_disabled_state(
    qtbot: QtBot, themed: QApplication, kind: str
) -> None:
    host, target, rect = _active_control(qtbot, themed, kind)
    size, hint = target.size(), target.sizeHint()
    image = target.grab().toImage()
    # Sample the straight top edge, away from the antialiased pill corners.
    left_x, right_x = rect.x() + rect.width() * 0.35, rect.x() + rect.width() * 0.65
    left = _pixel(image, left_x, rect.y())
    right = _pixel(image, right_x, rect.y())

    assert left.blue() > left.red() + 15
    assert right.red() > right.blue() + 15
    corner = _pixel(image, rect.x(), rect.y())
    assert max(corner.red(), corner.green(), corner.blue()) < 85
    interior = _pixel(image, rect.center().x(), rect.bottom() - 5)
    assert max(interior.red(), interior.green(), interior.blue()) < 85

    target.setEnabled(False)
    themed.processEvents()
    image = target.grab().toImage()
    for x in (left_x, right_x):
        border = _pixel(image, x, rect.y())
        assert max(border.red(), border.green(), border.blue()) < 110
    assert target.size() == size and target.sizeHint() == hint


@pytest.mark.qt
@pytest.mark.parametrize("kind", ("tab", "segment", "emphasis", "primary"))
def test_keyboard_focus_keeps_control_geometry(
    qtbot: QtBot, themed: QApplication, kind: str
) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor

    host, target, rect = _active_control(qtbot, themed, kind)
    size, hint = target.size(), target.sizeHint()
    target.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    target.setFocus()
    themed.processEvents()

    assert target.hasFocus()
    color = _pixel(target.grab().toImage(), rect.center().x(), rect.y())
    expected = QColor(TOKENS.focus)
    assert max(abs(a - b) for a, b in zip(color.getRgb()[:3], expected.getRgb()[:3])) < 8
    assert target.size() == size and target.sizeHint() == hint


@pytest.mark.qt
def test_disabled_checkbox_still_shows_its_checked_state(
    qtbot: QtBot, themed: QApplication
) -> None:
    from PySide6.QtWidgets import QCheckBox

    checkbox = QCheckBox()
    checkbox.setFixedSize(20, 36)
    checkbox.setEnabled(False)
    qtbot.addWidget(checkbox)
    checkbox.show()
    themed.processEvents()
    unchecked = _pixel(checkbox.grab().toImage(), 8, 18)

    checkbox.setChecked(True)
    checked = _pixel(checkbox.grab().toImage(), 8, 18)

    assert checked.lightness() > unchecked.lightness() + 50


@pytest.mark.qt
def test_tab_outline_gradient_uses_the_whole_tab_bounds(qtbot: QtBot, themed: QApplication) -> None:
    from PySide6.QtGui import QColor

    host, target, rect = _active_control(qtbot, themed, "tab")
    image = target.grab().toImage()
    # Just beyond the corner, the colour must already have progressed along the
    # whole tab's gradient; it must not restart at the beginning of the top edge.
    x = rect.x() + TOKENS.tab_radius + 3
    fraction = (x - rect.x()) / (rect.width() - 1)
    (start, first), (end, second) = TOKENS.outline_gradient[:2]
    expected = QColor(mix(first, second, (fraction - start) / (end - start)))
    actual = _pixel(image, x, rect.y())

    assert max(abs(a - b) for a, b in zip(actual.getRgb()[:3], expected.getRgb()[:3])) <= 6
