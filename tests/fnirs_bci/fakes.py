"""Fakes for the fnirs_bci tests: a serial port that answers like ``uhand_s.ino``."""

from __future__ import annotations

from collections.abc import Sequence


class FakePort:
    """Greets with ``greeting`` lines, answers ``OK s:a`` to each command, and records the
    commands; ``fail`` makes every write raise ``OSError``, as an unplugged board does."""

    def __init__(self, greeting: Sequence[str] = ("LISTO. Envia comandos tipo 1:160",)) -> None:
        self._lines = [f"{line}\r\n".encode() for line in greeting]
        self.commands: list[str] = []
        self.closed = False
        self.fail = False

    def write(self, data: bytes) -> int:
        if self.fail:
            raise OSError("device disconnected")
        command = data.decode().strip()
        self.commands.append(command)
        self._lines.append(f"OK {command}\r\n".encode())
        return len(data)

    def readline(self) -> bytes:
        return self._lines.pop(0) if self._lines else b""

    def close(self) -> None:
        self.closed = True
