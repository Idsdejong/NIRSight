"""The package knows trigger values only: dataset words appear only in datasets/ and launchers."""

from __future__ import annotations

import re

from tests.fnirs_analyses.helpers import LAUNCHERS, package_modules, top_level_name

DATASET_WORDS = re.compile(r"thumb|finger|tapping", re.IGNORECASE)
ALLOWED_IN = LAUNCHERS | {"datasets"}


def test_no_dataset_words_outside_datasets_and_launchers() -> None:
    hits = []
    for module, path in package_modules():
        if top_level_name(module) in ALLOWED_IN:
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if DATASET_WORDS.search(line):
                hits.append(f"{module}:{number}: {line.strip()}")

    assert not hits, "dataset words belong in datasets/ or protocols/*.json:\n" + "\n".join(hits)
