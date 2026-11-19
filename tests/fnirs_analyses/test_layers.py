"""Every module imports only along the layer table in docs/program/architecture.md (Layers).

A new top-level module or subpackage needs a row in ``ALLOWED`` and the architecture table first.
"""

from __future__ import annotations

import ast

import pytest

from tests.fnirs_analyses.helpers import (
    LAUNCHERS,
    imported_names,
    package_modules,
    top_level_name,
)

PACKAGE = "fnirs_analyses"
_ENGINE_LAYERS = {
    "core",
    "formats",
    "sources",
    "processing",
    "analysis",
    "classify",
    "session",
}

# Which of the package's top-level modules and subpackages each one may import. Imports within the
# same one are always allowed; "" is the package's own __init__.
ALLOWED: dict[str, set[str]] = {
    "": set(),
    "core": set(),
    "formats": {"core"},
    "sources": {"core", "formats"},
    "processing": {"core"},
    "analysis": {"core", "processing"},
    "classify": {"core", "processing", "analysis"},
    "session": _ENGINE_LAYERS - {"session"},
    "app": {"core", "session"},
}

# Third-party packages that only some layers may import. Everything else (the standard library,
# numpy, scipy) may be imported anywhere.
RESTRICTED: dict[str, set[str]] = {
    "PySide6": {"app"},
    "shiboken6": {"app"},
    "pyqtgraph": {"app"},
    "mne_lsl": {"sources"},
    "h5py": {"formats"},
    "scipy.io": {"formats"},
    "sklearn": {"classify"},
    "xgboost": {"classify"},
    "joblib": {"classify"},
    "openpyxl": set(),
    "tools": set(),
    "torch": {"classify"},
    "pyriemann": {"classify"},
    "mne": set(),
    "textual": set(),
    "textual_plotext": set(),
    "fnirs_streaming": set(),
    # The robotic hand: the app drives it; only fnirs_bci talks to the serial port.
    "fnirs_bci": {"app"},
    "serial": set(),
}


def violations(source: str, module: str, is_package: bool = False) -> list[str]:
    """Return a line per import of ``module`` that breaks the layer table."""
    importer = top_level_name(module)
    if importer not in ALLOWED and importer not in LAUNCHERS:
        return [f"{module}: no layer for '{importer}'; add it to architecture.md and to ALLOWED"]
    problems = []
    for line, name in imported_names(ast.parse(source), module, is_package):
        # Even supported launchers must remain usable without repository tooling.
        if name == "tools" or name.startswith("tools."):
            problems.append(f"{module}:{line} imports {name}; runtime must not import tools")
            continue
        if importer in LAUNCHERS:
            continue
        if name == PACKAGE or name.startswith(PACKAGE + "."):
            target = top_level_name(name)
            if target and target != importer and target not in ALLOWED[importer]:
                problems.append(f"{module}:{line} imports {name} (layer '{target}')")
            continue
        for restricted, users in RESTRICTED.items():
            if (name == restricted or name.startswith(restricted + ".")) and importer not in users:
                allowed_in = ", ".join(sorted(users)) or "no layer"
                problems.append(f"{module}:{line} imports {name}, allowed in {allowed_in}")
    return problems


def test_package_follows_the_layer_table() -> None:
    problems = []
    for module, path in package_modules():
        source = path.read_text(encoding="utf-8")
        problems += violations(source, module, is_package=path.name == "__init__.py")

    assert not problems, "\n".join(problems)


