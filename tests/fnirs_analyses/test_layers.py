"""Every module imports only along the layer table in docs/plan.md (Layers).

A new top-level module or subpackage needs a row in ``ALLOWED`` (and in the plan's table) first.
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
_BELOW_BATCH = {
    "core",
    "formats",
    "sources",
    "processing",
    "analysis",
    "classify",
    "session",
    "recorder",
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
    "datasets": {"core", "formats"},
    "session": _BELOW_BATCH - {"session"},
    "recorder": {"core", "formats", "sources", "processing", "analysis", "classify"},
    "batch": _BELOW_BATCH | {"datasets"},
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
    "torch": {"classify"},
    "mne": set(),
    "textual": set(),
    "textual_plotext": set(),
    "fnirs_offline": set(),
    "fnirs_streaming": set(),
}


def violations(source: str, module: str, is_package: bool = False) -> list[str]:
    """Return a line per import of ``module`` that breaks the layer table."""
    importer = top_level_name(module)
    if importer in LAUNCHERS:
        return []
    if importer not in ALLOWED:
        return [f"{module}: no layer for '{importer}'; add it to plan.md and to ALLOWED"]
    problems = []
    for line, name in imported_names(ast.parse(source), module, is_package):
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
        ("import fnirs_analyses.datasets.finger_tapping", "fnirs_analyses.session.session"),
        ("from fnirs_analyses.realtime import channels", "fnirs_analyses.core.channels"),
        ("from PySide6.QtCore import QTimer", "fnirs_analyses.session.runner"),
        ("import pyqtgraph as pg", "fnirs_analyses.core.history"),
        ("from scipy.io import loadmat", "fnirs_analyses.core.recording"),
        ("from scipy import io", "fnirs_analyses.core.recording"),
        ("import fnirs_streaming.record_stream", "fnirs_analyses.formats.snirf"),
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
        ("from fnirs_analyses.datasets import finger_tapping", "fnirs_analyses.batch", False),
        ("import fnirs_streaming", "fnirs_analyses.analyses_app", False),
    ],
)
def test_allowed_imports_pass(source: str, module: str, is_package: bool) -> None:
    assert violations(source, module, is_package) == []


# TS's methods (processing/ts/) depend on no standard method: within processing they may import
# only these modules and themselves.
TS_PACKAGE = "fnirs_analyses.processing.ts"
TS_MAY_IMPORT = ("fnirs_analyses.processing.base", "fnirs_analyses.processing.params", TS_PACKAGE)


def ts_violations(source: str, module: str, is_package: bool = False) -> list[str]:
    """Return a line per import of a TS module from processing outside ``TS_MAY_IMPORT``."""
    problems = []
    for line, name in imported_names(ast.parse(source), module, is_package):
        if not name.startswith("fnirs_analyses.processing."):
            continue
        if not any(name == allowed or name.startswith(allowed + ".") for allowed in TS_MAY_IMPORT):
            problems.append(f"{module}:{line} imports {name}; TS methods use base and params only")
    return problems


def test_ts_methods_import_only_core_base_and_params() -> None:
    problems = []
    for module, path in package_modules():
        if module == TS_PACKAGE or module.startswith(TS_PACKAGE + "."):
            source = path.read_text(encoding="utf-8")
            problems += ts_violations(source, module, is_package=path.name == "__init__.py")

    assert not problems, "\n".join(problems)


@pytest.mark.parametrize(
    ("source", "found"),
    [
        ("from fnirs_analyses.processing import filters", True),
        ("from fnirs_analyses.processing.beer_lambert import PRAHL", True),
        ("from ..beer_lambert import PRAHL", True),
        ("from fnirs_analyses.processing.base import Method", False),
        ("from .common import ts_rate", False),
        ("from fnirs_analyses.core.channels import ChannelInfo", False),
    ],
)
def test_ts_violations_are_found(source: str, found: bool) -> None:
    assert bool(ts_violations(source, "fnirs_analyses.processing.ts.moving_average")) == found


def test_package_modules_are_found() -> None:
    found = dict(package_modules())

    assert found[PACKAGE].name == "__init__.py"
    assert found["fnirs_analyses.core"].parent.name == "core"
