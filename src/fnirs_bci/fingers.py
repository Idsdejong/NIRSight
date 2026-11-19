"""The hand's five fingers, their servos, and which fingers a classifier's class stands for.

A class stands for the finger its name is (``index``); otherwise for the fingers among its labels
(``tapping ← thumb, index, middle, ring, little`` is all five); otherwise for none (``rest``), and
the hand stays open. To accept another word for a finger, add it to ``ALIASES``.
"""

from __future__ import annotations

from collections.abc import Iterable
from enum import StrEnum


class Finger(StrEnum):
    """A finger of the hand, named as a classifier names it."""

    THUMB = "thumb"
    INDEX = "index"
    MIDDLE = "middle"
    RING = "ring"
    PINKY = "pinky"

    @property
    def servo(self) -> int:
        """Return the finger's servo number on the uHand: 1 (thumb) to 5 (pinky)."""
        return list(Finger).index(self) + 1


# Other words for a finger, as protocols and marker maps name them.
ALIASES: dict[str, Finger] = {"little": Finger.PINKY, "small": Finger.PINKY, "pinkie": Finger.PINKY}


def finger_named(word: str) -> Finger | None:
    """Return the finger ``word`` names (any case, an alias too), or None."""
    word = word.strip().lower()
    if word in ALIASES:
        return ALIASES[word]
    try:
        return Finger(word)
    except ValueError:
        return None


def fingers_for(name: str, labels: Iterable[str] = ()) -> frozenset[Finger]:
    """Return the fingers a class stands for: the one its ``name`` names, else those among its
    ``labels``; empty for a class that names no finger."""
    own = finger_named(name)
    if own is not None:
        return frozenset({own})
    return frozenset(finger for label in labels if (finger := finger_named(label)) is not None)
