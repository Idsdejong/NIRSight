"""The linear detrend: each series minus its causal least-squares line.

A placeholder until M10.7 (spec "Method rules"). It is on or off only, so there are no parameters.
"""

from __future__ import annotations

from dataclasses import dataclass

from fnirs_analyses.processing.base import Method, Status


@dataclass(frozen=True, slots=True)
class LinearDetrendParams:
    """No parameters: the detrend is on or off."""


METHOD = Method(
    "Standard",
    LinearDetrendParams,
    None,
    Status.PLACEHOLDER,
    "spec 'Method rules': linear detrend, an exact causal least-squares fit (M10.7)",
)
