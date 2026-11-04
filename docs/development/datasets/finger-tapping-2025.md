# Finger tapping 2025 dataset

Used by `tools/datasets/finger_tapping.py` (run discovery, demographics and the marker map
`MARKERS`) and the data tests only.

- 96 channels: 48 pairs at 760 and 850 nm; 3.91 Hz. Files in
  `data/raw/NIRS-FingerTappingDataset_Published2025/Sxx/SxxRy_TRIM.nirs` (SNIRF copies in
  `data/raw/FingerTappingDataset_Published2025/`). The SNIRF copies are converted to
  `data/bids/finger-tapping-2025` and `data/bids/finger-tapping-2025-s25` with
  [`tools.datasets.finger_tapping_to_bids`](../tools.md#dataset-helpers).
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
  - S19 (both runs): initial rest 120 s, final rest under 5 s, condition 2 occurs 15 times. The
    notes file says S18, but S18's baseline is 20 s and S19's is 120.064 s; a `data` test checks
    this.
  - S02R4–R6 and S20: condition 1 is both initial and final rest (30 s each), no condition 8,
    condition 2 occurs 15 times.
  - S25 uses different labels (0–5) and is excluded. Never use S25 for development or replay. It
    was recorded with a NIRSport 2 at 10.17 Hz; every rest has the value 0, and its initial rest
    is 30 s (the notes say 20 s).
  - S15 and S23 have a single run, so they have no held-out run.
- **Run discovery** (`discover_runs(root, *, extension, excluded)`, `find_run(root, subject, run)`):
  `Sxx/` folders and the files in them named `SxxRy_TRIM.nirs` (or with another `extension`), with
  `S` for `R` accepted (`S07S2_TRIM.nirs` is run 2) and any case. Other files and folders are
  ignored, S25 is skipped unless `excluded` says otherwise, and a file whose subject differs from
  its folder's, or a run found twice, is an error. Each `Run` carries the exceptions above that
  apply to it as notes.
- **SNIRF tags.** The S01–S24 files' tags don't describe the participant: `SubjectID` is 1 and `Age`
  30 throughout, `MeasurementDate` is an export date and `MeasurementTime` a time zone name, so
  their `acq_time` is `n/a`.
- **Ages** (`read_ages(root, subjects) -> dict[int, int]`): read the first worksheet of
  `SubjectDemographics.xlsx` with `openpyxl` in read-only/data-only mode. Locate the unique
  `Subject` and `Age` headers; accept case-insensitive S-numbers and positive whole numeric
  ages. Ignore rows with neither subject nor age (the workbook's totals footer). Missing,
  duplicate or invalid requested ages raise `ValueError`; S25 cannot be requested. The engine
  does not read demographics. S01 is 32, S03 is 34.
- Development and replay data: S01R1 (and S01R2 to test a model trained on R1).
