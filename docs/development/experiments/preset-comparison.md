# M10.4: REFERENCE and TS_INSPIRED comparison

Task and results preserved from the implementation plan. Every balanced accuracy here is the per-second score, graded at `e − D` with D = 5 s. Algorithms are defined in
[program methods](../../program/methods.md); export provenance is in the
[TS replication report](../turbosatori/replication.md).

- [x] **M10.4 TS-inspired end to end.**
  - `data` tests use `NIRS-FingerTappingDataset_Published2025` and `data/raw/ts-exports/`, as
    requested by the user (not the earlier Sport2/BIDS source or comparison-data exports).
    S01R1's archived age-30 `TS_INSPIRED` output equals its filtered NTC from sample 78;
    S03R1's no-filter exports at ages 30/34/50 verify the age-dependent conversion.
  - An S01R1 → S01R2 classifier run with `TS_INSPIRED`, session equal to batch. The finger
    tapping dataset's ages come from `datasets.finger_tapping.read_ages(root, subjects)`:
    `openpyxl` reads `SubjectDemographics.xlsx` without modifying it. Missing, duplicate or
    invalid requested ages fail; no implicit age default. S01's classifier uses age 32.
  - Batch: REFERENCE against TS_INSPIRED (four model kinds, S01–S24); the numbers in a note here.
  - Done (2026-10-30): all ten supplied NTC exports match; the full preset at workbook age is
    exactly chunk-invariant. The saved S01R1 LDA model on S01R2 has identical probabilities
    and window ends in batch and headless Session for whole input, single samples, chunks of 7,
    random/empty chunks and a prefix plus the rest; every intermediate prediction prefix is
    checked. Age 32: balanced accuracy 0.7870967741935484, 320 predictions, 305 scored seconds,
    confusion `[[120, 35], [30, 120]]`.
  - Produced by `tools.experiments.compare_presets` (removed in M13.3; in commit `0ccb1cf`). Output:
    `outputs/analyses/2026-10-30_13-29-02_m10-4-presets/` (settings, input hashes and ages,
    features, folds, predictions, results, 352 bundles, overall and per-model paired summaries).
    67 inputs, none rejected; 22 held-out subjects; S15/S23 lack a second run and S25 is excluded.
    352/352 model evaluations succeeded; all 112,224 saved prediction rows and 352 saved bundles
    were checked for completeness. Seed 0, both label schemes, protocol baselines,
    10 s windows / 1 s steps / 5 s delay, mean and slope of filtered HbO/HbR.
  - Mean ± sample SD of balanced accuracy over 22 subjects, in percent. Differences are paired
    TS_INSPIRED minus REFERENCE in percentage points; chance is 50% / 20%. These compare the
    complete presets, not age alone. One seed, no tuning or claim of universal superiority.

    | Task | Model | REFERENCE | TS_INSPIRED | Paired difference |
    | --- | --- | ---: | ---: | ---: |
    | rest vs tapping | LDA | 72.91 ± 12.64 | 71.82 ± 11.19 | −1.09 ± 3.82 |
    | rest vs tapping | SVM | 70.47 ± 12.48 | 70.49 ± 10.30 | +0.02 ± 3.63 |
    | rest vs tapping | Logistic regression | 72.43 ± 11.80 | 71.38 ± 10.98 | −1.05 ± 3.69 |
    | rest vs tapping | XGBoost | 72.30 ± 12.63 | 70.75 ± 12.62 | −1.55 ± 4.89 |
    | which finger | LDA | 30.88 ± 13.08 | 29.27 ± 10.77 | −1.61 ± 9.69 |
    | which finger | SVM | 31.48 ± 16.44 | 27.94 ± 13.52 | −3.55 ± 6.11 |
    | which finger | Logistic regression | 31.45 ± 15.77 | 27.64 ± 13.12 | −3.82 ± 6.15 |
    | which finger | XGBoost | 27.15 ± 13.66 | 25.64 ± 13.38 | −1.52 ± 8.85 |

  - Validation: ruff clean; 1,247 tests verified (full suite including data, plus the final
    frozen-score regression). Five environment-dependent failures
    (local LSL blocked by the sandbox; provenance tests need temporary folders outside Git)
    passed when rerun with normal network/temp access. No processing-engine changes required.
