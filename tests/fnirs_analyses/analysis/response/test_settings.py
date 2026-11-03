"""Tests for analysis/response/settings.py: validation, the default page and the round trip."""

from __future__ import annotations

import pytest

from fnirs_analyses.analysis.response.settings import ContrastPage, ResponseSettings


def test_settings_round_trip_through_a_dict() -> None:
    settings = ResponseSettings(
        pages=(ContrastPage((("3", 1), ("4", -1))), ContrastPage((("5", 1),))),
        linear=False,
        high_pass_cutoff_hz=0.01,
        refit_seconds=2.5,
    )

    assert ResponseSettings.from_dict(settings.to_dict()) == settings


def test_without_pages_every_condition_is_at_plus_one() -> None:
    (page,) = ResponseSettings().page_weights(("3", "4"))

    assert page.weight("3") == page.weight("4") == 1
    assert page.weight("5") == 0


def test_a_contrast_change_keeps_the_model() -> None:
    settings = ResponseSettings()

    assert settings.same_model(ResponseSettings(pages=(ContrastPage((("3", -1),)),)))
    assert not settings.same_model(ResponseSettings(serial_correlation=False))


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"pages": None}, "must be a list"),
        ({"linear": 1}, "true or false"),
        ({"refit_seconds": 0}, "must be > 0"),
        ({"pages": [{"3": 2}]}, "use \\+1 or −1"),
    ],
)
def test_invalid_settings_are_refused(change: dict, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        ResponseSettings.from_dict({**ResponseSettings().to_dict(), **change})


def test_a_missing_key_is_refused() -> None:
    with pytest.raises(ValueError, match="missing"):
        ResponseSettings.from_dict({"pages": []})
