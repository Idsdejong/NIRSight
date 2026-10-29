"""TS's linear detrend of HbO/HbR ("Enable linear detrending for HbO/Hb data").

A placeholder until M10.7. TS's setting is on or off only, so there are no parameters.
"""

from __future__ import annotations

from dataclasses import dataclass

from fnirs_analyses.processing.base import Method, Status


@dataclass(frozen=True, slots=True)
class LinearDetrendParams:
    """TS's linear detrend has no parameters: it is on or off."""


METHOD = Method(
    "Turbo-Satori",
    LinearDetrendParams,
    None,
    Status.PLACEHOLDER,
    "TS facts: linear detrend, as an exact causal least-squares fit (M10.7)",
)
