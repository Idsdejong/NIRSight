"""fnirs_bci stands alone: it imports neither the fNIRS program nor the repository tools."""

from __future__ import annotations

import ast

from tests.fnirs_analyses.helpers import REPO_ROOT, imported_names

FORBIDDEN = ("fnirs_analyses", "fnirs_streaming", "tools")


def test_fnirs_bci_imports_no_program_and_no_tools() -> None:
    problems = []
    for path in sorted((REPO_ROOT / "src" / "fnirs_bci").rglob("*.py")):
        module = "fnirs_bci." + path.stem
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for line, name in imported_names(tree, module, path.name == "__init__.py"):
            if any(name == root or name.startswith(root + ".") for root in FORBIDDEN):
                problems.append(f"{path.name}:{line} imports {name}")

    assert not problems, "\n".join(problems)
