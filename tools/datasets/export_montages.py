"""Write the first position presets into ``data/montages/``: a subject's ``optodes.tsv`` and
``coordsystem.json`` of the finger-tapping-2025 and Sport2 datasets, as ``<name>_optodes.tsv``
and ``<name>_coordsystem.json``.

Session's Positions card opens its file picker there (``AppFolders.montages``). ``data/`` is
git-ignored, so the presets are made from the local datasets; one that is missing is skipped
with a note. An existing preset is replaced.

Run: ``uv run python -m tools.datasets.export_montages``.
"""

from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# EDIT THESE CONSTANTS
BIDS = ROOT / "data" / "bids"
OUTPUT = ROOT / "data" / "montages"
PRESETS = {  # preset name: a subject's optodes.tsv in a dataset
    "finger-tapping-2025": BIDS / "finger-tapping-2025/sub-01/nirs/sub-01_optodes.tsv",
    "sport2": BIDS / "sport2/sub-Sub1/nirs/sub-Sub1_optodes.tsv",
}


def export_preset(optodes: Path, output: Path, name: str) -> tuple[Path, Path]:
    """Copy ``optodes`` and the ``coordsystem.json`` beside it into ``output`` as the preset
    ``name``; return the two new files."""
    coordsystem = optodes.with_name(optodes.name.removesuffix("optodes.tsv") + "coordsystem.json")
    if not coordsystem.is_file():
        raise FileNotFoundError(f"{optodes.name} has no {coordsystem.name} next to it")
    output.mkdir(parents=True, exist_ok=True)
    written = (output / f"{name}_optodes.tsv", output / f"{name}_coordsystem.json")
    shutil.copyfile(optodes, written[0])
    shutil.copyfile(coordsystem, written[1])
    return written


def main() -> int:
    for name, optodes in PRESETS.items():
        if not optodes.is_file():
            print(f"{name}: skipped, no {optodes.relative_to(ROOT)}")
            continue
        tsv, _ = export_preset(optodes, OUTPUT, name)
        print(f"{name}: {tsv.relative_to(ROOT)} and its coordsystem.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
