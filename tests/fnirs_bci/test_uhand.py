"""Tests for fnirs_bci/uhand.py: connecting waits for the greeting; commands are servo:angle."""

from __future__ import annotations

import itertools

import pytest

from fnirs_bci.fingers import Finger
from fnirs_bci.uhand import UHand
from tests.fnirs_bci.fakes import FakePort


def connected(port: FakePort) -> UHand:
    return UHand.connect("COM9", open_port=lambda name: port)


def test_connect_waits_for_the_greeting() -> None:
    port = FakePort(greeting=("", "booting", "LISTO. Envia comandos"))

    hand = connected(port)

    assert hand.name == "COM9" and not port.closed


def test_a_board_that_does_not_greet_is_closed_and_refused() -> None:
    port = FakePort(greeting=())
    ticks = itertools.count(0.0, 1.0)

    with pytest.raises(RuntimeError, match="did not greet"):
        UHand.connect(
            "COM9",
            open_port=lambda name: port,
            ready_timeout_seconds=3.0,
            clock=lambda: next(ticks),
        )
    assert port.closed


def test_fingers_move_by_servo_and_angle() -> None:
    port = FakePort()
    hand = connected(port)

    hand.set_angle(Finger.INDEX, 120.4)
    hand.bend(Finger.PINKY, 0.5)
    hand.close_finger(Finger.THUMB)
    hand.open_finger(Finger.THUMB)

    assert port.commands == ["2:120", "5:90", "1:0", "1:180"]


def test_a_tap_bends_holds_and_extends() -> None:
    port = FakePort()
    pauses: list[float] = []
    hand = UHand(port, "COM9", sleep=pauses.append)

    hand.tap(Finger.RING, 0.3)

    assert port.commands == ["4:0", "4:180"] and pauses == [0.3]


def test_opening_the_hand_extends_every_finger_and_rests_the_wrist() -> None:
    port = FakePort(greeting=())
    hand = UHand(port, sleep=lambda seconds: None)

    hand.open_hand()

    assert port.commands == ["1:180", "2:180", "3:180", "4:180", "5:180", "6:90"]


@pytest.mark.parametrize(("servo", "angle"), [(0, 90), (7, 90), (2, 181), (2, -1)])
def test_a_servo_or_angle_out_of_range_is_refused(servo: int, angle: float) -> None:
    port = FakePort(greeting=())

    with pytest.raises(ValueError):
        UHand(port).set_servo(servo, angle)
    assert port.commands == []


def test_close_opens_the_hand_then_releases_the_port_even_when_it_is_gone() -> None:
    port = FakePort(greeting=())
    port.fail = True

    UHand(port, sleep=lambda seconds: None).close()

    assert port.closed
