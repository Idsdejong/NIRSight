# Finger tapping 2025 dataset

Used by `tools/datasets/finger_tapping.py`, `protocols/finger_tapping_2025.json` and the training
scripts only.

- 96 channels: 48 pairs at 760 and 850 nm; 3.91 Hz. Files in
  `data/NIRS-FingerTappingDataset_Published2025/Sxx/SxxRy_TRIM.nirs` (SNIRF copies in
  `data/FingerTappingDataset_Published2025/`).
- The SNIRF copies' metadata include `SatoriVersion` 204.
  - They hold the 96 RAW columns plus dOD, HbO and HbR columns (288 in all; `dataType` 99999 with
    a label).
  - Their raw data equal the `.nirs` files exactly.
  - Their onsets are exact (20.0 s), while `.nirs` snaps them to samples (19.968 s), up to 0.128 s
    apart.
- S01R1 has optode distances of 25.9–40.2 mm (S1_D1: 34.2 mm).
- Conditions: 1 initial rest 20 s (`baseline`), 2 rest 10 s ×16 (`rest`), 3–7 thumb, index,
  middle, ring, little 10 s ×3 each (`task`, group `tapping`), 8 final rest 20 s (`ignore`).
- Exceptions (`Experimental notes.txt`, corrected where the files disagree):
  - S19 (both runs): initial rest 120 s, final rest under 5 s. The notes file says S18, but S18's
    baseline is 20 s and S19's is 120.064 s; a `data` test checks this.
  - S02R4–R6 and S20: condition 1 is both initial and final rest (30 s each), no condition 8,
    condition 2 occurs 15 times.
  - S25 uses different labels (0–5) and is excluded. Never use S25 for development or replay.
  - S15 and S23 have a single run and are dropped from per-subject schemes.
- **Run discovery** (`discover_runs(root)`, `find_run(root, subject, run)`): `Sxx/` folders and
  the files in them named `SxxRy_TRIM.nirs`, with `S` for `R` accepted (`S07S2_TRIM.nirs` is run 2)
  and any case. Other files and folders are ignored, S25 is skipped, and a file whose subject
  differs from its folder's, or a run found twice, is an error. Each `Run` carries the exceptions
  above that apply to it as notes.
- **Label schemes** (`LABEL_SCHEMES`, plain data): rest vs tapping = {rest: [rest], tapping:
  [tapping]}; which finger = {thumb, index, middle, ring, little}, one label each.
  `Task.from_scheme` turns one into a task.
- **Ages** (`read_ages(root, subjects) -> dict[int, int]`): read the first worksheet of
  `SubjectDemographics.xlsx` with `openpyxl` in read-only/data-only mode. Locate the unique
  `Subject` and `Age` headers; accept case-insensitive S-numbers and positive whole numeric
  ages. Ignore rows with neither subject nor age (the workbook's totals footer). Missing,
  duplicate or invalid requested ages raise `ValueError`; S25 cannot be requested. Batch
  launchers pass the ages explicitly into `BatchRun`; the engine does not read demographics.
  S01 is 32, S03 is 34. Standalone training and Session still take explicit age settings.
- Development and replay data: S01R1 (and S01R2 to test a model trained on R1).
