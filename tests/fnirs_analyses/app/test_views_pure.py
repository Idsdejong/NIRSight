"""View models and the theme stay pure: no module under app/views/, and not app/theme.py, imports
Qt, directly or through what it imports."""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

from tests.fnirs_analyses.helpers import REPO_ROOT, imported_names, package_modules

QT = ("PySide6", "shiboken6", "pyqtgraph")


def pure_modules() -> list[tuple[str, Path]]:
    return [
        (module, path)
        for module, path in package_modules()
        if module == "fnirs_analyses.app.theme"
        or module == "fnirs_analyses.app.views"
        or module.startswith("fnirs_analyses.app.views.")
    ]


def test_the_pure_modules_are_found() -> None:
    names = [module for module, _ in pure_modules()]

    assert "fnirs_analyses.app.theme" in names
    assert "fnirs_analyses.app.views.header" in names
    assert {
        "fnirs_analyses.app.views.signals",
        "fnirs_analyses.app.views.quality",
        "fnirs_analyses.app.views.pairs",
        "fnirs_analyses.app.views.plot",
    } <= set(names)


def test_view_modules_import_no_qt() -> None:
    problems = []
    for module, path in pure_modules():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for line, name in imported_names(tree, module, path.name == "__init__.py"):
            if name.split(".")[0] in QT:
                problems.append(f"{module}:{line} imports {name}")

    assert not problems, "\n".join(problems)


def test_importing_the_view_modules_loads_no_qt() -> None:
    imports = "; ".join(f"import {module}" for module, _ in pure_modules())
    check = (
        f"import sys; {imports}; print(sorted(m for m in sys.modules if m.split('.')[0] in {QT!r}))"
    )

    result = subprocess.run(
        [sys.executable, "-c", check],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        check=True,
    )

    assert result.stdout.strip() == "[]"
