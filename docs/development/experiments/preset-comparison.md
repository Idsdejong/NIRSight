# M10.4: REFERENCE and TS_INSPIRED comparison

Task and results from the implementation plan. Every balanced accuracy here is trial-locked, its mean
over t = 1–10 s since each marker's onset, the number the app shows. Algorithms are defined in
[program methods](../../program/methods.md); export provenance is in the
[TS replication report](../turbosatori/replication.md).

- **Run:** 2026-11-04, at `0887a0c`.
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
  - S01R1 → S01R2 with LDA at age 32: mean 0.690, and 0.700, 0.767 and 0.600 at t = 3, 6
    and 10 s, over 30 trials, with 22 of 30 blocks right. A session replay of it equals
    the scoring path exactly.
  - 67 runs, none rejected; 22 subjects with a held-out run; S15/S23 lack a second run and S25 is in
    a dataset of its own. 352 model evaluations, all with a score. Seed 0, both label schemes, the
    baseline from the markers, 10 s windows / 1 s steps, no label delay in training, mean and slope
    of filtered HbO/HbR. Each subject trains on every run before the last and is tested on the last.
  - Mean ± sample SD of balanced accuracy over 22 subjects, in percent. Differences are paired
    TS_INSPIRED minus REFERENCE in percentage points, with the subjects better / worse and an
    uncorrected two-sided Wilcoxon p; chance is 50% / 20%. These compare the complete presets, not age
    alone. One seed, no tuning or claim of universal superiority. Every block lasts 10 s, so the scores
    may partly reflect the blocks' timing ([limitations](limitations.md)).

    | Task | Model | REFERENCE | TS_INSPIRED | Paired difference | Better / worse | p |
    | --- | --- | ---: | ---: | ---: | ---: | ---: |
    | rest vs tapping | LDA | 71.5 ± 10.5 | 68.2 ± 9.9 | −3.3 ± 4.5 | 4 / 17 | 0.002 |
    | rest vs tapping | SVM | 70.1 ± 9.3 | 66.4 ± 9.4 | −3.6 ± 4.2 | 5 / 17 | 0.001 |
    | rest vs tapping | Logistic regression | 70.6 ± 9.7 | 67.8 ± 9.2 | −2.9 ± 4.1 | 5 / 17 | 0.003 |
    | rest vs tapping | XGBoost | 65.9 ± 9.9 | 63.4 ± 9.3 | −2.5 ± 4.1 | 5 / 17 | 0.009 |
    | which finger | LDA | 30.5 ± 13.9 | 27.5 ± 12.1 | −3.0 ± 8.9 | 9 / 13 | 0.072 |
    | which finger | SVM | 30.5 ± 13.0 | 26.9 ± 13.0 | −3.6 ± 8.5 | 6 / 16 | 0.057 |
    | which finger | Logistic regression | 30.7 ± 12.8 | 26.4 ± 13.2 | −4.3 ± 6.2 | 3 / 17 | 0.003 |
    | which finger | XGBoost | 27.5 ± 12.8 | 24.0 ± 11.5 | −3.5 ± 9.2 | 8 / 13 | 0.095 |

  - For rest vs tapping, TS_INSPIRED is lower with all four models, by 2.5–3.6 points
    (paired SD 4.1–4.5; lower in 17 of 22 subjects each). For which finger the differences
    point the same way, and only logistic regression's has a small p.
  - Validation: six of the 352 combinations were replayed in a headless session, with predictions
    and trial curves equal to the scoring path's exactly. A second run printed the same output. Ruff
    is clean and the whole suite passes, `data` tests included.
