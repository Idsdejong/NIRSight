"""Tests for fnirs_bci/follower.py: the tapper connects only when asked, taps its target, stops
when the hold runs out, and survives a missing or lost hand; the follower runs it on a thread."""

from __future__ import annotations

import time

from fnirs_bci.fingers import Finger
from fnirs_bci.follower import HandFollower, HandStatus, Tapper
from fnirs_bci.uhand import UHand
from tests.fnirs_bci.fakes import FakePort

OPENED = ["1:180", "2:180", "3:180", "4:180", "5:180", "6:90"]


class Board:
    """Hands out a hand on a fake port, or raises like ``UHand.connect`` when unplugged."""

    def __init__(self, plugged: bool = True) -> None:
        self.plugged = plugged
        self.attempts = 0
        self.ports: list[FakePort] = []

    def connect(self) -> UHand:
        self.attempts += 1
        if not self.plugged:
            raise RuntimeError("No Arduino board found; plug the hand in by USB")
        port = FakePort(greeting=())
        self.ports.append(port)
        return UHand(port, "COM9", sleep=lambda seconds: None)

    @property
    def commands(self) -> list[str]:
        return self.ports[-1].commands


def tapper(board: Board) -> Tapper:
    return Tapper(board.connect, half_period_seconds=0.5, down_degrees=40, retry_seconds=5.0)


def test_without_an_order_it_never_connects() -> None:
    board = Board()
    machine = tapper(board)

    machine.step(0.0)
    machine.release()
    machine.step(1.0)

    assert board.attempts == 0 and machine.status == HandStatus()


def test_it_taps_the_target_until_the_hold_runs_out() -> None:
    board = Board()
    machine = tapper(board)
    machine.follow(frozenset({Finger.INDEX, Finger.THUMB}), until=2.2)

    waits = [machine.step(now) for now in (0.0, 0.5, 1.0, 1.5, 2.3)]

    assert machine.status == HandStatus("COM9")
    assert board.commands[:6] == OPENED
    assert board.commands[6:] == [
        *("1:40", "2:40"),  # 0.0: down, thumb first
        *("1:180", "2:180"),  # 0.5: up
        *("1:40", "2:40"),  # 1.0
        *("1:180", "2:180"),  # 1.5
    ]
    assert waits[0] == 0.5 and machine.moving == frozenset()


def test_a_hold_that_runs_out_while_bent_extends_the_fingers() -> None:
    board = Board()
    machine = tapper(board)
    machine.follow(frozenset({Finger.RING}), until=0.3)

    machine.step(0.0)
    machine.step(0.4)

    assert board.commands[6:] == ["4:40", "4:180"]


def test_a_new_target_extends_the_old_fingers_first() -> None:
    board = Board()
    machine = tapper(board)
    machine.follow(frozenset({Finger.INDEX}), until=10.0)
    machine.step(0.0)

    machine.follow(frozenset({Finger.PINKY}), until=10.0)
    machine.step(0.1)

    assert board.commands[6:] == ["2:40", "2:180", "5:40"]


def test_no_fingers_opens_the_hand_and_still_connects() -> None:
    board = Board()
    machine = tapper(board)
    machine.follow(frozenset(), until=10.0)

    machine.step(0.0)

    assert board.attempts == 1 and board.commands == OPENED


def test_without_a_hand_it_retries_quietly() -> None:
    board = Board(plugged=False)
    machine = tapper(board)
    machine.follow(frozenset({Finger.INDEX}), until=100.0)

    first_wait = machine.step(0.0)
    machine.step(4.0)
    board.plugged = True
    machine.step(5.0)

    assert first_wait == 5.0
    assert board.attempts == 2
    assert machine.status == HandStatus("COM9")
    assert board.commands == [*OPENED, "2:40"]


def test_a_lost_hand_is_released_and_reconnected() -> None:
    board = Board()
    machine = tapper(board)
    machine.follow(frozenset({Finger.INDEX}), until=100.0)
    machine.step(0.0)
    lost = board.ports[-1]
    lost.fail = True

    assert machine.step(0.5) == 5.0
    assert lost.closed
    assert machine.status.port is None and "connection lost" in machine.status.error
    machine.step(5.5)
    assert board.attempts == 2 and machine.status == HandStatus("COM9")


def test_close_opens_the_hand_and_releases_the_port() -> None:
    board = Board()
    machine = tapper(board)
    machine.follow(frozenset({Finger.MIDDLE}), until=10.0)
    machine.step(0.0)

    machine.close()

    assert board.commands[-6:] == OPENED and board.ports[-1].closed
    assert machine.status == HandStatus()


def wait_for(condition, seconds: float = 2.0) -> bool:
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.01)
    return True


def test_the_follower_taps_a_class_on_its_thread_and_closes() -> None:
    board = Board()
    follower = HandFollower(board.connect, half_period_seconds=0.05)

    follower.follow_class("tapping", ("thumb", "index"), hold_seconds=5.0)

    assert wait_for(lambda: board.ports and "2:180" in board.ports[-1].commands[6:])
    assert follower.status == HandStatus("COM9")
    follower.close()
    assert board.ports[-1].closed and board.commands[-6:] == OPENED
