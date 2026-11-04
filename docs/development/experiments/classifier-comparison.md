# M9: classifier comparison

Each subject's last run held out: a model trained on every run before it and tested on it, for four
models and two label schemes. Every balanced accuracy here is trial-locked: at `t` s since each
marker's onset, a trial takes the latest prediction with end ≤ onset + t. "Mean" is its mean over
t = 1–10 s, the number the app shows. The models are trained with a 5 s label delay, so they lag
their blocks by about 5 s, and the mean of a rest-vs-tapping model sits near chance
([limitations](limitations.md)). The [limitations](limitations.md) also explain subject variation
and rest-decay effects.

- **Run:** 2026-11-04, at `6911882`.
- **Command:** `uv run python -m tools.experiments.last_run_held_out_finger_tapping` (about 2 minutes).
- **Output:** the console only. The models stay in a temporary folder.

## Setup

| | |
|---|---|
| Data | `data/bids/finger-tapping-2025`, S01–S24: 67 runs, 22 subjects with a held-out run. S15 and S23 have one run. S25 is in a dataset of its own and isn't read. |
| Split | Training on every run before the subject's last, the test on the last. |
| Classes | Rest vs tapping (chance 0.50) and which finger (chance 0.20). |
| Signal | The Reference preset of the dataset's settings, baseline from the markers. |
| Input | Mean and slope of filtered HbO and HbR per pair; 10 s windows every 1 s. |
| Training | Labels at `e − D` with D = 5 s, seed 0. D plays no part in the scores. |
| Models | `shrinkage_lda`, `svm`, `logistic_regression` and `xgboost` as in [the tools](../tools.md#training-and-evaluation). |
| Statistics | Mean and sample SD over subjects; paired differences per subject with a two-sided Wilcoxon signed-rank p, exploratory and uncorrected. |

## S01–S03

Rest vs tapping, the mean over t = 1–10 s:

- S01: LDA 0.440, SVM 0.450, logistic regression 0.427, XGBoost 0.477.
- S02: LDA 0.511, SVM 0.531, logistic regression 0.514, XGBoost 0.460.
- S03: LDA 0.457, SVM 0.447, logistic regression 0.477, XGBoost 0.603.

Which finger (chance 0.20): 0.207–0.440.

## Full dataset comparison

Rest vs tapping, over 22 subjects:

| Model | Mean ± SD | Range | t = 3 s | t = 6 s | t = 10 s | Blocks right |
|---|---:|---:|---:|---:|---:|---:|
| LDA | 0.518 ± 0.078 | 0.383–0.653 | 0.255 | 0.581 | 0.839 | 0.523 |
| SVM | 0.510 ± 0.070 | 0.373–0.650 | 0.258 | 0.569 | 0.807 | 0.513 |
| Logistic regression | 0.514 ± 0.071 | 0.370–0.643 | 0.260 | 0.584 | 0.830 | 0.525 |
| XGBoost | 0.537 ± 0.069 | 0.407–0.697 | 0.281 | 0.609 | 0.819 | 0.572 |

| Model minus SVM | Mean ± SD | Better | Worse | Wilcoxon p |
|---|---:|---:|---:|---:|
| LDA | +0.008 ± 0.033 | 14 | 8 | 0.256 |
| Logistic regression | +0.004 ± 0.016 | 14 | 7 | 0.230 |
| XGBoost | +0.027 ± 0.071 | 16 | 6 | 0.080 |

Which finger (chance 0.20), over 22 subjects:

| Model | Mean ± SD | Range | t = 3 s | t = 6 s | t = 10 s | Blocks right |
|---|---:|---:|---:|---:|---:|---:|
| LDA | 0.292 ± 0.080 | 0.147–0.447 | 0.276 | 0.315 | 0.288 | 0.306 |
| SVM | 0.288 ± 0.115 | 0.033–0.533 | 0.300 | 0.282 | 0.309 | 0.297 |
| Logistic regression | 0.296 ± 0.103 | 0.107–0.480 | 0.288 | 0.324 | 0.297 | 0.300 |
| XGBoost | 0.253 ± 0.123 | 0.007–0.600 | 0.252 | 0.252 | 0.270 | 0.255 |

| Model minus SVM | Mean ± SD | Better | Worse | Wilcoxon p |
|---|---:|---:|---:|---:|
| LDA | +0.004 ± 0.080 | 12 | 10 | 0.897 |
| Logistic regression | +0.008 ± 0.053 | 14 | 8 | 0.291 |
| XGBoost | −0.035 ± 0.102 | 8 | 13 | 0.164 |

No model differs clearly from the SVM on the mean, in either scheme. The curves rise with the time
since onset for rest vs tapping, from 0.255–0.281 at 3 s to 0.807–0.839 at 10 s; for which finger they stay flat.

## Validation

Six of the 352 combinations (five from the seed, and S01's TS-inspired LDA) were replayed in a
headless session, and the session's predictions and trial curves equal the scoring path's exactly. A
second run printed the same output. Ruff is clean and the whole suite passes, `data` tests included.
The app GUI was not driven: the session it runs on was checked instead.
