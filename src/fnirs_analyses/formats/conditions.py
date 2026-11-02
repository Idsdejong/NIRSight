"""Marker values for a file's conditions: one rule for every format.

Files store markers per condition (a column of ``s`` in ``.nirs``, a ``stim<k>`` group in SNIRF),
each with a number and an optional name. A condition's marker value is its name when it has one,
else its number, as a string: a captured text marker (``rest``) comes back as ``rest``, and
numeric names (``"3"``) give ``"3"``.
"""

from __future__ import annotations

from collections.abc import Sequence


def condition_values(conditions: Sequence[tuple[int, str]], source: str) -> list[str]:
    """Return the marker value per condition, in order.

    ``conditions`` holds ``(number, name)`` per condition in file order; ``source`` names the file
    in error messages. Raise ``ValueError`` when two conditions give the same value.
    """
    values: list[str] = []
    for number, name in conditions:
        value = name.strip() or str(number)
        if value in values:
            raise ValueError(
                f"{source}: two conditions give the marker value '{value}'; rename one"
            )
        values.append(value)
    return values
