# Run to run: trained on run 1, tested on run 2

How well does a model trained on a subject's first run classify their second, when the signal is
good? On the six subjects with at most 2 bad pairs, shrinkage LDA trained with a 5 s label delay
reaches a trial-locked balanced accuracy of **0.950 at 10 s after onset (SD 0.062, 95 % CI 0.884–1.015)**,
0.626 at 6 s and 0.179 at 3 s, against a chance level of 0.50. Its mean over t = 1–10 s, the number
the app shows, is **0.524 (SD 0.100, 95 % CI 0.419–0.629)**: at chance, because these models lag their
blocks by about 5 s. The three models can't be told apart on the mean. Read the [limits](#limits)
before citing these numbers.

- **Run:** 2026-11-04, at `c16f823`.
- **Command:** `uv run python -m tools.experiments.run_to_run_finger_tapping` (about 80 s).
- **Output:** the console only. The models stay in a temporary folder.

## Setup

| | |
|---|---|
| Data | `data/bids/finger-tapping-2025`, S01–S24. S15 and S23 have one run, which leaves 22 subjects. S25 is in a dataset of its own and isn't read. |
| Filter | At most 2 bad pairs in run 1 and in run 2. A pair is one source and detector, two channels. |
| Bad | The program's flag over the run's baseline: SCI under 0.6 or CV over 15 % (`nirsight.json`). |
| Classes | Rest vs tapping, chance 0.50. Every run has the same finger order, so a finger score could reflect the previous finger rather than the current one. |
| Signal | The dataset's settings: the Reference preset, read at its filtered tap (Butterworth 0.01–0.2 Hz, order 2), baseline from the markers. |
| Input | Mean and slope of HbO and HbR per pair, 192 features; 10 s windows every 1 s. |
| Training | Labels at `e − D` with D = 5 s. D plays no part in the scores. |
| Models | `shrinkage_lda`, `svm` and `xgboost` as in [the tools](../tools.md#training-and-evaluation), seed 0, fitted on the whole of run 1. |
| Test | A headless replay of run 2 through the session (`evaluate`). The score is the trial-locked balanced accuracy the app shows: at `t` s since each marker's onset, a trial takes the latest prediction with end ≤ onset + t. The tables give its mean over t = 1–10 s and its values at t = 3, 6 and 10 s. Every subject has 30 trials, except S19 and S20 with 29. |
| Statistics | Mean, sample SD and the t-based 95 % CI of the mean, with subjects as `n`. Differences are paired per subject. |

Counting single channels instead of pairs, or looking at run 1 only or at every run, selects the
same six subjects.

## Results

The six subjects within the filter. The bad pairs are for run 1 and run 2:

| Subject | Bad pairs | LDA mean | t 3 | t 6 | t 10 | SVM mean | t 3 | t 6 | t 10 | XGBoost mean | t 3 | t 6 | t 10 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S01 | 0, 0 | 0.440 | 0.033 | 0.533 | 0.933 | 0.450 | 0.133 | 0.567 | 0.800 | 0.477 | 0.100 | 0.567 | 0.967 |
| S05 | 0, 0 | 0.713 | 0.400 | 0.967 | 1.000 | 0.707 | 0.433 | 0.967 | 1.000 | 0.680 | 0.433 | 0.933 | 0.900 |
| S06 | 1, 0 | 0.483 | 0.100 | 0.600 | 0.967 | 0.483 | 0.133 | 0.600 | 0.900 | 0.500 | 0.167 | 0.600 | 0.867 |
| S09 | 0, 0 | 0.450 | 0.100 | 0.300 | 1.000 | 0.450 | 0.033 | 0.367 | 1.000 | 0.420 | 0.133 | 0.400 | 0.967 |
| S11 | 0, 0 | 0.527 | 0.333 | 0.600 | 0.833 | 0.507 | 0.267 | 0.600 | 0.800 | 0.570 | 0.467 | 0.600 | 0.833 |
| S20 | 0, 0 | 0.528 | 0.105 | 0.757 | 0.964 | 0.524 | 0.069 | 0.724 | 0.964 | 0.556 | 0.271 | 0.760 | 0.929 |

The other 16 subjects:

| Subject | Bad pairs | LDA mean | t 3 | t 6 | t 10 | SVM mean | t 3 | t 6 | t 10 | XGBoost mean | t 3 | t 6 | t 10 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S02 | 16, 17 | 0.537 | 0.133 | 0.733 | 0.933 | 0.510 | 0.100 | 0.667 | 0.900 | 0.513 | 0.167 | 0.700 | 0.800 |
| S03 | 31, 24 | 0.457 | 0.400 | 0.400 | 0.633 | 0.447 | 0.267 | 0.433 | 0.667 | 0.603 | 0.600 | 0.700 | 0.467 |
| S04 | 3, 1 | 0.470 | 0.100 | 0.633 | 0.967 | 0.473 | 0.100 | 0.633 | 0.933 | 0.490 | 0.067 | 0.733 | 0.867 |
| S07 | 20, 20 | 0.470 | 0.133 | 0.600 | 0.833 | 0.493 | 0.200 | 0.600 | 0.867 | 0.477 | 0.200 | 0.467 | 0.867 |
| S08 | 4, 3 | 0.570 | 0.200 | 0.700 | 1.000 | 0.567 | 0.233 | 0.700 | 1.000 | 0.580 | 0.133 | 0.833 | 0.933 |
| S10 | 21, 20 | 0.513 | 0.400 | 0.533 | 0.733 | 0.507 | 0.367 | 0.567 | 0.700 | 0.537 | 0.433 | 0.567 | 0.700 |
| S12 | 26, 22 | 0.550 | 0.567 | 0.600 | 0.567 | 0.537 | 0.467 | 0.600 | 0.567 | 0.593 | 0.667 | 0.600 | 0.533 |
| S13 | 20, 18 | 0.647 | 0.500 | 0.733 | 0.833 | 0.697 | 0.667 | 0.833 | 0.833 | 0.700 | 0.533 | 0.867 | 0.933 |
| S14 | 6, 3 | 0.757 | 0.867 | 0.867 | 0.500 | 0.780 | 0.900 | 0.867 | 0.500 | 0.697 | 0.833 | 0.733 | 0.400 |
| S16 | 8, 4 | 0.473 | 0.167 | 0.467 | 0.900 | 0.477 | 0.133 | 0.467 | 0.867 | 0.440 | 0.167 | 0.400 | 0.933 |
| S17 | 11, 6 | 0.723 | 0.567 | 0.867 | 0.733 | 0.763 | 0.733 | 0.900 | 0.700 | 0.670 | 0.500 | 0.867 | 0.733 |
| S18 | 23, 21 | 0.527 | 0.533 | 0.467 | 0.667 | 0.497 | 0.400 | 0.400 | 0.600 | 0.527 | 0.567 | 0.467 | 0.567 |
| S19 | 6, 5 | 0.490 | 0.240 | 0.450 | 0.862 | 0.477 | 0.274 | 0.517 | 0.757 | 0.492 | 0.169 | 0.450 | 0.860 |
| S21 | 7, 5 | 0.620 | 0.367 | 0.800 | 0.933 | 0.657 | 0.400 | 0.800 | 0.900 | 0.530 | 0.367 | 0.600 | 0.700 |
| S22 | 15, 10 | 0.723 | 0.700 | 0.867 | 0.633 | 0.723 | 0.667 | 0.800 | 0.600 | 0.597 | 0.467 | 0.700 | 0.667 |
| S24 | 6, 3 | 0.370 | 0.067 | 0.400 | 0.733 | 0.383 | 0.167 | 0.400 | 0.700 | 0.357 | 0.000 | 0.500 | 0.767 |

The groups, on the mean over t = 1–10 s:

| Group | n | Score | Mean | SD | 95 % CI |
|---|---:|---|---:|---:|---|
| At most 2 bad pairs | 6 | LDA | 0.524 | 0.100 | 0.419 to 0.629 |
|  |  | SVM | 0.520 | 0.096 | 0.419 to 0.621 |
|  |  | XGBoost | 0.534 | 0.090 | 0.439 to 0.628 |
|  |  | SVM minus LDA | −0.003 | 0.010 | −0.014 to 0.007 |
|  |  | XGBoost minus LDA | 0.010 | 0.034 | −0.025 to 0.046 |
| More than 2 bad pairs | 16 | LDA | 0.556 | 0.110 | 0.497 to 0.615 |
|  |  | SVM | 0.562 | 0.122 | 0.497 to 0.627 |
|  |  | XGBoost | 0.550 | 0.093 | 0.500 to 0.600 |
|  |  | SVM minus LDA | 0.006 | 0.024 | −0.007 to 0.018 |
|  |  | XGBoost minus LDA | −0.006 | 0.063 | −0.039 to 0.028 |
| All subjects | 22 | LDA | 0.547 | 0.106 | 0.500 to 0.594 |
|  |  | SVM | 0.550 | 0.115 | 0.499 to 0.601 |
|  |  | XGBoost | 0.546 | 0.091 | 0.506 to 0.586 |
|  |  | SVM minus LDA | 0.003 | 0.021 | −0.006 to 0.012 |
|  |  | XGBoost minus LDA | −0.002 | 0.056 | −0.026 to 0.023 |

At t = 3 s:

| Group | n | Score | Mean | SD | 95 % CI |
|---|---:|---|---:|---:|---|
| At most 2 bad pairs | 6 | LDA | 0.179 | 0.150 | 0.022 to 0.336 |
|  |  | SVM | 0.178 | 0.148 | 0.023 to 0.334 |
|  |  | XGBoost | 0.262 | 0.157 | 0.097 to 0.427 |
|  |  | SVM minus LDA | −0.000 | 0.067 | −0.071 to 0.070 |
|  |  | XGBoost minus LDA | 0.083 | 0.055 | 0.026 to 0.141 |
| More than 2 bad pairs | 16 | LDA | 0.371 | 0.237 | 0.245 to 0.498 |
|  |  | SVM | 0.380 | 0.246 | 0.248 to 0.511 |
|  |  | XGBoost | 0.367 | 0.243 | 0.237 to 0.496 |
|  |  | SVM minus LDA | 0.008 | 0.091 | −0.040 to 0.057 |
|  |  | XGBoost minus LDA | −0.004 | 0.094 | −0.055 to 0.046 |
| All subjects | 22 | LDA | 0.319 | 0.231 | 0.217 to 0.421 |
|  |  | SVM | 0.325 | 0.239 | 0.219 to 0.430 |
|  |  | XGBoost | 0.338 | 0.225 | 0.239 to 0.438 |
|  |  | SVM minus LDA | 0.006 | 0.083 | −0.031 to 0.043 |
|  |  | XGBoost minus LDA | 0.019 | 0.093 | −0.022 to 0.061 |

At t = 6 s:

| Group | n | Score | Mean | SD | 95 % CI |
|---|---:|---|---:|---:|---|
| At most 2 bad pairs | 6 | LDA | 0.626 | 0.223 | 0.392 to 0.861 |
|  |  | SVM | 0.637 | 0.198 | 0.429 to 0.846 |
|  |  | XGBoost | 0.643 | 0.182 | 0.452 to 0.835 |
|  |  | SVM minus LDA | 0.011 | 0.034 | −0.025 to 0.047 |
|  |  | XGBoost minus LDA | 0.017 | 0.046 | −0.031 to 0.065 |
| More than 2 bad pairs | 16 | LDA | 0.632 | 0.168 | 0.543 to 0.722 |
|  |  | SVM | 0.636 | 0.168 | 0.547 to 0.726 |
|  |  | XGBoost | 0.636 | 0.153 | 0.555 to 0.718 |
|  |  | SVM minus LDA | 0.004 | 0.045 | −0.020 to 0.028 |
|  |  | XGBoost minus LDA | 0.004 | 0.130 | −0.065 to 0.074 |
| All subjects | 22 | LDA | 0.631 | 0.179 | 0.551 to 0.710 |
|  |  | SVM | 0.637 | 0.172 | 0.560 to 0.713 |
|  |  | XGBoost | 0.638 | 0.157 | 0.569 to 0.708 |
|  |  | SVM minus LDA | 0.006 | 0.042 | −0.013 to 0.025 |
|  |  | XGBoost minus LDA | 0.008 | 0.113 | −0.042 to 0.058 |

At t = 10 s:

| Group | n | Score | Mean | SD | 95 % CI |
|---|---:|---|---:|---:|---|
| At most 2 bad pairs | 6 | LDA | 0.950 | 0.062 | 0.884 to 1.015 |
|  |  | SVM | 0.911 | 0.093 | 0.813 to 1.009 |
|  |  | XGBoost | 0.910 | 0.054 | 0.854 to 0.967 |
|  |  | SVM minus LDA | −0.039 | 0.053 | −0.095 to 0.017 |
|  |  | XGBoost minus LDA | −0.039 | 0.053 | −0.095 to 0.017 |
| More than 2 bad pairs | 16 | LDA | 0.779 | 0.151 | 0.698 to 0.859 |
|  |  | SVM | 0.756 | 0.148 | 0.677 to 0.835 |
|  |  | XGBoost | 0.733 | 0.170 | 0.642 to 0.823 |
|  |  | SVM minus LDA | −0.023 | 0.035 | −0.042 to −0.005 |
|  |  | XGBoost minus LDA | −0.046 | 0.088 | −0.093 to 0.001 |
| All subjects | 22 | LDA | 0.825 | 0.153 | 0.758 to 0.893 |
|  |  | SVM | 0.798 | 0.151 | 0.731 to 0.865 |
|  |  | XGBoost | 0.781 | 0.167 | 0.707 to 0.855 |
|  |  | SVM minus LDA | −0.027 | 0.040 | −0.045 to −0.010 |
|  |  | XGBoost minus LDA | −0.044 | 0.079 | −0.079 to −0.009 |

## Reading the results

The numbers in this section were computed afterwards from the scores above, so they are
exploratory. The launcher doesn't print them.

- **The curve shows the lag.** The six's LDA goes from 0.046 at onset through 0.179 at 3 s and 0.626
  at 6 s to 0.950 at 10 s. A model labelled at `e − 5 s` on alternating 10 s blocks still names the
  previous block for about 5 s, which is worse than chance, so its mean over t = 1–10 s sits near
  chance however good it is. The synthetic test model that is perfect at `e − 5 s` scores exactly 0.50.
- **Signal quality shows at 10 s, not in the mean.** For LDA at t = 10 s the six are 0.171 above the
  other 16 (Welch 95 % CI 0.076 to 0.266), and more bad pairs in the worse run go with lower scores
  over all 22 (Spearman ρ −0.69). On the mean they are 0.032 below (CI −0.142 to 0.077; ρ +0.13), and
  at t = 3 s 0.193 below (CI −0.375 to −0.011; ρ +0.55), when a lagging model is still wrong. None of
  this shows that bad pairs cause a loss: at t = 10 s S02 has 17 bad pairs and scores 0.933, and S14
  has 6 and scores 0.500.
- **The models can't be told apart on the mean.** Every paired CI on the mean includes 0, and LDA
  beats the SVM in 10 of 22 subjects (9 worse, 3 equal). At t = 10 s, over all 22, the SVM is 0.027
  below LDA (CI −0.045 to −0.010) and XGBoost 0.044 below (CI −0.079 to −0.009), uncorrected.
- **S01 isn't typical at 10 s.** Its LDA is 0.133 above its SVM, while the SVM is ahead in none of the
  other five. Without S01 the six's means over t = 1–10 s are LDA 0.540, SVM 0.534 and XGBoost 0.545.
- **S14's curve peaks first.** With LDA it holds 0.867 from t = 3 to 6 s, falls to 0.500 at 10 s and
  0.127 by 13 s. S22 first reaches its peak at 5 s, and the other 20 at 7 s or later. So S14 has the
  highest mean of all 22 (LDA 0.757, 25 of 30 blocks right). Its markers have the same order and onsets as S01R2's within 0.04 s,
  so a labelling error isn't the cause. The cause is unknown.
- **The block scores follow the lag.** A block's class is its mean probability from onset to next
  onset, half of which the model spends on the previous block: the six's LDA gets 54 % of its blocks
  right (S01 12 of 30). Its median switch delay, the median over the six of each subject's median, is
  5.5 s from onset, over the blocks that switched.

## Limits

- **Six subjects.** The CI describes the spread between subjects under a normal assumption, which is
  why one reaches above 1, and the SD is itself poorly known at this `n`. It leaves out each score's
  own uncertainty, from one test run of about 30 trials.
- **A selected group.** The filter keeps clean recordings, so the six don't describe a typical
  subject in this dataset. The all-subjects rows are the closer estimate of that.
- **One label delay.** Every model here trained with D = 5 s, the program's default. The mean over
  t = 1–10 s rewards a short lag, so it says how this setting scores, not what a model could do.
- **S01 is the development subject,** so its run 2 was seen before this experiment. The settings
  here are the program's defaults, not chosen for this experiment.
- **S20 ran another protocol:** rests of 30 s at both ends and 15 rest blocks instead of 16.
- **Not comparable with M9's scores.** M9 held out each subject's last run and trained on the runs
  before it; this trains on run 1 alone and tests on run 2.
- **Rest decay** may inflate every number here ([limitations](limitations.md)).
- **These run 2s are now seen.** Choosing settings by these scores would make them no longer held
  out, so a later selection has to happen on other data.

## Validation

- A second run printed the same table.
- With LDA on the six and on S14, the session's checks all passed, and the Training data check says
  "not trained on this recording". The other models and subjects weren't inspected this way.
- Nothing in the dataset changed, and its model list still holds only `s01r1-svm`.
- The tests in `tests/tools/experiments/` use synthetic data.
