"""Trigger values for a file's conditions: one rule for every format.

Files store triggers per condition (a column of ``s`` in ``.nirs``, a ``stim<k>`` group in SNIRF),
each with a number and a name. The engine knows trigger values only, so each condition becomes a
value: its name when the name is an integer (``"3"``), else its number. A name that isn't just the
value is kept so the Session tab can show it.
"""

from __future__ import annotations

from collections.abc import Sequence


def condition_values(
    conditions: Sequence[tuple[int, str]], source: str
) -> tuple[list[int], dict[int, str]]:
    """Return the trigger value per condition, in order, and the kept names by value.

    ``conditions`` holds ``(number, name)`` per condition in file order; ``source`` names the file
    in error messages. Raise ``ValueError`` when two conditions give the same value.
    """
    values: list[int] = []
    names: dict[int, str] = {}
    named: dict[int, str] = {}
    for number, name in conditions:
        text = name.strip()
        numeric = text.isdecimal() or (len(text) > 1 and text[0] in "+-" and text[1:].isdecimal())
        value = int(text) if numeric else number
        if value in named:
            raise ValueError(
                f"{source}: conditions '{named[value]}' and '{name}' both give trigger value "
                f"{value}; rename one"
            )
        named[value] = name
        values.append(value)
        if text and not numeric:
            names[value] = text
    return values, names
