"""Export a recording's optode positions as a reusable montage JSON file."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from fnirs_analyses.core.montage import save_montage
from fnirs_analyses.formats import montage_from_recording

REPO_ROOT = Path(__file__).resolve().parents[2]

# EDIT THESE CONSTANTS
FILE = REPO_ROOT / "data/NIRS-FingerTappingDataset_Published2025/S01/S01R1_TRIM.nirs"
OUTPUT = REPO_ROOT / "montages/finger_tapping_2025.json"
NAME = "Finger tapping 2025"
OVERWRITE = False


def main() -> int:
    """Export FILE to OUTPUT, refusing replacement unless OVERWRITE is True."""
    try:
        if OUTPUT.exists() and not OVERWRITE:
            raise ValueError(f"{OUTPUT} exists; set OVERWRITE = True to replace it")
        montage = replace(montage_from_recording(FILE), name=NAME)
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        save_montage(montage, OUTPUT)
    except (OSError, ValueError) as error:
        print(f"error: {error}")
        return 1
    print(f"Wrote {OUTPUT}: {len(montage.pairs)} pairs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