@pytest.mark.parametrize(
    ("source", "module"),
    [
        ("from fnirs_analyses.app import main", "fnirs_analyses.core.history"),
        ("from ..app import main", "fnirs_analyses.core.history"),
        ("from fnirs_analyses import classify", "fnirs_analyses.processing.filters"),
        ("import tools.datasets.finger_tapping", "fnirs_analyses.session.session"),
        ("from fnirs_analyses.realtime import channels", "fnirs_analyses.core.channels"),
        ("from PySide6.QtCore import QTimer", "fnirs_analyses.session.runner"),
        ("import pyqtgraph as pg", "fnirs_analyses.core.history"),
        ("from scipy.io import loadmat", "fnirs_analyses.core.recording"),
        ("from scipy import io", "fnirs_analyses.core.recording"),
        ("import fnirs_streaming.record_stream", "fnirs_analyses.formats.snirf"),
        ("from fnirs_bci import HandFollower", "fnirs_analyses.session.session"),
        ("import serial", "fnirs_analyses.app.hand"),
        ("import numpy", "fnirs_analyses.tools"),
    ],
)
def test_violations_are_found(source: str, module: str) -> None:
    assert violations(source, module)


@pytest.mark.parametrize(
    ("source", "module", "is_package"),
    [
        ("from fnirs_analyses.core.history import History", "fnirs_analyses.formats.nirs", False),
        ("from . import history", "fnirs_analyses.core", True),
        ("from .history import History", "fnirs_analyses.core.channels", False),
        ("from fnirs_analyses.session.snapshot import Snapshot", "fnirs_analyses.app.main", False),
        ("from PySide6.QtWidgets import QWidget", "fnirs_analyses.app.main", False),
        ("from scipy.signal import sosfilt", "fnirs_analyses.processing.filters", False),
        ("import fnirs_streaming", "fnirs_analyses.analyses_app", False),
        ("from fnirs_bci import HandFollower", "fnirs_analyses.app.hand", False),
    ],
)
def test_allowed_imports_pass(source: str, module: str, is_package: bool) -> None:
    assert violations(source, module, is_package) == []


# The per-sample methods depend on no standard method: within processing they may import only
# these modules.
PER_SAMPLE_METHODS = tuple(
    f"fnirs_analyses.processing.{name}"
    for name in (
        "optical_density_ts_implementation",
        "beer_lambert_ts_implementation",
        "butterworth_dspfilters",
        "moving_average",
        "exponential_moving_average",
        "linear_detrend",
    )
)
PER_SAMPLE_MAY_IMPORT = tuple(
    f"fnirs_analyses.processing.{name}" for name in ("base", "params", "per_sample")
)


def per_sample_violations(source: str, module: str) -> list[str]:
    """Return a line per import from processing outside ``PER_SAMPLE_MAY_IMPORT``."""
    problems = []
    for line, name in imported_names(ast.parse(source), module, False):
        if not name.startswith("fnirs_analyses.processing."):
            continue
        if not any(
            name == allowed or name.startswith(allowed + ".") for allowed in PER_SAMPLE_MAY_IMPORT
        ):
            problems.append(
                f"{module}:{line} imports {name}; per-sample methods use base, params and "
                "per_sample only"
            )
    return problems


def test_per_sample_methods_import_only_base_params_and_per_sample() -> None:
    modules = dict(package_modules())
    problems = []
    for module in (*PER_SAMPLE_METHODS, "fnirs_analyses.processing.per_sample"):
        problems += per_sample_violations(modules[module].read_text(encoding="utf-8"), module)

    assert not problems, "\n".join(problems)


@pytest.mark.parametrize(
    ("source", "found"),
    [
        ("from fnirs_analyses.processing import filters", True),
        ("from fnirs_analyses.processing.beer_lambert import PRAHL", True),
        ("from .beer_lambert import PRAHL", True),
        ("from fnirs_analyses.processing.base import Method", False),
        ("from .per_sample import processing_rate", False),
        ("from fnirs_analyses.core.channels import ChannelInfo", False),
    ],
)
def test_per_sample_violations_are_found(source: str, found: bool) -> None:
    assert bool(per_sample_violations(source, "fnirs_analyses.processing.moving_average")) == found


def test_package_modules_are_found() -> None:
    found = dict(package_modules())

    assert found[PACKAGE].name == "__init__.py"
    assert found["fnirs_analyses.core"].parent.name == "core"
