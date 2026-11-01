# Runtime validation record

Historical measurements from M8; test counts and timings describe that validation run,
not a new run performed during the documentation migration.

**M8 verification:** Ruff is clean. The complete local suite passed 977 tests, including LSL,
data, layer, purity and dataset-free checks; the final formats/live-control checks passed 35.
The app drive runs the unmodified replay_stream.py as a separate hidden process, connects through
Session, applies the exported montage, starts recording at 5.1 s (including all earlier samples),
freezes at 35.1 s while live data reaches 38.1 s, resumes and stops at 42.2 s. All 166 samples
replay, and all 13 predictions match predictions.csv exactly. Session and transport screenshots
were visually checked. Maximum live event-loop gap: 49.4 ms (target < 50 ms), including the first
Signals render; screenshot capture and deliberate source opening are measured separately.
Connect took 1 037 ms: the installed mne-lsl open_stream pauses 0.5 s per inlet. It uses the planned
GUI wait cursor, so the < 50 ms live-update target does not apply during this deliberate action.
