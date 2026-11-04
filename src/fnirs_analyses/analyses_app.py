"""
Entry point
"""

from __future__ import annotations

import logging
from pathlib import Path

from fnirs_analyses.app.main import run_app
from fnirs_analyses.app.tabs.base import AppFolders

REPO_ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    return run_app(AppFolders(REPO_ROOT / "data"))


if __name__ == "__main__":
    raise SystemExit(main())
