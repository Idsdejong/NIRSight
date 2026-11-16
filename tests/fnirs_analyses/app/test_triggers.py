"""Tests for app/triggers.py: the app's one trigger stream keeps an outlet of the same name,
reopens under another and says why an open failed."""

from __future__ import annotations

from fnirs_analyses.app.triggers import Triggers


class FakeOutlet:
    def __init__(self, name: str) -> None:
        if name == "taken":
            raise OSError("address in use")
        self.name = name
        self.closed = False

    def close(self) -> None:
        self.closed = True


def test_the_same_name_keeps_the_outlet_and_another_reopens() -> None:
    triggers = Triggers(FakeOutlet)

    first = triggers.open("Trigger")
    assert triggers.open(" Trigger ") is first and not first.closed
    second = triggers.open("Other")

    assert first.closed and triggers.outlet is second and second.name == "Other"
    triggers.close()
    assert second.closed and triggers.outlet is None


def test_a_failed_open_says_why_until_one_succeeds() -> None:
    triggers = Triggers(FakeOutlet)
    first = triggers.open("Trigger")

    assert triggers.open("taken") is None
    assert first.closed and triggers.outlet is None
    assert triggers.error == "Could not open the trigger stream taken: address in use"
    assert triggers.open("Trigger") is not None and triggers.error == ""
