"""Repository tools may use the runtime; installed program modules never depend on tools."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from tests.fnirs_analyses.helpers import REPO_ROOT, imported_names
from tests.fnirs_analyses.test_layers import violations

TOOL_IMPORTS = {
    "": set(),
    "datasets": set(),
    "turbosatori": {"datasets"},
    "diagnostics": {"datasets", "turbosatori"},
    "training": {"datasets"},
    "experiments": {"datasets", "training"},
    "figures": {"datasets", "training", "experiments"},
}


def modules(folder: Path) -> list[tuple[str, Path]]:
    """Return dotted module names and source files below a package root."""
    result = []
    for path in sorted(folder.rglob("*.py")):
        parts = path.relative_to(folder.parent).with_suffix("").parts
        if parts[-1] == "__init__":
            parts = parts[:-1]
        result.append((".".join(parts), path))
    return result


def test_no_program_package_imports_repository_tools() -> None:
    problems = []
    for folder in (REPO_ROOT / "src").iterdir():
        if not folder.is_dir():
            continue
        for module, path in modules(folder):
            for line, name in imported_names(
                ast.parse(path.read_text(encoding="utf-8")), module, path.name == "__init__.py"
            ):
                if name == "tools" or name.startswith("tools."):
                    problems.append(f"{module}:{line} imports {name}")
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize(
    "module",
    (
        "fnirs_analyses.classify.model",
        "fnirs_analyses.analyses_app",
        "fnirs_analyses.replay_headless",
    ),
)
@pytest.mark.parametrize(
    "source",
    ("import tools", "from tools.datasets import finger_tapping", "from tools import turbosatori"),
)
def test_tool_import_guard_includes_runtime_launchers(module: str, source: str) -> None:
    assert violations(source, module)


def test_tool_layers_and_dataset_boundary() -> None:
    problems = []
    for module, path in modules(REPO_ROOT / "tools"):
        category = module.split(".")[1] if "." in module else ""
        assert category in TOOL_IMPORTS, f"Document the new tool category {category}"
        allowed = TOOL_IMPORTS[category] | {category}
        for line, name in imported_names(
            ast.parse(path.read_text(encoding="utf-8")), module, path.name == "__init__.py"
        ):
            top = name.split(".")[0]
            if name.startswith("tools.") and name.split(".")[1] not in allowed:
                problems.append(f"{module}:{line} imports {name}")
            if top in {"fnirs_streaming"}:
                problems.append(f"{module}:{line} imports legacy/transport code {name}")
            if top in {"PySide6", "pyqtgraph", "shiboken6"} and category != "diagnostics":
                problems.append(f"{module}:{line} imports GUI dependency {name}")
    assert not problems, "\n".join(problems)
