"""Pure pair selection: stable colour slots, source following and text filtering."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from fnirs_analyses.app.theme import CHANNEL_COLORS, CONTEXT_SERIES

DEFAULT_PAIRS = 6


@dataclass(frozen=True, slots=True)
class PairSelection:
    """Selected pairs in selection order, keeping their slot while selected."""

    slots: tuple[tuple[str, int], ...] = ()

    @property
    def pairs(self) -> tuple[str, ...]:
        """Return selected pair names in selection order."""
        return tuple(pair for pair, _ in self.slots)

    def slot(self, pair: str) -> int | None:
        """Return the pair's slot, or None when unselected."""
        return next((slot for name, slot in self.slots if name == pair), None)


def pair_color(selection: PairSelection, pair: str) -> str | None:
    """Return a series colour, context grey beyond eight slots, or None."""
    slot = selection.slot(pair)
    return (
        None
        if slot is None
        else CHANNEL_COLORS[slot]
        if slot < len(CHANNEL_COLORS)
        else CONTEXT_SERIES
    )


def select(selection: PairSelection, pairs: Iterable[str]) -> PairSelection:
    """Select new pairs, giving each the lowest free slot."""
    slots = list(selection.slots)
    names = set(selection.pairs)
    used = {slot for _, slot in slots}
    for pair in pairs:
        if pair in names:
            continue
        slot = 0
        while slot in used:
            slot += 1
        slots.append((pair, slot))
        names.add(pair)
        used.add(slot)
    return PairSelection(tuple(slots))


def deselect(selection: PairSelection, pairs: Iterable[str]) -> PairSelection:
    """Remove pairs without changing the surviving slots."""
    removed = set(pairs)
    return PairSelection(tuple(item for item in selection.slots if item[0] not in removed))


def toggle(selection: PairSelection, pair: str) -> PairSelection:
    """Toggle one pair, allocating a slot only when it becomes selected."""
    return (deselect if pair in selection.pairs else select)(selection, (pair,))


def follow(selection: PairSelection | None, available: Sequence[str]) -> PairSelection:
    """Restrict to a source, defaulting initially or after losing every selected pair.

    An intentionally empty selection stays empty. No channels yet leaves initialization to the
    Qt owner, so the first real source still receives its default selection.
    """
    if selection is None:
        return select(PairSelection(), available[:DEFAULT_PAIRS])
    allowed = set(available)
    kept = PairSelection(tuple(item for item in selection.slots if item[0] in allowed))
    return select(kept, available[:DEFAULT_PAIRS]) if selection.slots and not kept.slots else kept


def matching(pairs: Sequence[str], text: str) -> tuple[str, ...]:
    """Return pairs containing the case-insensitive filter text, in stream order."""
    text = text.casefold().strip()
    return tuple(pair for pair in pairs if text in pair.casefold())
