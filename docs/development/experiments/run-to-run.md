# Run to run: trained on run 1, tested on run 2

How well does a model trained on a subject's first run classify their second, when the signal is
good? On the six subjects with at most 2 bad pairs, shrinkage LDA reaches a per-second balanced
accuracy, graded at `e − D` with D = 5 s, of **0.810 (SD 0.058, 95 % CI 0.750–0.871)** against a
chance level of 0.50. The three models can't be
told apart with this many subjects. Read the [limits](#limits) before citing these numbers.

- **Run:** 2026-11-04, at `aa4d267` plus the experiment's tool; no program code changed.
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
| Input | Mean and slope of HbO and HbR per pair, 192 features; 10 s windows every 1 s, 5 s label delay. |
| Models | `shrinkage_lda`, `svm` and `xgboost` as in [the tools](../tools.md#training-and-evaluation), seed 0, fitted on the whole of run 1. |
| Test | A headless replay of run 2 through the session (`evaluate`). The score is the per-second balanced accuracy the app shows, graded at `e − D` with D = 5 s; the six have 305 scored ends each, except S20 with 295. |
| Statistics | Mean, sample SD and the t-based 95 % CI of the mean, with subjects as `n`. Differences are paired per subject. |

Counting single channels instead of pairs, or looking at run 1 only or at every run, selects the
same six subjects.

## Results

The six subjects within the filter. The bad pairs are for run 1 and run 2:

| Subject | Bad pairs | LDA | SVM | XGBoost |
|---|---|---:|---:|---:|
| S01 | 0, 0 | 0.842 | 0.749 | 0.878 |
| S05 | 0, 0 | 0.783 | 0.790 | 0.739 |
| S06 | 1, 0 | 0.826 | 0.801 | 0.785 |
| S09 | 0, 0 | 0.846 | 0.866 | 0.796 |
| S11 | 0, 0 | 0.705 | 0.722 | 0.640 |
| S20 | 0, 0 | 0.858 | 0.864 | 0.792 |

The other 16 subjects:

| Subject | Bad pairs | LDA | SVM | XGBoost |
|---|---|---:|---:|---:|
| S02 | 16, 17 | 0.825 | 0.825 | 0.781 |
| S03 | 31, 24 | 0.581 | 0.616 | 0.543 |
| S04 | 3, 1 | 0.820 | 0.849 | 0.852 |
| S07 | 20, 20 | 0.744 | 0.775 | 0.712 |
| S08 | 4, 3 | 0.826 | 0.807 | 0.823 |
| S10 | 21, 20 | 0.626 | 0.627 | 0.608 |
| S12 | 26, 22 | 0.535 | 0.533 | 0.477 |
| S13 | 20, 18 | 0.655 | 0.674 | 0.698 |
| S14 | 6, 3 | 0.452 | 0.416 | 0.441 |
| S16 | 8, 4 | 0.784 | 0.780 | 0.777 |
| S17 | 11, 6 | 0.636 | 0.571 | 0.668 |
| S18 | 23, 21 | 0.568 | 0.585 | 0.513 |
| S19 | 6, 5 | 0.719 | 0.670 | 0.711 |
| S21 | 7, 5 | 0.725 | 0.721 | 0.614 |
| S22 | 15, 10 | 0.538 | 0.518 | 0.636 |
| S24 | 6, 3 | 0.714 | 0.681 | 0.760 |

The groups:

| Group | n | Score | Mean | SD | 95 % CI |
|---|---:|---|---:|---:|---|
| At most 2 bad pairs | 6 | LDA | 0.810 | 0.058 | 0.750 to 0.871 |
| | | SVM | 0.798 | 0.059 | 0.737 to 0.860 |
| | | XGBoost | 0.772 | 0.079 | 0.689 to 0.854 |
| | | SVM minus LDA | −0.012 | 0.043 | −0.057 to 0.034 |
| | | XGBoost minus LDA | −0.038 | 0.038 | −0.078 to 0.001 |
| More than 2 bad pairs | 16 | LDA | 0.672 | 0.116 | 0.610 to 0.733 |
| | | SVM | 0.666 | 0.123 | 0.600 to 0.731 |
| | | XGBoost | 0.663 | 0.124 | 0.597 to 0.729 |
| | | SVM minus LDA | −0.006 | 0.029 | −0.022 to 0.009 |
| | | XGBoost minus LDA | −0.008 | 0.050 | −0.035 to 0.019 |
| All subjects | 22 | LDA | 0.709 | 0.120 | 0.656 to 0.763 |
| | | SVM | 0.702 | 0.124 | 0.647 to 0.757 |
| | | XGBoost | 0.693 | 0.122 | 0.639 to 0.747 |
| | | SVM minus LDA | −0.008 | 0.033 | −0.022 to 0.007 |
| | | XGBoost minus LDA | −0.017 | 0.048 | −0.038 to 0.005 |

## Reading the results

The numbers in this section were computed afterwards from the scores above, so they are
exploratory. The launcher doesn't print them.

- **Subjects with good signal score higher.** For LDA the six are 0.138 above the other 16 (Welch
  95 % CI 0.060 to 0.217), and more bad pairs in the worse run go with lower scores over all 22
  (Spearman ρ −0.67). This doesn't show that bad pairs cause the loss: S02 has 17 bad pairs and
  scores 0.825, and S14 has 6 and scores 0.452.
- **The models can't be told apart.** Every paired CI above includes 0, and LDA beats the SVM in 11
  of 22 subjects. M9's LDA gain over the SVM (+0.024) is +0.008 here, on a different split.
  XGBoost is the closest to a difference: lower than LDA in 5 of the six, CI −0.078 to 0.001.
- **S01 isn't typical.** Its LDA is 0.094 above its SVM, while the SVM is ahead in 4 of the other
  five. Without S01 the six's means are LDA 0.804, SVM 0.808 and XGBoost 0.750.
- **S14 is below chance on all three models** (LDA 13 of 31 blocks right). Its markers have the same
  order and onsets as S01R2's within 0.04 s, so a labelling error isn't the cause. The cause is
  unknown.

## Limits

- **Six subjects.** The CI describes the spread between subjects under a normal assumption, and
  the SD is itself poorly known at this `n`. It leaves out each score's own uncertainty, from one
  test run of about 30 blocks.
- **A selected group.** The filter keeps clean recordings, so 0.810 doesn't describe a typical
  subject in this dataset. The all-subjects row is the closer estimate of that.
- **S01 is the development subject,** so its run 2 was seen before this experiment. The settings
  here are the program's defaults, not chosen for this experiment.
- **S20 ran another protocol:** rests of 30 s at both ends and 15 rest blocks instead of 16.
- **Not comparable with M9's 0.729.** M9 held out each subject's last run and trained on the runs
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
