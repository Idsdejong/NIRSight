# M10.4: REFERENCE and TS_INSPIRED comparison

Task and results from the implementation plan. Every balanced accuracy here is trial-locked, its mean
over t = 1–10 s since each marker's onset, the number the app shows. Algorithms are defined in
[program methods](../../program/methods.md); export provenance is in the
[TS replication report](../turbosatori/replication.md).

- **Run:** 2026-11-04, at `6911882`.
- **Command:** `uv run python -m tools.experiments.last_run_held_out_finger_tapping` (about 2 minutes).
- **Output:** the console only. The models stay in a temporary folder.

- [x] **M10.4 TS-inspired end to end.**
  - `data` tests use `NIRS-FingerTappingDataset_Published2025` and `data/raw/ts-exports/`, as
    requested by the user (not the earlier Sport2/BIDS source or comparison-data exports).
    S01R1's archived age-30 `TS_INSPIRED` output equals its filtered NTC from sample 78;
    S03R1's no-filter exports at ages 30/34/50 verify the age-dependent conversion.
  - An S01R1 → S01R2 classifier run with `TS_INSPIRED`, session equal to the scoring path. The
    finger tapping dataset's ages come from `datasets.finger_tapping.read_ages(root, subjects)`:
    `openpyxl` reads `SubjectDemographics.xlsx` without modifying it. Missing, duplicate or
    invalid requested ages fail; no implicit age default. S01's classifier uses age 32.
  - REFERENCE against TS_INSPIRED (four model kinds, S01–S24); the numbers in a note here.
  - Checked on 2026-10-30: all ten supplied NTC exports match; the full preset at workbook age is
    exactly chunk-invariant. The saved S01R1 LDA model on S01R2 had identical probabilities
    and window ends in batch and headless session for whole input, single samples, chunks of 7,
    random/empty chunks and a prefix plus the rest; every intermediate prediction prefix was
    checked.
  - S01R1 → S01R2 with LDA at age 32: mean 0.480, and 0.167, 0.500 and 0.933 at t = 3, 6
    and 10 s, over 30 trials, with 11 of 30 blocks right. A session replay of it equals
    the scoring path exactly.
  - 67 runs, none rejected; 22 subjects with a held-out run; S15/S23 lack a second run and S25 is in
    a dataset of its own. 352 model evaluations, all with a score. Seed 0, both label schemes, the
    baseline from the markers, 10 s windows / 1 s steps, a 5 s label delay in training, mean and slope
    of filtered HbO/HbR. Each subject trains on every run before the last and is tested on the last.
  - Mean ± sample SD of balanced accuracy over 22 subjects, in percent. Differences are paired
    TS_INSPIRED minus REFERENCE in percentage points, with the subjects better / worse and an
    uncorrected two-sided Wilcoxon p; chance is 50% / 20%. These compare the complete presets, not age
    alone. One seed, no tuning or claim of universal superiority. The models lag their blocks by about
    5 s, so the rest-vs-tapping means sit near chance ([limitations](limitations.md)).

    | Task | Model | REFERENCE | TS_INSPIRED | Paired difference | Better / worse | p |
    | --- | --- | ---: | ---: | ---: | ---: | ---: |
    | rest vs tapping | LDA | 51.8 ± 7.8 | 51.7 ± 6.9 | −0.1 ± 3.4 | 12 / 10 | 0.974 |
    | rest vs tapping | SVM | 51.0 ± 7.0 | 50.2 ± 6.4 | −0.8 ± 2.7 | 8 / 13 | 0.164 |
    | rest vs tapping | Logistic regression | 51.4 ± 7.1 | 51.4 ± 6.7 | +0.1 ± 2.4 | 12 / 9 | 0.917 |
    | rest vs tapping | XGBoost | 53.7 ± 6.9 | 52.3 ± 7.0 | −1.4 ± 3.4 | 6 / 14 | 0.035 |
    | which finger | LDA | 29.2 ± 8.0 | 29.0 ± 10.9 | −0.2 ± 7.8 | 11 / 11 | 0.745 |
    | which finger | SVM | 28.8 ± 11.5 | 25.9 ± 9.4 | −2.9 ± 7.4 | 7 / 15 | 0.121 |
    | which finger | Logistic regression | 29.6 ± 10.3 | 26.6 ± 10.4 | −3.0 ± 6.4 | 7 / 15 | 0.025 |
    | which finger | XGBoost | 25.3 ± 12.3 | 23.2 ± 9.3 | −2.1 ± 10.5 | 10 / 9 | 0.494 |

  - Validation: six of the 352 combinations were replayed in a headless session, with predictions
    and trial curves equal to the scoring path's exactly. A second run printed the same output. Ruff
    is clean and the whole suite passes, `data` tests included.
