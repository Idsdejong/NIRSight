"""Tap the fingers a classifier names, on a thread of its own, with or without a hand.

``HandFollower.follow(fingers, hold_seconds)`` returns at once: the follower's thread taps those
fingers together (bent to ``TAP_DOWN_DEGREES``, then extended, every ``TAP_HALF_PERIOD_SECONDS``)
until ``hold_seconds`` pass without a new ``follow``, then opens them; no fingers opens the hand.
A caller that keeps following renews the hold, so the hand stops when its predictions stop.
``release()`` opens the hand and stops connecting.

The follower connects on the first ``follow`` and, while it follows, tries again every
``RETRY_SECONDS`` when no hand is found or the connection is lost: without a hand it does nothing.
The serial I/O blocks (a reply waits up to 1 s, connecting up to 5 s), which is why it runs on its
own thread. ``Tapper`` is the follower's state, stepped by that thread; tests step it directly.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from fnirs_bci.fingers import Finger, fingers_for
from fnirs_bci.uhand import OPEN_DEGREES, UHand

logger = logging.getLogger(__name__)

TAP_HALF_PERIOD_SECONDS = 0.5  # bent this long, then extended this long: one tap a second
TAP_DOWN_DEGREES = 40  # how far a tap bends the finger (180 extended, 0 fully bent)
RETRY_SECONDS = 5.0  # between attempts to connect while following
IDLE_SECONDS = 1.0  # the longest the thread sleeps; a new order wakes it at once
JOIN_SECONDS = 5.0  # what ``close`` waits for the thread to open the hand and release the port


@dataclass(frozen=True, slots=True)
class HandStatus:
    """The connection: ``port`` of the connected hand (None when there is none), and ``error``,
    why the last attempt failed or the connection was lost (``""`` when connected)."""

    port: str | None = None
    error: str = ""


class Tapper:
    """What the hand should do and what it does: connects, taps the target fingers, opens them.

    ``connect`` returns an open hand or raises ``RuntimeError``; ``step(now)`` does what is due at
    ``now`` (any monotonic clock, in seconds) and returns the seconds until the next thing is due.
    A lost connection (``OSError``) drops the hand, and a later step connects again.
    """

    def __init__(
        self,
        connect: Callable[[], UHand],
        *,
        half_period_seconds: float = TAP_HALF_PERIOD_SECONDS,
        down_degrees: float = TAP_DOWN_DEGREES,
        retry_seconds: float = RETRY_SECONDS,
    ) -> None:
        self._connect = connect
        self._half_period = half_period_seconds
        self._down_degrees = down_degrees
        self._retry = retry_seconds
        self._hand: UHand | None = None
        self._following = False
        self._target: frozenset[Finger] = frozenset()
        self._until = -math.inf
        self._moving: frozenset[Finger] = frozenset()
        self._down = False
        self._next_move = -math.inf
        self._next_connect = -math.inf
        self.status = HandStatus()

    @property
    def moving(self) -> frozenset[Finger]:
        """Return the fingers being tapped."""
        return self._moving

    def follow(self, fingers: frozenset[Finger], until: float) -> None:
        """Tap ``fingers`` until the clock reaches ``until``; connect if needed."""
        self._following = True
        self._target = fingers
        self._until = until

    def release(self) -> None:
        """Open the hand and stop connecting; a connected hand stays connected."""
        self._following = False
        self._target = frozenset()

    def step(self, now: float) -> float:
        """Connect, start, stop or move the tapping as due at ``now``; return the seconds until
        the next step is due."""
        try:
            return self._step(now)
        except OSError as error:
            self._lose(error, now)
            return self._retry

    def close(self) -> None:
        """Open the hand and release the port."""
        hand, self._hand = self._hand, None
        if hand is not None:
            hand.close()
        self.status = HandStatus()

    def _step(self, now: float) -> float:
        target = self._target if now < self._until else frozenset()
        if self._hand is None:
            if not self._following:
                return IDLE_SECONDS
            if now < self._next_connect or not self._try_connect(now):
                return self._next_connect - now
        if target != self._moving:
            self._start(target, now)
        if not self._moving:
            return IDLE_SECONDS
        if now >= self._next_move:
            self._down = not self._down
            angle = self._down_degrees if self._down else OPEN_DEGREES
            for finger in _in_order(self._moving):
                self._hand.set_angle(finger, angle)
            self._next_move = now + self._half_period
        return self._next_move - now

    def _start(self, target: frozenset[Finger], now: float) -> None:
        """Extend the fingers a tap left bent, then tap ``target`` from ``now``."""
        if self._down:
            for finger in _in_order(self._moving):
                self._hand.open_finger(finger)
        self._moving = target
        self._down = False
        self._next_move = now

    def _try_connect(self, now: float) -> bool:
        try:
            hand = self._connect()
        except RuntimeError as error:
            self._next_connect = now + self._retry
            if str(error) != self.status.error:
                logger.info("No hand: %s", error)
            self.status = HandStatus(None, str(error))
            return False
        self._hand = hand
        self._moving = frozenset()
        self._down = False
        hand.open_hand()  # the board's reset leaves the fingers half bent
        self.status = HandStatus(hand.name)
        logger.info("Hand connected on %s", hand.name)
        return True

    def _lose(self, error: OSError, now: float) -> None:
        hand, self._hand = self._hand, None
        if hand is not None:
            hand.disconnect()
        self._moving = frozenset()
        self._down = False
        self._next_connect = now + self._retry
        self.status = HandStatus(None, f"connection lost: {error}")
        logger.warning("Hand connection lost: %s", error)


class HandFollower:
    """Taps the fingers it is told to on a thread of its own; see the module docstring.

    ``connect`` opens the hand (``UHand.connect`` finds it; tests pass a fake), ``clock`` times the
    holds. Thread-safe: ``follow``, ``release`` and ``status`` may be called from any thread.
    ``close`` opens the hand, releases the port and ends the thread.
    """

    def __init__(
        self,
        connect: Callable[[], UHand] = UHand.connect,
        *,
        clock: Callable[[], float] = time.monotonic,
        half_period_seconds: float = TAP_HALF_PERIOD_SECONDS,
        down_degrees: float = TAP_DOWN_DEGREES,
        retry_seconds: float = RETRY_SECONDS,
    ) -> None:
        self._tapper = Tapper(
            connect,
            half_period_seconds=half_period_seconds,
            down_degrees=down_degrees,
            retry_seconds=retry_seconds,
        )
        self._clock = clock
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._order: tuple[frozenset[Finger], float] | None = None
        self._closing = False
        self._thread = threading.Thread(target=self._run, name="hand follower", daemon=True)
        self._thread.start()

    @property
    def status(self) -> HandStatus:
        """Return the connection as the thread last left it."""
        return self._tapper.status

    def follow(self, fingers: Iterable[Finger], hold_seconds: float) -> None:
        """Tap ``fingers`` (none: open the hand) for the next ``hold_seconds``; returns at once."""
        order = (frozenset(fingers), self._clock() + hold_seconds)
        with self._lock:
            self._order = order
        self._wake.set()

    def follow_class(self, name: str, labels: Iterable[str], hold_seconds: float) -> None:
        """Tap the fingers a classifier's class stands for (``fingers_for``) for the next
        ``hold_seconds``: a class that names no finger opens the hand."""
        self.follow(fingers_for(name, labels), hold_seconds)

    def release(self) -> None:
        """Open the hand and stop connecting; returns at once."""
        with self._lock:
            self._order = None
        self._wake.set()

    def close(self) -> None:
        """Open the hand, release the port and end the thread; safe to call again."""
        with self._lock:
            self._closing = True
        self._wake.set()
        self._thread.join(JOIN_SECONDS)

    def _run(self) -> None:
        tapper = self._tapper
        try:
            while True:
                self._wake.clear()
                with self._lock:
                    order, closing = self._order, self._closing
                if closing:
                    break
                if order is None:
                    tapper.release()
                else:
                    tapper.follow(*order)
                wait = tapper.step(self._clock())
                self._wake.wait(min(max(wait, 0.0), IDLE_SECONDS))
        except Exception:  # the thread boundary: log, and leave the hand alone from now on
            logger.exception("The hand follower stopped")
            tapper.status = HandStatus(None, "the hand follower stopped; see the log")
        finally:
            try:
                tapper.close()
            except OSError:
                logger.debug("Opening the hand on close failed", exc_info=True)


def _in_order(fingers: frozenset[Finger]) -> list[Finger]:
    """Return ``fingers`` thumb first, so every move sends its commands in the same order."""
    return [finger for finger in Finger if finger in fingers]
