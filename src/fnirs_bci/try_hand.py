"""Test the robotic hand alone: tap each finger, thumb to pinky, then close and open the hand.

Plug the hand in by USB, switch its battery on and close the Arduino IDE's Serial Monitor, then
run from the repository root:

    uv run python -m fnirs_bci.try_hand
"""

from __future__ import annotations

import logging
import time

from fnirs_bci.fingers import Finger
from fnirs_bci.uhand import UHand

# EDIT THESE CONSTANTS
PORT: str | None = None  # None finds the Arduino; or e.g. "COM9"
FINGERS: tuple[Finger, ...] = tuple(Finger)  # tapped in this order
PAUSE_SECONDS = 0.4  # between taps
CLOSE_HAND = True  # then close the whole hand and open it again


def main() -> int:
    """Tap ``FINGERS`` one by one and, with ``CLOSE_HAND``, close and open the hand; return 0, or
    1 when the hand can't be reached or stops answering."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        hand = UHand.connect(PORT)
    except RuntimeError as error:
        print(f"[ERROR] {error}")
        return 1
    print(f"Hand on {hand.name}")
    try:
        hand.open_hand()
        for finger in FINGERS:
            print(f"  tap {finger}")
            hand.tap(finger)
            time.sleep(PAUSE_SECONDS)
        if CLOSE_HAND:
            print("  close and open the hand")
            hand.close_hand()
            time.sleep(1.0)
            hand.open_hand()
    except OSError as error:
        print(f"[ERROR] The hand stopped answering ({error}); check the battery and the USB cable")
        hand.disconnect()
        return 1
    hand.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
