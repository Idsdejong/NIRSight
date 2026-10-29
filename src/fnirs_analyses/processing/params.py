"""Stage parameters: what the Pipeline tab's editor needs to know, checks and strict JSON.

A method's parameters are a frozen dataclass. Each field has a default and ``param(...)`` metadata
(label, unit, choices, help), and its type gives its kind:

| Type | Kind | JSON |
|---|---|---|
| ``float`` | number | a number |
| ``int`` | whole | a whole number |
| ``bool`` | boolean | true or false |
| ``str`` with choices | choice | one of the choices |
| ``tuple[tuple[float, float], ...]`` | per_wavelength | ``{"760": 6.0, ...}`` |

A params class calls ``check_params(self)`` in ``__post_init__``; it checks every field against its
kind and stores numbers as floats and per-wavelength values sorted. Further checks (a band's edges,
a positive order) follow it there.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import MISSING, dataclass, fields
from functools import cache
from typing import Any, Literal, get_type_hints

from fnirs_analyses.core.json_files import check_keys, require_number

ParamKind = Literal["number", "whole", "boolean", "choice", "per_wavelength"]
PerWavelength = tuple[tuple[float, float], ...]

_KINDS: dict[object, ParamKind] = {
    float: "number",
    int: "whole",
    bool: "boolean",
    str: "choice",
    PerWavelength: "per_wavelength",
}


def param(
    label: str, *, unit: str = "", choices: Sequence[str] = (), help: str = ""
) -> dict[str, object]:
    """Return a field's metadata: ``field(default=..., metadata=param("Order"))``."""
    return {"label": label, "unit": unit, "choices": tuple(choices), "help": help}


@dataclass(frozen=True, slots=True)
class ParamSpec:
    """One parameter as the editor shows it; ``choices`` only for kind ``choice``."""

    name: str
    label: str
    unit: str
    kind: ParamKind
    choices: tuple[str, ...]
    help: str


@cache
def param_specs(params_type: type) -> tuple[ParamSpec, ...]:
    """Return the specs of a params dataclass's fields, in field order.

    Raise ``TypeError`` for a field without a default, ``param`` metadata or a known type.
    """
    hints = get_type_hints(params_type)
    specs = []
    for item in fields(params_type):
        where = f"{params_type.__name__}.{item.name}"
        if item.default is MISSING:
            raise TypeError(f"{where} needs a default")
        if "label" not in item.metadata:
            raise TypeError(f"{where} needs param(...) metadata")
        kind = _KINDS.get(hints[item.name])
        if kind is None:
            raise TypeError(
                f"{where} has type {hints[item.name]}; use one of float, int, bool, str"
            )
        choices = item.metadata["choices"]
        if (kind == "choice") != bool(choices):
            raise TypeError(f"{where}: a str field needs choices, and only a str field has them")
        specs.append(
            ParamSpec(
                item.name,
                item.metadata["label"],
                item.metadata["unit"],
                kind,
                choices,
                item.metadata["help"],
            )
        )
    return tuple(specs)


def check_params(params: object) -> None:
    """Check every field of a params dataclass against its kind; store numbers as floats.

    Call it first in ``__post_init__``. Raise ``ValueError`` naming the parameter.
    """
    for spec in param_specs(type(params)):
        value = getattr(params, spec.name)
        object.__setattr__(params, spec.name, _checked(spec, value))


def params_to_dict(params: object) -> dict[str, object]:
    """Return ``{name: value}`` for JSON; per-wavelength values as ``{"760": 6.0, ...}``."""
    data: dict[str, object] = {}
    for spec in param_specs(type(params)):
        value = getattr(params, spec.name)
        if spec.kind == "per_wavelength":
            value = {f"{nm:g}": number for nm, number in value}
        data[spec.name] = value
    return data


def params_from_dict(params_type: type, data: Mapping[str, object], what: str) -> Any:
    """Return the params stored by ``params_to_dict()``; every key is required.

    ``what`` starts the messages, e.g. ``"The moving_average params"``.
    """
    specs = param_specs(params_type)
    check_keys(data, [spec.name for spec in specs], what)
    values = {}
    for spec in specs:
        value = data[spec.name]
        if spec.kind == "per_wavelength":
            if not isinstance(value, Mapping):
                raise ValueError(f"{what}: {spec.name} must be an object of wavelength to value")
            value = tuple((_wavelength_key(nm), number) for nm, number in value.items())
        values[spec.name] = value
    return params_type(**values)


def _checked(spec: ParamSpec, value: object) -> object:
    match spec.kind:
        case "number":
            return require_number(value, f"Parameter {spec.name}")
        case "whole":
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"Parameter {spec.name} must be a whole number; got {value!r}")
            return value
        case "boolean":
            if not isinstance(value, bool):
                raise ValueError(f"Parameter {spec.name} must be true or false; got {value!r}")
            return value
        case "choice":
            if value not in spec.choices:
                raise ValueError(
                    f"Parameter {spec.name} must be one of {', '.join(spec.choices)}; got {value!r}"
                )
            return value
        case "per_wavelength":
            return _per_wavelength(spec.name, value)


def _per_wavelength(name: str, value: object) -> PerWavelength:
    items: Iterable[Any] = value.items() if isinstance(value, Mapping) else value
    try:
        pairs = sorted(
            (require_number(nm, f"A {name} wavelength"), require_number(number, f"A {name} value"))
            for nm, number in items
        )
    except TypeError:
        raise ValueError(
            f"Parameter {name} must be (wavelength in nm, value) pairs; got {value!r}"
        ) from None
    for index, (nm, number) in enumerate(pairs):
        if index and nm == pairs[index - 1][0]:
            raise ValueError(f"The {name} for {nm:g} nm is given twice; give it once")
        if not nm > 0 or not number > 0:
            raise ValueError(f"{name} {number:g} at {nm:g} nm: both must be > 0")
    return tuple(pairs)


def _wavelength_key(text: str) -> float:
    try:
        return float(text)
    except ValueError:
        raise ValueError(f'Wavelength key {text!r} is not in nm; write it as "760"') from None
