"""Provenance of trained models and batch runs: the hash of an input file, the git commit, whether
the working tree has changes, and package versions."""

from __future__ import annotations

import hashlib
import os
import subprocess
from collections.abc import Sequence
from importlib import metadata

GIT_TIMEOUT_SECONDS = 5.0
_BLOCK_BYTES = 1 << 20


def file_sha256(path: str | os.PathLike[str]) -> str:
    """Return the SHA-256 of the file's bytes as 64 lowercase hex characters."""
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        while block := file.read(_BLOCK_BYTES):
            digest.update(block)
    return digest.hexdigest()


def git_commit(repo_root: str | os.PathLike[str]) -> str | None:
    """Return ``git -C repo_root rev-parse HEAD``: 40 hex characters, or None when git, the
    repository or a commit is unavailable, or git takes longer than 5 s."""
    output = _git(repo_root, "rev-parse", "HEAD")
    if output is None:
        return None
    commit = output.strip()
    return commit if len(commit) == 40 else None


def git_dirty(repo_root: str | os.PathLike[str]) -> bool | None:
    """Return whether the working tree has uncommitted changes to tracked files; None when git
    or the repository is unavailable, or git takes longer than 5 s."""
    output = _git(repo_root, "status", "--porcelain", "--untracked-files=no")
    return None if output is None else bool(output.strip())


def package_versions(names: Sequence[str]) -> dict[str, str | None]:
    """Return the installed version of each distribution, None for one not installed."""
    versions: dict[str, str | None] = {}
    for name in names:
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = None
    return versions


def _git(repo_root: str | os.PathLike[str], *args: str) -> str | None:
    """Return the output of ``git -C repo_root args``; None when it fails or takes over 5 s."""
    try:
        result = subprocess.run(
            ["git", "-C", os.fspath(repo_root), *args],
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT_SECONDS,
            check=False,
        )
    except OSError, subprocess.TimeoutExpired:
        return None
    return result.stdout if result.returncode == 0 else None
