"""Response settings: the GLM's confounds, serial correlation, refit interval and contrast pages.

They sit inside session settings and ``nirsight.json`` (``"response"``), so they have no file
header of their own. Defaults are the settings of TS's Sport2 exports (replication.md
"Response"): linear on, high-pass on with a 0.006 Hz cutoff over an expected 600 s, serial
correlation on.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass

from fnirs_analyses.core.json_files import check_keys, require_list, require_number, require_object


@dataclass(frozen=True, slots=True)
class ContrastPage:
    """A contrast page: a weight of +1 or −1 per marker value; a value not listed is off."""

    weights: tuple[tuple[str, int], ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "weights", tuple((str(v), int(w)) for v, w in self.weights))
        seen = set()
        for value, weight in self.weights:
            if weight not in (1, -1):
                raise ValueError(f"Contrast weight for {value} is {weight}; use +1 or −1")
            if value in seen:
                raise ValueError(f"Contrast page lists {value} twice; keep one weight")
            seen.add(value)

    def weight(self, value: str) -> int:
        """Return the value's weight: +1, −1, or 0 when off."""
        return dict(self.weights).get(value, 0)

    def to_dict(self) -> dict[str, int]:
        """Return ``{"3": 1, "4": -1}``."""
        return dict(self.weights)

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> ContrastPage:
        """Return the page stored by ``to_dict()``."""
        return cls(
            tuple(
                (str(value), int(require_number(weight, f"Contrast weight for {value}")))
                for value, weight in require_object(data, "A contrast page").items()
            )
        )


_NUMBERS = {
    "high_pass_cutoff_hz": "The high-pass cutoff",
    "expected_run_seconds": "The expected run length",
    "refit_seconds": "The refit interval",
}
_FLAGS = ("linear", "high_pass", "serial_correlation")
_KEYS = ("pages", *_FLAGS, *_NUMBERS)


@dataclass(frozen=True, slots=True)
class ResponseSettings:
    """What the Response GLM fits and tests.

    - ``pages``: the contrast pages; none means one page with every condition at +1.
    - ``linear``, ``high_pass``: the linear-trend and high-pass confounds; a constant is always in.
    - ``high_pass_cutoff_hz``, ``expected_run_seconds``: the high-pass set holds sine and cosine
      pairs of 1 … ⌊cutoff · run length⌋ cycles over the expected run length, which also scales
      the linear trend, so the columns don't change as data arrive.
    - ``serial_correlation``: prewhiten with a per-channel AR model before the final fit.
    - ``refit_seconds``: refit after this much new data.
    """

    pages: tuple[ContrastPage, ...] = ()
    linear: bool = True
    high_pass: bool = True
    high_pass_cutoff_hz: float = 0.006
    expected_run_seconds: float = 600.0
    serial_correlation: bool = True
    refit_seconds: float = 5.0

    def __post_init__(self) -> None:
        object.__setattr__(self, "pages", tuple(self.pages))
        for name, what in _NUMBERS.items():
            value = require_number(getattr(self, name), what)
            if not (math.isfinite(value) and value > 0):
                raise ValueError(f"{what} must be > 0; got {value:g}")
            object.__setattr__(self, name, value)

    def page_weights(self, conditions: tuple[str, ...]) -> tuple[ContrastPage, ...]:
        """Return the pages to test: the settings' pages, or one with every condition at +1."""
        return self.pages or (ContrastPage(tuple((value, 1) for value in conditions)),)

    def same_model(self, other: ResponseSettings) -> bool:
        """Return whether ``other`` fits the same model, so only the contrasts differ."""
        return all(
            getattr(self, name) == getattr(other, name)
            for name in (*_FLAGS, *_NUMBERS)
            if name != "refit_seconds"
        )

    def to_dict(self) -> dict[str, object]:
        """Return the settings by field name, the pages as a list of weight objects."""
        return {
            "pages": [page.to_dict() for page in self.pages],
            **{name: getattr(self, name) for name in (*_FLAGS, *_NUMBERS)},
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> ResponseSettings:
        """Return the settings stored by ``to_dict()``; every key is required."""
        check_keys(data, _KEYS, "Response settings")
        for name in _FLAGS:
            if not isinstance(data[name], bool):
                raise ValueError(f"Response settings: {name} must be true or false")
        return cls(
            pages=tuple(
                ContrastPage.from_dict(require_object(page, "A contrast page"))
                for page in require_list(data["pages"], "Response pages")
            ),
            **{name: data[name] for name in _FLAGS},
            **{name: require_number(data[name], what) for name, what in _NUMBERS.items()},
        )


DEFAULT_RESPONSE = ResponseSettings()
