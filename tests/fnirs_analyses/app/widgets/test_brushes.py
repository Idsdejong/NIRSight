"""Shared gradient brushes retain normalized stops, alpha and shape-relative coordinates."""

from __future__ import annotations

import pytest
from PySide6.QtGui import QGradient

from fnirs_analyses.app.theme import TOKENS
from fnirs_analyses.app.widgets.brushes import gradient_brush

pytestmark = pytest.mark.qt


def test_gradient_brush_preserves_transparency_and_scales_to_the_shape() -> None:
    brush = gradient_brush(TOKENS.pair_gradient)
    gradient = brush.gradient()

    assert gradient.coordinateMode() == QGradient.CoordinateMode.ObjectBoundingMode
    stops = gradient.stops()
    assert [position for position, _ in stops] == [position for position, _ in TOKENS.pair_gradient]
    assert stops[0][1].alpha() == 18
    assert stops[-1][1].alpha() == 0
