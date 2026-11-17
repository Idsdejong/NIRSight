# RQ4 sweep on finger-tapping-2025: which choices matter for rest vs tap

_Development done and its choice committed; the test hasn't run. The answer goes here once it has._

- **Status:** development done; test pending
- **RQ:** RQ4 (the model comparison included); its chosen configuration feeds RQ1–RQ3
- **Paper elements:** C4, F2 (rest-vs-tap panel), F3, R1, R2, R3
- **Plan committed:** _this commit_
- **Run:** development 2026-11-17 at `0795000`, clean tree; test –
- **Command, development:** `uv run --extra riemann python -m tools.experiments.sweep_dataset --dataset finger-tapping-2025 --stage develop --grid refine --n-jobs 8 --out reports/experiments/data/rq4-sweep-finger-tapping/develop`
- **Command, test:** `uv run --extra riemann python -m tools.experiments.sweep_dataset --dataset finger-tapping-2025 --stage test --grid refine --n-jobs 8 --development reports/experiments/data/rq4-sweep-finger-tapping/develop --out reports/experiments/data/rq4-sweep-finger-tapping/test`
- **Data:** `reports/experiments/data/rq4-sweep-finger-tapping/develop/` and `.../test/`

Steps 1 and 2 of the [order of work](../paper-structure.md#order-of-work). The selection rule and
its reasons are in the [sweep plan](../sweep-plan.md); this record doesn't restate them, it says
how they were applied. The development part is exploratory. The test part is confirmatory against
the choice committed before it ran.

## Plan

| | |
|---|---|
| Data | `data/bids/finger-tapping-2025`, runs 1–3 only. S15 and S23 have one run and aren't used. S25 is in a dataset of its own and isn't read. |
| Subjects | **Development:** the 16 with three runs (S02, S04, S05, S06, S08, S09, S10, S11, S13, S14, S16, S17, S20, S21, S22, S24), whatever their signal. **Test:** all 22 with two runs, the primary result. **Good-signal subgroup**, fixed in advance and reported next to the 22: at most 2 pairs flagged bad (SCI < 0.6 or CV > 15 % over the baseline) in run 1 and in run 2, which keeps S01, S05, S06, S09, S11 and S20 (the launcher refuses to run if the rule gives any other set). Bad-pair thresholds as a sweep axis never change who counts. |
| Labels | L1, rest vs tap, chance 0.50. Every score is a balanced accuracy. |
| Signal | The sweep plan's [signal axes](../sweep-plan.md#signal): filter family, low- and high-pass, order, OD/Beer–Lambert implementation, common-average reference, CBSI and bad-pair thresholds, as `SPACE` in `tools/experiments/grid.py`. Everything is causal. Baseline from the markers, as the dataset's settings. |
| Input | Windows of 2–10 s every 1 s, label delay D 0–4 s, measures, feature sets, features kept and spatial PCA, as the sweep plan's [window and input axes](../sweep-plan.md#window-and-labels). |
| Models | Shrinkage LDA, logistic regression, linear SVM, XGBoost, RBF SVM, kNN, Riemannian tangent space + LR, MiniRocket + ridge, with the settings of the [sweep plan](../sweep-plan.md#models). Each model gets the same budget: **157 configurations**, its one-factor-at-a-time points around the program's default, then a seeded random sample (100 points, seed 0) of its valid joint space (the screen grid, 151), then the refine round's 6 points: high-pass {0.01, 0.02} Hz × every window length around its base point, less those the screen already holds. 1256 in all (`GRIDS["refine"]` in `tools/experiments/sweep_dataset.py`). A model's first configuration is the program's default. |
| Selection | Develop on run 3: each of the 16 trains on run 1 and is scored on run 3, and the reverse (32 splits). A configuration's objective is the mean balanced accuracy over t = 1–10 s; each subject is first averaged over its two splits, then the 16 are averaged. Per model, the configuration with the best objective; overall, the best across models. **Tie-breaker on delay:** within 1 pp of a pool's best, the configuration with the smallest total delay (the filter's group delay at 0.1 Hz plus W/2) is chosen; a linear detrend's delay isn't known, so it can't win on delay; a remaining tie goes to the grid's first configuration. **The refine grid is the final grid** (see Deviations). The chosen configurations, per model and overall, are committed in `develop/chosen.csv` before the test runs. |
| Test | Train on run 1, score run 2, for all 22: the [run-to-run](../../docs/development/experiments/run-to-run.md) split. In every split, development and test, a trial counts only when it starts at least W_max − ½ s (9.5 s) after the scored run's baseline ends, so every window length grades the same trials: this leaves out the trial at the baseline's end, which the default never graded within 1–10 s. Run once, from a clean tree, against the committed development record. Every configuration of the grid is scored (for F3a); `test/selected.csv` holds the chosen ones. In each stage, five seeded pairs of split and configuration are replayed in a headless session and must match exactly. |
| Default | The program's default, used as the reference: LDA's first configuration (Reference preset, Butterworth 0.01–0.2 Hz order 2, dataset thresholds, 10 s windows, D = 0, mean and slope of HbO and HbR, every feature, shrinkage auto). On the test split it is the run-to-run record's LDA (0.672 for the 22, 0.748 for the six, checked by a `data` test). |
| Metrics | Primary: the mean balanced accuracy over t = 1–10 s (the objective). Secondary: the values at t = 3 and 6 s. The curve from −5 to 10 s for F2's rest-vs-tap panel. |
| Statistics | Subjects as n, for the 22 and for the six separately. Each score: the mean, SD and t-based 95 % CI. **Chosen vs default** (paired, per subject): the mean difference with its t-based and bootstrap 95 % CIs and a two-sided Wilcoxon signed-rank test; a single test, no correction. **Models** (F3b): each model's chosen configuration minus the overall choice, paired, with the same CIs and Wilcoxon tests; the seven comparisons are one family, Holm-corrected, on the mean over t = 1–10 s. With n = 6 a Wilcoxon test can't go below p = 0.031, so the six's tests are reported but can't carry a claim. Values at 3 and 6 s are descriptive (mean and CI). |
| Specification curve (F3a) | Post hoc and descriptive: every configuration's mean test objective over the 22 against its total delay, the filter's group delay at 0.1 Hz plus W/2. A linear detrend has no known group delay; those points are placed at W/2 and marked. Which axes moved the objective is read from the development one-factor-at-a-time points, not from the test. |
| Fixed-timing check | Rest and tapping alternate on a fixed 20 s cycle, so a configuration can score by tracking the cycle. The chosen configuration's test curve is read before onset (t = −5 … 0 s) and at t = 1 s, next to the default's. A score well above chance there, or a very long window, is reported under Limits. It doesn't change the choice; step 5 checks the choice on jittered timing. |
| Tables | Generated from the record's files by a report script committed with the development results, before the test runs; nothing is typed by hand. |

Already seen, before this plan: run 2 under default settings in
[run to run](../../docs/development/experiments/run-to-run.md), and run 3 (the last run of 14 of
the 16) in the [classifier comparison](../../docs/development/experiments/classifier-comparison.md).
Nothing was chosen on them.

## Development

Run on 2026-11-17 at `0795000` from a clean tree: 1256 configurations on 32 splits, on 8
processes. The five replayed pairs matched exactly. The screen's 1208 configurations scored the
same as in the screen's run, to the last digit.

- **Overall choice:** logistic regression at its base point with high-pass 0.02 Hz and W = 4 s:
  0.710, against 0.671 for its default, with a total delay of 3.9 s against the program default's
  6.6 s.
- **The tie-breaker decided the window.** Logistic regression's best was 0.717, at 0.02 Hz with
  W = 6 or 8 s (total delay 4.9 and 5.9 s); W = 4 s is within 1 pp and answers 1–2 s sooner.
  LDA and the linear SVM peak at 0.714 and are within 1 pp of the overall best as well.
- **Six of the eight models chose their base point with high-pass 0.02 Hz**, differing only in
  window (4–8 s). kNN and the Riemannian model chose points of their random sample; both stay
  well below the linear models.
- **Axes** (one at a time, around the default): the label delay D moves the objective most (7–13
  pp for the linear models, best at D = 0), then high-pass, features, spatial PCA and the filter
  family.

The tables come from `tools.experiments.sweep_report` and `axes.csv`.

| Pool | Model | Configuration | Dev objective | Model's default | Total delay (s) | Values |
|---|---|---|---:|---:|---:|---|
| lda | lda | `1e800e36b8` | 0.706 | 0.676 | 3.9 | filter butterworth, low_pass_hz 0.2, high_pass 0.02, order 2, method standard, common_average off, cbsi off, quality dataset, window_seconds 4.0, delay_seconds 0.0, measures hbo+hbr, features mean+slope, kept all, spatial_pca 0, setting shrinkage-auto |
| logistic | logistic | `047b7c4010` | 0.710 | 0.671 | 3.9 | filter butterworth, low_pass_hz 0.2, high_pass 0.02, order 2, method standard, common_average off, cbsi off, quality dataset, window_seconds 4.0, delay_seconds 0.0, measures hbo+hbr, features mean+slope, kept all, spatial_pca 0, setting C-1 |
| svm | svm | `7d0a12a554` | 0.705 | 0.668 | 4.4 | filter butterworth, low_pass_hz 0.2, high_pass 0.02, order 2, method standard, common_average off, cbsi off, quality dataset, window_seconds 5.0, delay_seconds 0.0, measures hbo+hbr, features mean+slope, kept all, spatial_pca 0, setting C-1 |
| xgboost | xgboost | `23e435b687` | 0.681 | 0.636 | 3.9 | filter butterworth, low_pass_hz 0.2, high_pass 0.02, order 2, method standard, common_average off, cbsi off, quality dataset, window_seconds 4.0, delay_seconds 0.0, measures hbo+hbr, features mean+slope, kept all, spatial_pca 0, setting depth-3-trees-200 |
| rbf_svm | rbf_svm | `0cb08bf6b9` | 0.673 | 0.622 | 4.4 | filter butterworth, low_pass_hz 0.2, high_pass 0.02, order 2, method standard, common_average off, cbsi off, quality dataset, window_seconds 5.0, delay_seconds 0.0, measures hbo+hbr, features mean+slope, kept all, spatial_pca 0, setting C-1-gamma-scale |
| knn | knn | `e7f25fa9d1` | 0.641 | 0.585 | 6.0 | filter butterworth, low_pass_hz 0.15, high_pass 0.005, order 3, method ts_implementation, common_average on, cbsi off, quality sci-0.75-cv-10, window_seconds 6.0, delay_seconds 0.0, measures hbo+hbr, features segments-10, kept 40, spatial_pca 1, setting k-41 |
| riemann | riemann | `db7ca0112d` | 0.578 | 0.532 | 4.2 | filter butterworth, low_pass_hz 0.3, high_pass 0.005, order 4, method ts_implementation, common_average off, cbsi off, quality sci-0.75-cv-10, window_seconds 5.0, delay_seconds 0.0, measures hbo, features segments-5, kept all, spatial_pca 2, setting shrinkage-0.5-C-0.1 |
| minirocket | minirocket | `25759f4a1a` | 0.634 | 0.601 | 5.9 | filter butterworth, low_pass_hz 0.2, high_pass 0.02, order 2, method standard, common_average off, cbsi off, quality dataset, window_seconds 8.0, delay_seconds 0.0, measures hbo+hbr, features segments-10, kept all, spatial_pca 0, setting alpha-1 |
| overall | logistic | `047b7c4010` | 0.710 | 0.671 | 3.9 | filter butterworth, low_pass_hz 0.2, high_pass 0.02, order 2, method standard, common_average off, cbsi off, quality dataset, window_seconds 4.0, delay_seconds 0.0, measures hbo+hbr, features mean+slope, kept all, spatial_pca 0, setting C-1 |

| Model | Configurations | Min | Median | Max | Default | Default's rank |
|---|---:|---:|---:|---:|---:|---:|
| lda | 157 | 0.502 | 0.596 | 0.714 | 0.676 | 24 |
| logistic | 157 | 0.501 | 0.596 | 0.717 | 0.671 | 27 |
| svm | 157 | 0.495 | 0.580 | 0.714 | 0.668 | 22 |
| xgboost | 157 | 0.496 | 0.591 | 0.682 | 0.636 | 31 |
| rbf_svm | 157 | 0.488 | 0.585 | 0.676 | 0.622 | 37 |
| knn | 157 | 0.492 | 0.562 | 0.641 | 0.585 | 35 |
| riemann | 157 | 0.493 | 0.535 | 0.584 | 0.532 | 92 |
| minirocket | 157 | 0.508 | 0.571 | 0.634 | 0.601 | 23 |

Range of the development objective over each axis's values, the others at the model's default (best value):

| Axis | lda | logistic | svm | xgboost | rbf_svm | knn | riemann | minirocket |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| filter | 0.050 (butterworth) | 0.037 (butterworth) | 0.047 (butterworth) | 0.031 (butterworth) | 0.025 (butterworth) | 0.039 (butterworth) | 0.007 (moving_average) | 0.032 (butterworth) |
| low_pass_hz | 0.011 (0.1) | 0.012 (0.1) | 0.014 (0.1) | 0.012 (0.1) | 0.010 (0.1) | 0.004 (0.1) | 0.007 (0.5) | 0.024 (0.1) |
| high_pass | 0.050 (0.02) | 0.054 (0.02) | 0.059 (0.02) | 0.054 (0.02) | 0.050 (0.02) | 0.041 (0.02) | 0.004 (0.005) | 0.028 (0.02) |
| order | 0.015 (4) | 0.016 (4) | 0.020 (4) | 0.020 (3) | 0.006 (3) | 0.017 (2) | 0.013 (1) | 0.016 (4) |
| method | 0.009 (ts_implementation) | 0.001 (ts_implementation) | 0.003 (ts_implementation) | 0.003 (ts_implementation) | 0.018 (ts_implementation) | 0.000 (standard) | 0.002 (standard) | 0.006 (standard) |
| common_average | 0.004 (on) | 0.013 (on) | 0.012 (on) | 0.033 (on) | 0.045 (on) | 0.023 (on) | 0.004 (on) | 0.014 (on) |
| cbsi | 0.019 (off) | 0.014 (off) | 0.015 (off) | 0.006 (off) | 0.003 (on) | 0.006 (off) | 0.000 (off) | 0.012 (on) |
| quality | 0.014 (none) | 0.003 (sci-0.75-cv-10) | 0.008 (dataset) | 0.014 (dataset) | 0.012 (dataset) | 0.003 (dataset) | 0.008 (none) | 0.016 (dataset) |
| window_seconds | 0.027 (6.0) | 0.029 (6.0) | 0.032 (6.0) | 0.018 (5.0) | 0.039 (5.0) | 0.008 (5.0) | 0.015 (3.0) | 0.039 (5.0) |
| delay_seconds | 0.130 (0.0) | 0.125 (0.0) | 0.112 (0.0) | 0.091 (0.0) | 0.085 (0.0) | 0.067 (0.0) | 0.021 (0.0) | 0.068 (0.0) |
| measures | 0.043 (hbo+hbr) | 0.026 (hbo+hbr) | 0.039 (hbo+hbr) | 0.035 (hbo+hbr) | 0.037 (hbo+hbr) | 0.026 (hbo+hbr) | 0.012 (hbo+hbr) | 0.018 (hbo+hbr) |
| features | 0.061 (segments-5) | 0.050 (segments-10) | 0.067 (segments-10) | 0.041 (segments-10) | 0.046 (segments-10) | 0.042 (mean+slope) | 0.009 (segments-3) | – |
| kept | 0.041 (all) | 0.034 (all) | 0.037 (all) | 0.021 (80) | 0.014 (80) | 0.017 (20) | – | – |
| spatial_pca | 0.051 (0) | 0.049 (0) | 0.047 (0) | 0.009 (2) | 0.028 (0) | 0.014 (0) | 0.052 (2) | 0.017 (2) |
| setting | 0.025 (shrinkage-0.1) | 0.014 (C-0.1) | 0.007 (C-1) | 0.014 (depth-2-trees-300) | 0.036 (C-10-gamma-0.001) | 0.010 (k-41) | 0.009 (shrinkage-0.5-C-0.1) | 0.001 (alpha-10) |

## Results

_To be filled after the test stage._

## Deviations

- **A refine round and a delay tie-breaker, added after the screen's development run.** The plan
  first said the screen grid would be the final grid, with no refine round. The screen's
  development run (1208 configurations) was scored and read. It showed that high-pass 0.02 Hz and
  windows of 5–6 s each raised the linear models' objective on their own, but never together at
  the base point, and that, once high-pass was 0.02 Hz, windows of 5–10 s scored within about
  1 pp of each other. So the refine round (48 points, see Models) and the tie-breaker on delay
  (see Selection) were added to the [sweep plan](../sweep-plan.md) and committed (`249bbf7`)
  before the development run above, which scored the whole refine grid again. Scores are seeded,
  so the screen's 1208 configurations reproduce. This is a choice made after seeing development
  scores, which the development stage allows; no test number existed or was looked at.
- **The Riemannian model takes 3 or more segments.** The first development run stopped after
  70 min, before it wrote anything, on a Riemannian point with 2 segment means and Ledoit–Wolf
  shrinkage: from 2 samples the centred points are x and −x, the shrinkage estimate is 0 and the
  covariance can't be inverted, on any data. 22 of its 152 points had that combination. A check
  that fitted all 1216 configurations once on S02 (run 1 → 3) found these 22 and no other
  failure. The grid now gives the Riemannian model segments-3, -5 and -10 only. Its sample was
  redrawn (123 of its 152 points kept, still 152). The other seven models' configurations are
  identical. No development or test number existed when this was changed.
- **Windows stop at 10 s, and the first trial after the baseline isn't scored.** The second
  development run scored every configuration (7 h on 8 processes) and then selection refused it:
  in every run the first trial starts at the baseline's end and the second 10 s later, and no
  window ends before the baseline's end + W. So a 2 s window grades the first trial from about
  t = 3 s, the default 10 s window only from t = 11 s, and a 12 s window grades the second trial
  late too: configurations were graded on different trials at t = 1–10 s. The launcher wrote
  nothing, since it wrote only after selection. Checked on all 32 development splits for every
  window length and D = 0 and 4 s; run 2 has the same marker timing, found from its markers alone,
  with no model. The fix: W = 12 s left the grid, and a trial counts only from 9.5 s after the
  baseline's end. The default's objective and its values at 3 and 6 s are unchanged by this (a
  `data` test still gives the run-to-run record's 0.748 and 0.672). Changing a window value redraws
  every model's random sample: each model now has 151 configurations, of which 97–108 were in the
  previous grid. The launcher now checks the graded trials on the first subject before a sweep and
  keeps the scores if selection refuses them. No development or test number was looked at: the
  run's scores were never written.

## Limits

_To be filled after the test stage._
