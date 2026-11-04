"""The Sport2 dataset's fixed protocol: one run of five rounds, each one tap per finger.

A *round* is one group of five taps with the rests after them, here and in the experiment records.
The program's scoring has its own word, a *block*: the stretch one marker starts. Sport2's marker
names are the finger-tapping dataset's (``finger_tapping.MARKERS``), so its label schemes are too.
"""

from __future__ import annotations

TAPS_PER_ROUND = 5
CALIBRATION_ROUNDS = 3  # rounds 1–3 calibrate; rounds 4 and 5 are the test

# The tap order, identical for every subject: round 5 breaks the predecessor pattern of the others.
ROUNDS = (
    ("thumb", "index", "middle", "ring", "little"),
    ("index", "middle", "ring", "little", "thumb"),
    ("middle", "ring", "little", "thumb", "index"),
    ("ring", "little", "thumb", "index", "middle"),
    ("little", "ring", "middle", "index", "thumb"),
)
