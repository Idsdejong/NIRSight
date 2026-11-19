"""Tests for fnirs_bci/fingers.py: servo numbers, aliases, and the fingers a class stands for."""

from __future__ import annotations

import pytest

from fnirs_bci.fingers import Finger, finger_named, fingers_for


def test_the_servos_run_from_the_thumb_to_the_pinky() -> None:
    assert [finger.servo for finger in Finger] == [1, 2, 3, 4, 5]
    assert Finger.THUMB.servo == 1 and Finger.PINKY.servo == 5


@pytest.mark.parametrize(
    ("word", "finger"),
    [("index", Finger.INDEX), (" Thumb ", Finger.THUMB), ("little", Finger.PINKY), ("rest", None)],
)
def test_a_word_names_a_finger_or_none(word: str, finger: Finger | None) -> None:
    assert finger_named(word) is finger


def test_a_class_named_after_a_finger_is_that_finger() -> None:
    assert fingers_for("middle", ("middle", "ring")) == {Finger.MIDDLE}


def test_a_class_of_finger_labels_is_those_fingers() -> None:
    labels = ("thumb", "index", "middle", "ring", "little")

    assert fingers_for("tapping", labels) == set(Finger)


def test_a_class_that_names_no_finger_is_none() -> None:
    assert fingers_for("rest", ("still", "late rest")) == frozenset()
