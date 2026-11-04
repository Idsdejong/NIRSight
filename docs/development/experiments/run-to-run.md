# Run to run: trained on run 1, tested on run 2

How well does a model trained on a subject's first run classify their second, when the signal is
good? On the six subjects with at most 2 bad pairs, shrinkage LDA trained with no label delay reaches
a trial-locked balanced accuracy of **0.748 on its mean over t = 1–10 s (SD 0.058, 95 % CI 0.687–0.810)**, the
number the app shows, against a chance level of 0.50. At 3 s after onset it is 0.792, at 6 s 0.866,
and at 10 s, the next block's onset, 0.530. LDA and the SVM can't be told apart on the mean, and
XGBoost is lower. Every block lasts 10 s, so these scores may partly reflect the timing of the
blocks rather than the response to them. Read the [limits](#limits) before citing these numbers.

- **Run:** 2026-11-04, at `0887a0c`.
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
| Training | Labels at `e − D` with D = 0 s: a window takes the class at its end. |
| Models | `shrinkage_lda`, `svm` and `xgboost` as in [the tools](../tools.md#training-and-evaluation), seed 0, fitted on the whole of run 1. |
| Test | A headless replay of run 2 through the session (`evaluate`). The score is the trial-locked balanced accuracy the app shows: at `t` s since each marker's onset, a trial takes the latest prediction with end ≤ onset + t. The tables give its mean over t = 1–10 s and its values at t = 3, 6 and 10 s. Every subject has 30 trials, except S19 and S20 with 29. |
| Statistics | Mean, sample SD and the t-based 95 % CI of the mean, with subjects as `n`. Differences are paired per subject. |

Counting single channels instead of pairs, or looking at run 1 only or at every run, selects the
same six subjects.

## Results

The six subjects within the filter. The bad pairs are for run 1 and run 2:

| Subject | Bad pairs | LDA mean | t 3 | t 6 | t 10 | SVM mean | t 3 | t 6 | t 10 | XGBoost mean | t 3 | t 6 | t 10 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S01 | 0, 0 | 0.717 | 0.700 | 0.800 | 0.600 | 0.713 | 0.667 | 0.800 | 0.667 | 0.657 | 0.600 | 0.800 | 0.700 |
| S05 | 0, 0 | 0.707 | 0.933 | 0.867 | 0.167 | 0.713 | 0.967 | 0.900 | 0.167 | 0.630 | 0.767 | 0.700 | 0.400 |
| S06 | 1, 0 | 0.823 | 0.900 | 0.900 | 0.567 | 0.777 | 0.900 | 0.867 | 0.467 | 0.800 | 0.867 | 0.933 | 0.667 |
| S09 | 0, 0 | 0.823 | 0.767 | 0.933 | 0.833 | 0.843 | 0.833 | 0.933 | 0.833 | 0.737 | 0.700 | 0.933 | 0.800 |
| S11 | 0, 0 | 0.703 | 0.733 | 0.867 | 0.500 | 0.707 | 0.667 | 0.833 | 0.567 | 0.627 | 0.733 | 0.700 | 0.467 |
| S20 | 0, 0 | 0.716 | 0.721 | 0.829 | 0.514 | 0.708 | 0.719 | 0.829 | 0.550 | 0.735 | 0.826 | 0.760 | 0.510 |

The other 16 subjects:

| Subject | Bad pairs | LDA mean | t 3 | t 6 | t 10 | SVM mean | t 3 | t 6 | t 10 | XGBoost mean | t 3 | t 6 | t 10 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S02 | 16, 17 | 0.767 | 0.867 | 0.900 | 0.467 | 0.790 | 0.800 | 0.900 | 0.500 | 0.730 | 0.867 | 0.867 | 0.300 |
| S03 | 31, 24 | 0.627 | 0.633 | 0.700 | 0.533 | 0.647 | 0.567 | 0.667 | 0.700 | 0.533 | 0.533 | 0.567 | 0.433 |
| S04 | 3, 1 | 0.780 | 0.833 | 0.933 | 0.600 | 0.770 | 0.867 | 0.900 | 0.567 | 0.760 | 0.833 | 0.833 | 0.467 |
| S07 | 20, 20 | 0.690 | 0.667 | 0.800 | 0.733 | 0.703 | 0.633 | 0.833 | 0.600 | 0.620 | 0.633 | 0.633 | 0.567 |
| S08 | 4, 3 | 0.773 | 0.833 | 0.900 | 0.567 | 0.750 | 0.833 | 0.833 | 0.567 | 0.773 | 0.733 | 0.900 | 0.667 |
| S10 | 21, 20 | 0.580 | 0.567 | 0.633 | 0.567 | 0.603 | 0.567 | 0.600 | 0.600 | 0.560 | 0.500 | 0.633 | 0.633 |
| S12 | 26, 22 | 0.570 | 0.667 | 0.567 | 0.433 | 0.587 | 0.667 | 0.567 | 0.433 | 0.540 | 0.500 | 0.633 | 0.667 |
| S13 | 20, 18 | 0.573 | 0.800 | 0.567 | 0.233 | 0.570 | 0.767 | 0.667 | 0.233 | 0.570 | 0.800 | 0.533 | 0.233 |
| S14 | 6, 3 | 0.440 | 0.800 | 0.333 | 0.133 | 0.427 | 0.800 | 0.200 | 0.167 | 0.450 | 0.700 | 0.367 | 0.133 |
| S16 | 8, 4 | 0.787 | 0.767 | 0.933 | 0.733 | 0.817 | 0.767 | 0.967 | 0.733 | 0.753 | 0.733 | 0.800 | 0.667 |
| S17 | 11, 6 | 0.610 | 0.833 | 0.700 | 0.100 | 0.563 | 0.833 | 0.567 | 0.133 | 0.597 | 0.733 | 0.600 | 0.333 |
| S18 | 23, 21 | 0.607 | 0.600 | 0.633 | 0.667 | 0.593 | 0.567 | 0.633 | 0.533 | 0.480 | 0.467 | 0.333 | 0.600 |
| S19 | 6, 5 | 0.630 | 0.690 | 0.693 | 0.417 | 0.608 | 0.688 | 0.621 | 0.486 | 0.556 | 0.486 | 0.621 | 0.414 |
| S21 | 7, 5 | 0.593 | 0.667 | 0.667 | 0.400 | 0.673 | 0.733 | 0.733 | 0.433 | 0.607 | 0.600 | 0.700 | 0.500 |
| S22 | 15, 10 | 0.587 | 0.900 | 0.533 | 0.233 | 0.573 | 0.900 | 0.533 | 0.167 | 0.537 | 0.733 | 0.533 | 0.100 |
| S24 | 6, 3 | 0.690 | 0.600 | 0.767 | 0.733 | 0.680 | 0.500 | 0.833 | 0.800 | 0.623 | 0.400 | 0.733 | 0.933 |

The groups, on the mean over t = 1–10 s:

| Group | n | Score | Mean | SD | 95 % CI |
|---|---:|---|---:|---:|---|
| At most 2 bad pairs | 6 | LDA | 0.748 | 0.058 | 0.687 to 0.810 |
|  |  | SVM | 0.744 | 0.056 | 0.685 to 0.802 |
|  |  | XGBoost | 0.697 | 0.070 | 0.624 to 0.771 |
|  |  | SVM minus LDA | −0.005 | 0.023 | −0.028 to 0.019 |
|  |  | XGBoost minus LDA | −0.051 | 0.041 | −0.094 to −0.008 |
| More than 2 bad pairs | 16 | LDA | 0.644 | 0.097 | 0.592 to 0.695 |
|  |  | SVM | 0.647 | 0.102 | 0.593 to 0.702 |
|  |  | XGBoost | 0.606 | 0.100 | 0.552 to 0.659 |
|  |  | SVM minus LDA | 0.003 | 0.029 | −0.013 to 0.019 |
|  |  | XGBoost minus LDA | −0.038 | 0.039 | −0.059 to −0.017 |
| All subjects | 22 | LDA | 0.672 | 0.099 | 0.629 to 0.716 |
|  |  | SVM | 0.673 | 0.101 | 0.629 to 0.718 |
|  |  | XGBoost | 0.631 | 0.100 | 0.586 to 0.675 |
|  |  | SVM minus LDA | 0.001 | 0.028 | −0.011 to 0.013 |
|  |  | XGBoost minus LDA | −0.042 | 0.039 | −0.059 to −0.024 |

At t = 3 s:

| Group | n | Score | Mean | SD | 95 % CI |
|---|---:|---|---:|---:|---|
| At most 2 bad pairs | 6 | LDA | 0.792 | 0.099 | 0.688 to 0.897 |
|  |  | SVM | 0.792 | 0.127 | 0.659 to 0.925 |
|  |  | XGBoost | 0.749 | 0.095 | 0.649 to 0.848 |
|  |  | SVM minus LDA | −0.000 | 0.047 | −0.050 to 0.049 |
|  |  | XGBoost minus LDA | −0.044 | 0.093 | −0.141 to 0.054 |
| More than 2 bad pairs | 16 | LDA | 0.733 | 0.108 | 0.675 to 0.790 |
|  |  | SVM | 0.718 | 0.123 | 0.652 to 0.784 |
|  |  | XGBoost | 0.641 | 0.145 | 0.563 to 0.718 |
|  |  | SVM minus LDA | −0.015 | 0.040 | −0.036 to 0.007 |
|  |  | XGBoost minus LDA | −0.092 | 0.069 | −0.129 to −0.055 |
| All subjects | 22 | LDA | 0.749 | 0.107 | 0.702 to 0.796 |
|  |  | SVM | 0.738 | 0.126 | 0.682 to 0.794 |
|  |  | XGBoost | 0.670 | 0.140 | 0.608 to 0.732 |
|  |  | SVM minus LDA | −0.011 | 0.042 | −0.029 to 0.008 |
|  |  | XGBoost minus LDA | −0.079 | 0.077 | −0.113 to −0.045 |

At t = 6 s:

| Group | n | Score | Mean | SD | 95 % CI |
|---|---:|---|---:|---:|---|
| At most 2 bad pairs | 6 | LDA | 0.866 | 0.048 | 0.816 to 0.916 |
|  |  | SVM | 0.860 | 0.050 | 0.808 to 0.912 |
|  |  | XGBoost | 0.804 | 0.107 | 0.692 to 0.916 |
|  |  | SVM minus LDA | −0.006 | 0.025 | −0.032 to 0.021 |
|  |  | XGBoost minus LDA | −0.062 | 0.088 | −0.154 to 0.031 |
| More than 2 bad pairs | 16 | LDA | 0.704 | 0.166 | 0.616 to 0.792 |
|  |  | SVM | 0.691 | 0.190 | 0.590 to 0.792 |
|  |  | XGBoost | 0.643 | 0.162 | 0.557 to 0.729 |
|  |  | SVM minus LDA | −0.013 | 0.067 | −0.048 to 0.023 |
|  |  | XGBoost minus LDA | −0.061 | 0.093 | −0.110 to −0.011 |
| All subjects | 22 | LDA | 0.748 | 0.160 | 0.677 to 0.819 |
|  |  | SVM | 0.737 | 0.180 | 0.657 to 0.817 |
|  |  | XGBoost | 0.687 | 0.164 | 0.614 to 0.760 |
|  |  | SVM minus LDA | −0.011 | 0.058 | −0.036 to 0.015 |
|  |  | XGBoost minus LDA | −0.061 | 0.089 | −0.101 to −0.021 |

At t = 10 s:

| Group | n | Score | Mean | SD | 95 % CI |
|---|---:|---|---:|---:|---|
| At most 2 bad pairs | 6 | LDA | 0.530 | 0.215 | 0.304 to 0.756 |
|  |  | SVM | 0.542 | 0.223 | 0.308 to 0.775 |
|  |  | XGBoost | 0.590 | 0.155 | 0.428 to 0.753 |
|  |  | SVM minus LDA | 0.012 | 0.062 | −0.054 to 0.077 |
|  |  | XGBoost minus LDA | 0.060 | 0.105 | −0.050 to 0.170 |
| More than 2 bad pairs | 16 | LDA | 0.472 | 0.209 | 0.360 to 0.583 |
|  |  | SVM | 0.478 | 0.207 | 0.368 to 0.589 |
|  |  | XGBoost | 0.478 | 0.222 | 0.359 to 0.596 |
|  |  | SVM minus LDA | 0.006 | 0.074 | −0.033 to 0.046 |
|  |  | XGBoost minus LDA | 0.006 | 0.137 | −0.067 to 0.079 |
| All subjects | 22 | LDA | 0.488 | 0.207 | 0.396 to 0.580 |
|  |  | SVM | 0.496 | 0.208 | 0.403 to 0.588 |
|  |  | XGBoost | 0.509 | 0.209 | 0.416 to 0.601 |
|  |  | SVM minus LDA | 0.008 | 0.070 | −0.023 to 0.039 |
|  |  | XGBoost minus LDA | 0.021 | 0.129 | −0.036 to 0.078 |

## Reading the results

The numbers in this section were computed afterwards from the scores above, so they are
exploratory. The launcher doesn't print them.

- **The curve is a hill across the block.** The six's LDA goes from 0.467 at onset through 0.792 at 3 s to
  a peak of 0.894 at 5 s, and falls to 0.530 at 10 s. Blocks last 10 s, so t = 10 s is the next onset.
  Trained on the class at a window's end, a model switches near each onset, so a score near chance at
  10 s is its next switch, not a lost signal. By 13 s the same LDA is at 0.210, in the next block.
- **The blocks' timing can stand in for the response.** Rest and tapping alternate every 10 s in all
  67 runs (gaps of 9.98–10.04 s), so the two classes are two halves of one fixed 20 s cycle. Over all
  22, LDA is at 0.609 by t = 1 s and 0.714 by t = 2 s, early for a haemodynamic response. S13, S14 and
  S17 cross 0.5 at least 3 s before onset, which can't be a response to that block. Over all 22, t = −2 s
  is still below chance (0.366, CI 0.272 to 0.460), so this isn't true of every subject. These scores
  can't separate reading the response from knowing the phase of the cycle.
- **Signal quality shows on the mean.** For LDA the six are 0.104 above the other 16 (Welch 95 % CI
  0.032 to 0.177), and more bad pairs in the worse run go with lower scores over all 22 (Spearman
  ρ −0.61). At t = 6 s the six are 0.162 above (CI 0.067 to 0.258; ρ −0.56), at t = 3 s 0.060 above
  (CI −0.049 to 0.168; ρ −0.41) and at t = 10 s 0.058 above (CI −0.174 to 0.290; ρ −0.09). None of this
  shows that bad pairs cause a loss: S02 has 17 bad pairs and a mean of 0.767, and S14 has 6 and 0.440.
- **LDA and the SVM can't be told apart; XGBoost is lower.** Over all 22, the SVM minus LDA is
  0.001 (CI −0.011 to 0.013), with LDA higher in 12 subjects and lower in 10. XGBoost minus LDA is
  −0.042 (CI −0.059 to −0.024, uncorrected), lower in 18 subjects and higher in 3.
- **S01 is typical.** Its LDA mean is 0.717, and without it the six's means are LDA 0.755, SVM 0.750
  and XGBoost 0.706.
- **S14's curve peaks before onset.** With LDA it is 0.898 at t = −2 and −1 s, 0.867 at 1–2 s, and
  0.133 by 10 s, which makes it the only subject below chance on the mean (LDA 0.440, 12 of 30 blocks
  right). Its markers have the same order and onsets as S01R2's within 0.04 s, so a labelling error
  isn't the cause. The cause is unknown.
- **The block scores hold up.** The six's LDA gets 82 % of its blocks right (S01 22 of 30), and all 22
  get 73 %. Its median switch delay, the median over the six of each subject's median, is 1.5 s from
  onset. That median leaves out most blocks: over all 22, LDA had already switched in 316 blocks,
  switched after onset in 274 and never switched in 68.

## Limits

- **Six subjects.** The CI describes the spread between subjects under a normal assumption, and the
  SD is itself poorly known at this `n`. It leaves out each score's own uncertainty, from one test run
  of about 30 trials.
- **A selected group.** The filter keeps clean recordings, so the six don't describe a typical
  subject in this dataset. The all-subjects rows are the closer estimate of that.
- **One label delay.** Every model here trained with D = 0 s, the program's default. The mean over
  t = 1–10 s rewards a switch at the onset, so it says how this setting scores, not what a model could
  do.
- **Fixed timing.** Every block lasts 10 s, so these runs can't show how a model does when a block's
  onset can't be predicted ([limitations](limitations.md)).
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
