"""The Response conditions table: shown conditions, weights cycling +, −, off, and the pages."""

from __future__ import annotations

from dataclasses import replace

from fnirs_analyses.analysis.response.settings import ContrastPage, ResponseSettings
from fnirs_analyses.app.views.response.choice import ResponseChoice
from fnirs_analyses.app.views.response.conditions import (
    NO_CONDITIONS,
    added_page,
    conditions_view,
    cycled,
    removed_page,
    shown_conditions,
)
from fnirs_analyses.core.events import Marker, MarkerEntry, MarkerMap, Role

MAP = MarkerMap(
    (
        MarkerEntry("1", "baseline", Role.BASELINE),
        MarkerEntry("2", "rest", Role.REST),
        MarkerEntry("3", "thumb", Role.TASK),
        MarkerEntry("4", "index", Role.TASK),
    )
)
MARKERS = (Marker(0.0, "1"), Marker(20.0, "3"), Marker(40.0, "9"))
TASKS = ("3", "4", "9")


def test_the_default_page_has_every_condition_at_plus_and_rest_has_no_weight() -> None:
    view = conditions_view(MAP, MARKERS, ResponseSettings(), ResponseChoice())

    assert [(row.value, row.label, row.shown, row.weight) for row in view.rows] == [
        ("3", "3 · thumb", True, 1),
        ("4", "4 · index", True, 1),
        ("9", "9", True, 1),
        ("2", "2 · rest", False, None),
    ]
    assert (view.page_text, view.note) == ("Page 1 of 1", "")


def test_a_click_cycles_plus_minus_off_and_writes_out_the_page() -> None:
    once = cycled(ResponseSettings(), TASKS, 0, "4")
    twice = cycled(once, TASKS, 0, "4")
    thrice = cycled(twice, TASKS, 0, "4")

    assert once.pages == (ContrastPage((("3", 1), ("4", -1), ("9", 1))),)
    assert twice.pages == (ContrastPage((("3", 1), ("9", 1))),)
    assert thrice.pages == (ContrastPage((("3", 1), ("4", 1), ("9", 1))),)


def test_pages_are_added_and_removed_but_one_stays() -> None:
    two = added_page(cycled(ResponseSettings(), TASKS, 0, "3"), TASKS)

    assert len(two.pages) == 2 and two.pages[1].weight("3") == 1
    assert removed_page(two, TASKS, 0).pages == (two.pages[1],)
    one = removed_page(two, TASKS, 1)
    assert removed_page(one, TASKS, 0) == one


def test_the_page_shown_is_clamped_and_its_weights_shown() -> None:
    settings = added_page(cycled(ResponseSettings(), TASKS, 0, "3"), TASKS)

    first = conditions_view(MAP, MARKERS, settings, ResponseChoice(page=0))
    beyond = conditions_view(MAP, MARKERS, settings, ResponseChoice(page=5))

    assert first.rows[0].weight == -1
    assert (beyond.page, beyond.rows[0].weight, beyond.page_text) == (1, 1, "Page 2 of 2")


def test_hidden_conditions_and_shown_rest_choose_the_averages() -> None:
    choice = ResponseChoice(hidden=frozenset({"4"}), shown_rest=frozenset({"2"}))

    assert shown_conditions(MAP, MARKERS, choice) == ("3", "9", "2")
    view = conditions_view(MAP, MARKERS, ResponseSettings(), choice)
    assert [row.shown for row in view.rows] == [True, False, True, True]


def test_without_conditions_the_table_says_how_to_get_one() -> None:
    no_tasks = replace(MAP, entries=MAP.entries[:2])

    view = conditions_view(no_tasks, (Marker(0.0, "1"),), ResponseSettings(), ResponseChoice())

    assert view.note == NO_CONDITIONS
    assert [row.value for row in view.rows] == ["2"]
