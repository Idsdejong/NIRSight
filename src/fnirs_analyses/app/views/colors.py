"""Class colors: a rest class is neutral, the others take the data color slots in class order."""

from __future__ import annotations

from collections.abc import Sequence

from fnirs_analyses.app.theme import DATA_COLORS, NEUTRAL_CLASS
from fnirs_analyses.core.events import MarkerMap, Role
from fnirs_analyses.session.snapshot import Classes


def class_colors(classes: Classes, marker_map: MarkerMap) -> tuple[str, ...]:
    """Return a color per class: ``NEUTRAL_CLASS`` for a class whose labels are all names of
    rest-role values in ``marker_map``; the others take ``DATA_COLORS`` slots in class order."""
    rest = {marker_map.name(value) for value in marker_map.values_with_role(Role.REST)}
    colors = []
    slot = 0
    for _, labels in classes.classes:
        if set(labels) <= rest:
            colors.append(NEUTRAL_CLASS)
        else:
            colors.append(DATA_COLORS[slot % len(DATA_COLORS)])
            slot += 1
    return tuple(colors)


def differs_color(colors: Sequence[str]) -> str:
    """Return the first data color no class uses, for "differs from expected"."""
    return next((color for color in DATA_COLORS if color not in colors), DATA_COLORS[-1])
