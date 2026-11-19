"""Serial driver for the Hiwonder uHand UNO running ``uhand_s.ino``.

The sketch takes one ``servo:angle`` line per command (servo 1–5 the thumb to the pinky, 6 the
wrist; 0–180°, 180 open, 0 bent) at 9600 baud, answers ``OK servo:angle`` and greets with a line
starting ``LISTO`` (``READY`` in newer builds) after the reset that opening the port causes. The
battery must be on: USB alone can't power the servos, and the board drops off USB when they draw
too much. Only one program can hold the port, so close the Arduino IDE's Serial Monitor first.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Protocol

from fnirs_bci.fingers import Finger

logger = logging.getLogger(__name__)

BAUD = 9600
OPEN_DEGREES = 180  # finger extended
CLOSED_DEGREES = 0  # finger bent
WRIST_SERVO = 6
WRIST_REST_DEGREES = 90
TAP_SECONDS = 0.6  # a tap holds the finger bent this long
STAGGER_SECONDS = 0.1  # between fingers when the whole hand moves, so the servos don't all draw
# current at the same moment
READY_PREFIXES = ("READY", "LISTO")
READY_TIMEOUT_SECONDS = 5.0

# USB vendor ids of Arduino UNO boards and their CH340 clones, and words in their port names.
HAND_VENDOR_IDS = frozenset({0x2341, 0x2A03, 0x1A86})
HAND_PORT_WORDS = ("arduino", "ch340", "ch341")


class SerialPort(Protocol):
    """The part of ``serial.Serial`` the driver uses; tests pass a fake."""

    def write(self, data: bytes) -> int | None: ...

    def readline(self) -> bytes: ...

    def close(self) -> None: ...


def find_hand_port() -> str | None:
    """Return the serial port of the one connected Arduino UNO (``COM9``), or None when there is
    none. Raise ``RuntimeError`` when there are several: pass the port to ``UHand.connect``."""
    from serial.tools import list_ports

    candidates = [
        port.device
        for port in list_ports.comports()
        if port.vid in HAND_VENDOR_IDS
        or any(word in (port.description or "").lower() for word in HAND_PORT_WORDS)
    ]
    if len(candidates) > 1:
        raise RuntimeError(
            f"Several Arduino boards are connected ({', '.join(candidates)}); pass the hand's port"
        )
    return candidates[0] if candidates else None


def open_serial(port_name: str) -> SerialPort:
    """Return ``port_name`` opened at ``BAUD`` with a 1 s read timeout. Raise ``RuntimeError``
    with what to do when it can't be opened."""
    import serial

    try:
        return serial.Serial(port_name, BAUD, timeout=1)
    except serial.SerialException as error:
        if "PermissionError" in str(error) or "Access is denied" in str(error):
            raise RuntimeError(
                f"{port_name} is busy; close the Arduino IDE's Serial Monitor or any other "
                "program using it"
            ) from error
        raise RuntimeError(f"Could not open {port_name}: {error}; replug the USB cable") from error


class UHand:
    """An open uHand: sets each finger's angle, taps, opens and closes the hand.

    ``port`` is open and past the board's greeting; ``UHand.connect`` opens one. ``sleep`` pauses
    a tap and the stagger between fingers (tests pass a fake). Serial errors (``OSError``, which
    ``serial.SerialException`` is) pass on: the board dropped off USB.
    """

    def __init__(
        self,
        port: SerialPort,
        name: str = "",
        *,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._port = port
        self._name = name
        self._sleep = sleep

    @classmethod
    def connect(
        cls,
        port_name: str | None = None,
        *,
        open_port: Callable[[str], SerialPort] = open_serial,
        ready_timeout_seconds: float = READY_TIMEOUT_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> UHand:
        """Return the hand on ``port_name`` (found with ``find_hand_port`` when None), once the
        board has greeted. Raise ``RuntimeError`` when no hand is found, the port can't be opened
        or the board doesn't greet within ``ready_timeout_seconds``."""
        if port_name is None:
            port_name = find_hand_port()
            if port_name is None:
                raise RuntimeError("No Arduino board found; plug the hand in by USB")
        port = open_port(port_name)
        start = clock()
        while clock() - start < ready_timeout_seconds:
            line = port.readline().decode(errors="ignore").strip()
            if line.startswith(READY_PREFIXES):
                logger.info("Hand on %s: %s", port_name, line)
                return cls(port, port_name)
        port.close()
        raise RuntimeError(
            f"The board on {port_name} did not greet; upload uhand_s.ino and close the Serial "
            "Monitor"
        )

    @property
    def name(self) -> str:
        """Return the port the hand is on (``COM9``), ``""`` when not known."""
        return self._name

    def set_servo(self, servo: int, angle_degrees: float) -> None:
        """Move servo 1–6 to ``angle_degrees`` (0–180, rounded). Raise ``ValueError`` outside
        those ranges."""
        if not 1 <= servo <= WRIST_SERVO:
            raise ValueError(f"Servo {servo} does not exist; the uHand has servos 1 to 6")
        angle = round(angle_degrees)
        if not 0 <= angle <= 180:
            raise ValueError(f"Angle {angle_degrees:g}° is outside 0–180°")
        command = f"{servo}:{angle}"
        self._port.write(f"{command}\n".encode())
        reply = self._port.readline().decode(errors="ignore").strip()
        if not reply.startswith("OK"):
            logger.warning("Hand %s: %s answered %r", self._name, command, reply)

    def set_angle(self, finger: Finger, angle_degrees: float) -> None:
        """Move ``finger`` to ``angle_degrees``: 180 extended, 0 bent."""
        self.set_servo(finger.servo, angle_degrees)

    def bend(self, finger: Finger, fraction: float) -> None:
        """Bend ``finger`` by ``fraction``: 0 extended, 1 fully bent."""
        if not 0.0 <= fraction <= 1.0:
            raise ValueError(f"Bend {fraction:g} is outside 0–1")
        self.set_angle(finger, OPEN_DEGREES + fraction * (CLOSED_DEGREES - OPEN_DEGREES))

    def open_finger(self, finger: Finger) -> None:
        """Extend ``finger``."""
        self.set_angle(finger, OPEN_DEGREES)

    def close_finger(self, finger: Finger) -> None:
        """Bend ``finger`` fully."""
        self.set_angle(finger, CLOSED_DEGREES)

    def tap(self, finger: Finger, seconds: float = TAP_SECONDS) -> None:
        """Bend ``finger``, hold it ``seconds``, and extend it again; blocks meanwhile."""
        self.close_finger(finger)
        self._sleep(seconds)
        self.open_finger(finger)

    def open_hand(self) -> None:
        """Extend every finger, one after another, and put the wrist at rest."""
        for finger in Finger:
            self.open_finger(finger)
            self._sleep(STAGGER_SECONDS)
        self.set_servo(WRIST_SERVO, WRIST_REST_DEGREES)

    def close_hand(self) -> None:
        """Bend every finger, one after another."""
        for finger in Finger:
            self.close_finger(finger)
            self._sleep(STAGGER_SECONDS)

    def close(self) -> None:
        """Open the hand when it still answers, then release the port."""
        try:
            self.open_hand()
        except OSError:
            pass  # the board is gone; releasing the port is all that is left
        finally:
            self.disconnect()

    def disconnect(self) -> None:
        """Release the port without moving the hand, for a board that stopped answering."""
        try:
            self._port.close()
        except OSError:
            logger.debug("Closing %s failed; the board is gone", self._name, exc_info=True)
