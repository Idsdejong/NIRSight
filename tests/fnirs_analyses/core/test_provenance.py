"""Tests for core/provenance.py: file hashes and the git commit."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from fnirs_analyses.core.provenance import file_sha256, git_commit
from tests.fnirs_analyses.helpers import REPO_ROOT


def test_the_hash_of_a_file(tmp_path: Path) -> None:
    path = tmp_path / "run.nirs"
    content = bytes(range(256)) * 5000
    path.write_bytes(content)

    assert file_sha256(path) == hashlib.sha256(content).hexdigest()


def test_the_commit_of_the_repository() -> None:
    commit = git_commit(REPO_ROOT)

    assert commit is None or re.fullmatch(r"[0-9a-f]{40}", commit)


def test_no_commit_outside_a_repository(tmp_path: Path) -> None:
    assert git_commit(tmp_path) is None
