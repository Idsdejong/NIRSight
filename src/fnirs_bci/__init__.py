"""Brain–computer interface outputs: a robotic hand that moves the fingers a classifier names.

- ``fingers``: the hand's five fingers, and which of them a class (its name or its labels) stands
  for.
- ``uhand``: the serial driver of the Hiwonder uHand UNO running ``uhand_s.ino``
  (``servo:angle`` commands at 9600 baud, an ``OK`` reply per command).
- ``follower``: ``HandFollower``, a background thread that taps the fingers it is told to, opens
  the hand when it isn't, and connects (and reconnects) by itself; without a hand it does nothing.
- ``try_hand``: a launcher that taps each finger, to test the hand alone.

The package knows no fNIRS: callers hand it class names and labels.
"""

from __future__ import annotations

from fnirs_bci.fingers import Finger, fingers_for
from fnirs_bci.follower import HandFollower, HandStatus
from fnirs_bci.uhand import UHand, find_hand_port

__all__ = ["Finger", "HandFollower", "HandStatus", "UHand", "find_hand_port", "fingers_for"]
