# M9: classifier comparison

Each subject's last run held out: a model trained on every run before it and tested on it, for four
models and two label schemes. Every balanced accuracy here is trial-locked: at `t` s since each
marker's onset, a trial takes the latest prediction with end ≤ onset + t. "Mean" is its mean over
t = 1–10 s, the number the app shows. The models are trained with no label delay, so a window takes
the class at its end and a model switches near each onset. Every block lasts 10 s, so t = 10 s is the
next onset, and the scores may partly reflect the blocks' timing. The [limitations](limitations.md)
explain this, subject variation and rest-decay effects.

- **Run:** 2026-11-04, at `0887a0c`.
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
| Training | Labels at `e − D` with D = 0 s, seed 0. |
| Models | `shrinkage_lda`, `svm`, `logistic_regression` and `xgboost` as in [the tools](../tools.md#training-and-evaluation). |
| Statistics | Mean and sample SD over subjects; paired differences per subject with a two-sided Wilcoxon signed-rank p, exploratory and uncorrected. |

## S01–S03

Rest vs tapping, the mean over t = 1–10 s:

- S01: LDA 0.717, SVM 0.713, logistic regression 0.693, XGBoost 0.657.
- S02: LDA 0.803, SVM 0.775, logistic regression 0.795, XGBoost 0.764.
- S03: LDA 0.627, SVM 0.647, logistic regression 0.630, XGBoost 0.533.

Which finger (chance 0.20): 0.167–0.480.

## Full dataset comparison

Rest vs tapping, over 22 subjects:

| Model | Mean ± SD | Range | t = 3 s | t = 6 s | t = 10 s | Blocks right |
|---|---:|---:|---:|---:|---:|---:|
| LDA | 0.715 ± 0.105 | 0.467–0.867 | 0.755 | 0.806 | 0.575 | 0.784 |
| SVM | 0.701 ± 0.093 | 0.497–0.857 | 0.714 | 0.795 | 0.558 | 0.753 |
| Logistic regression | 0.706 ± 0.097 | 0.507–0.847 | 0.731 | 0.798 | 0.569 | 0.766 |
| XGBoost | 0.659 ± 0.099 | 0.480–0.803 | 0.688 | 0.729 | 0.527 | 0.718 |

| Model minus SVM | Mean ± SD | Better | Worse | Wilcoxon p |
|---|---:|---:|---:|---:|
| LDA | +0.015 ± 0.043 | 14 | 8 | 0.223 |
| Logistic regression | +0.006 ± 0.025 | 11 | 10 | 0.578 |
| XGBoost | −0.042 ± 0.065 | 5 | 17 | 0.009 |

Which finger (chance 0.20), over 22 subjects:

| Model | Mean ± SD | Range | t = 3 s | t = 6 s | t = 10 s | Blocks right |
|---|---:|---:|---:|---:|---:|---:|
| LDA | 0.305 ± 0.139 | 0.087–0.533 | 0.309 | 0.309 | 0.279 | 0.303 |
| SVM | 0.305 ± 0.130 | 0.073–0.653 | 0.321 | 0.309 | 0.279 | 0.327 |
| Logistic regression | 0.307 ± 0.128 | 0.113–0.593 | 0.318 | 0.309 | 0.279 | 0.318 |
| XGBoost | 0.275 ± 0.128 | 0.080–0.547 | 0.282 | 0.255 | 0.288 | 0.282 |

| Model minus SVM | Mean ± SD | Better | Worse | Wilcoxon p |
|---|---:|---:|---:|---:|
| LDA | −0.000 ± 0.086 | 11 | 11 | 0.702 |
| Logistic regression | +0.002 ± 0.039 | 11 | 11 | 0.661 |
| XGBoost | −0.029 ± 0.087 | 8 | 14 | 0.131 |

For rest vs tapping, XGBoost is lower than the SVM on the mean (−0.042, 17 of 22 subjects, p
0.009, uncorrected), and LDA and logistic regression can't be told from it. For which finger, no
model differs clearly from the SVM. The rest-vs-tapping curves go from 0.688–0.755 at 3 s to
0.729–0.806 at 6 s and back to 0.527–0.575 at 10 s, the next onset; for which finger they stay flat.

## Validation

Six of the 352 combinations (five from the seed, and S01's TS-inspired LDA) were replayed in a
headless session, and the session's predictions and trial curves equal the scoring path's exactly. A
second run printed the same output. Ruff is clean and the whole suite passes, `data` tests included.
The app GUI was not driven: the session it runs on was checked instead.
