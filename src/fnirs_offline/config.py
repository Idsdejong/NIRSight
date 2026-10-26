"""Configuration and dataset metadata for offline experiments."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

DATA_ROOT = Path("data/FingerTappingDataset_Published2025")
FINGER_NAMES = ["thumb", "index", "middle", "ring", "little"]

STANDARD_TRIGGER_MAP: Mapping[int, int] = MappingProxyType(
    {trigger: trigger - 3 for trigger in range(3, 8)}
)
S25_TRIGGER_MAP: Mapping[int, int] = MappingProxyType(
    {trigger: trigger - 1 for trigger in range(1, 6)}
)
STANDARD_REST_TRIGGERS = frozenset({1, 2, 8})
S25_REST_TRIGGERS = frozenset({0})

# Rounded values reported for the published SNIRF recordings.
STANDARD_SFREQ = 3.9063
TARGET_SFREQ = STANDARD_SFREQ
S25_SFREQ = 10.1725
S25_SUBJECT_ID = "S25"


@dataclass(frozen=True, slots=True)
class SubjectInfo:
    """All run-level information needed to load one participant."""

    subject_id: str
    run_files: tuple[Path, ...]
    sfreq: float
    trigger_map: Mapping[int, int]
    rest_triggers: frozenset[int]
    notes: str = ""

    @property
    def is_s25(self) -> bool:
        return self.subject_id == S25_SUBJECT_ID
