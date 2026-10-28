"""Provenance of trained models and batch runs: the hash of an input file and the git commit."""

from __future__ import annotations

import hashlib
import os
import subprocess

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
    try:
        result = subprocess.run(
            ["git", "-C", os.fspath(repo_root), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT_SECONDS,
            check=False,
        )
    except OSError, subprocess.TimeoutExpired:
        return None
    commit = result.stdout.strip()
    if result.returncode != 0 or len(commit) != 40:
        return None
    return commit
