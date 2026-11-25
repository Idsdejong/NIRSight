# RQ4 sweep on finger-tapping-2025: which choices matter for rest vs tap

**Superseded** by [the redone sweep](rq4-sweep.md) (2026-11-25); kept for its history.

_On the test, the configuration chosen on development scores the same as the program's default:
0.673 against 0.672 for the 22 (paired difference +0.001, 95 % CI −0.022 to +0.024). The gain
seen on development didn't carry over._

- **Status:** confirmatory for the test, against the committed choice; the development is
  exploratory (see Deviations)
- **RQ:** RQ4 (the model comparison included); its chosen configuration feeds RQ1–RQ3
- **Paper elements:** C4, F2 (rest-vs-tap panel), F3, R1, R2, R3
- **Plan committed:** `e7a4c29`, with the refine round and tie-breaker in `249bbf7`; the choice in
  `8d08e0c`, before the test ran
- **Run:** development 2026-11-17 at `0795000`, clean tree; test 2026-11-17 at `27b2380`, clean tree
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

Run on 2026-11-17 at `27b2380` from a clean tree, against the choice committed in `8d08e0c`:
1256 configurations on the 22 test splits. The five replayed pairs matched exactly. The default
reproduces the run-to-run record (0.672 for the 22, 0.748 for the six).

- **Chosen vs default, the 22: no difference.** 0.673 against 0.672, a paired difference of
  +0.001 (t 95 % CI −0.022 to +0.024, Wilcoxon p = 0.87). On development the chosen
  configuration was 3.9 pp above its model's default (0.710 against 0.671); that didn't hold.
- **The six with good signal:** 0.777 against 0.748, +0.029 (t CI −0.014 to +0.071, bootstrap
  +0.001 to +0.057, p = 0.16). With n = 6 this can't carry a claim.
- **At 3 and 6 s:** for the 22 the chosen configuration is a little below the default (0.736 and
  0.737 against 0.749 and 0.748), for the six above it (0.827 and 0.899 against 0.792 and
  0.866). Its shorter window doesn't make the mean curve rise sooner: at t = 2 s it is 0.673
  against the default's 0.714. It stays higher from t = 7 s on.
- **Models (F3b):** for the 22, LDA, the linear SVM and XGBoost are within 1 pp of the overall
  choice, none significant. The Riemannian model (−0.096, Holm p = 0.001) and MiniRocket
  (−0.059, Holm p = 0.024) are below it; the RBF SVM and kNN are below too, but not after Holm.
- **Specification curve (F3a):** over the 1256 configurations the test objective runs from 0.489
  to 0.696 (median 0.572). Development and test means correlate with r = 0.94, so the sweep ranks
  configurations consistently, but the default already sits near the top: the best configuration
  on the test is 2.4 pp above it.

The tables come from `tools.experiments.sweep_report`; the paper's numbers are in `numbers.tex`.
The chosen signal (Butterworth 0.02–0.2 Hz, order 2) is the program's built-in "Sweep preset"
(`SWEEP` in `processing/presets.py`); the window, features and classifier belong to a model, not
a preset.

| Pool | Group | n | Mean over 1–10 s (95 % CI) | t = 3 s | t = 6 s |
|---|---|---:|---|---|---|
| lda | all | 22 | 0.678 (0.626–0.730) | 0.749 (0.693–0.805) | 0.738 (0.653–0.824) |
| lda | included | 6 | 0.780 (0.724–0.836) | 0.850 (0.777–0.922) | 0.899 (0.856–0.943) |
| logistic | all | 22 | 0.673 (0.619–0.727) | 0.736 (0.680–0.791) | 0.737 (0.653–0.821) |
| logistic | included | 6 | 0.777 (0.718–0.837) | 0.827 (0.700–0.955) | 0.899 (0.814–0.985) |
| svm | all | 22 | 0.663 (0.610–0.717) | 0.705 (0.649–0.762) | 0.742 (0.658–0.825) |
| svm | included | 6 | 0.776 (0.716–0.836) | 0.799 (0.706–0.891) | 0.911 (0.808–1.013) |
| xgboost | all | 22 | 0.682 (0.629–0.736) | 0.726 (0.667–0.785) | 0.762 (0.683–0.840) |
| xgboost | included | 6 | 0.766 (0.711–0.820) | 0.805 (0.691–0.919) | 0.911 (0.826–0.996) |
| rbf_svm | all | 22 | 0.647 (0.588–0.706) | 0.722 (0.656–0.788) | 0.696 (0.595–0.797) |
| rbf_svm | included | 6 | 0.752 (0.688–0.817) | 0.789 (0.653–0.925) | 0.866 (0.754–0.979) |
| knn | all | 22 | 0.636 (0.593–0.678) | 0.682 (0.627–0.738) | 0.690 (0.627–0.753) |
| knn | included | 6 | 0.721 (0.653–0.790) | 0.771 (0.676–0.867) | 0.810 (0.705–0.916) |
| riemann | all | 22 | 0.577 (0.539–0.614) | 0.589 (0.543–0.636) | 0.614 (0.545–0.682) |
| riemann | included | 6 | 0.622 (0.539–0.706) | 0.587 (0.448–0.725) | 0.715 (0.588–0.841) |
| minirocket | all | 22 | 0.614 (0.581–0.646) | 0.609 (0.556–0.662) | 0.646 (0.590–0.702) |
| minirocket | included | 6 | 0.668 (0.612–0.723) | 0.672 (0.568–0.776) | 0.743 (0.724–0.763) |
| overall | all | 22 | 0.673 (0.619–0.727) | 0.736 (0.680–0.791) | 0.737 (0.653–0.821) |
| overall | included | 6 | 0.777 (0.718–0.837) | 0.827 (0.700–0.955) | 0.899 (0.814–0.985) |
| default | all | 22 | 0.672 (0.629–0.716) | 0.749 (0.702–0.796) | 0.748 (0.677–0.819) |
| default | included | 6 | 0.748 (0.687–0.810) | 0.792 (0.688–0.897) | 0.866 (0.816–0.916) |

Paired, on the mean over t = 1–10 s; Wilcoxon two-sided, Holm over the model comparisons within each group:

| Comparison | Group | n | Mean difference | t 95 % CI | Bootstrap 95 % CI | p | p (Holm) |
|---|---|---:|---:|---|---|---:|---:|
| overall minus default | all | 22 | +0.001 | -0.022 to +0.024 | -0.020 to +0.022 | 0.871 | 0.871 |
| lda minus overall | all | 22 | +0.005 | -0.009 to +0.019 | -0.008 to +0.018 | 0.495 | 0.989 |
| svm minus overall | all | 22 | -0.010 | -0.021 to +0.002 | -0.020 to +0.001 | 0.101 | 0.303 |
| xgboost minus overall | all | 22 | +0.009 | -0.019 to +0.038 | -0.016 to +0.038 | 0.987 | 0.989 |
| rbf_svm minus overall | all | 22 | -0.026 | -0.050 to -0.002 | -0.049 to -0.006 | 0.038 | 0.189 |
| knn minus overall | all | 22 | -0.037 | -0.070 to -0.004 | -0.068 to -0.007 | 0.048 | 0.190 |
| riemann minus overall | all | 22 | -0.096 | -0.136 to -0.057 | -0.134 to -0.062 | 0.000 | 0.001 |
| minirocket minus overall | all | 22 | -0.059 | -0.093 to -0.026 | -0.091 to -0.029 | 0.004 | 0.024 |
| overall minus default | included | 6 | +0.029 | -0.014 to +0.071 | +0.001 to +0.057 | 0.156 | 0.156 |
| lda minus overall | included | 6 | +0.003 | -0.050 to +0.056 | -0.030 to +0.043 | 1.000 | 1.000 |
| svm minus overall | included | 6 | -0.001 | -0.035 to +0.033 | -0.023 to +0.021 | 0.938 | 1.000 |
| xgboost minus overall | included | 6 | -0.012 | -0.066 to +0.043 | -0.041 to +0.031 | 0.438 | 1.000 |
| rbf_svm minus overall | included | 6 | -0.025 | -0.071 to +0.022 | -0.057 to +0.009 | 0.312 | 1.000 |
| knn minus overall | included | 6 | -0.056 | -0.106 to -0.006 | -0.092 to -0.023 | 0.062 | 0.312 |
| riemann minus overall | included | 6 | -0.155 | -0.267 to -0.043 | -0.235 to -0.080 | 0.031 | 0.219 |
| minirocket minus overall | included | 6 | -0.109 | -0.190 to -0.029 | -0.170 to -0.057 | 0.031 | 0.219 |

Mean balanced accuracy against time since onset:

| t (s) | overall_all | default_all | overall_included | default_included |
|---:|---:|---:|---:|---:|
| -5 | 0.245 | 0.231 | 0.111 | 0.110 |
| -4 | 0.266 | 0.256 | 0.111 | 0.139 |
| -3 | 0.290 | 0.319 | 0.106 | 0.197 |
| -2 | 0.337 | 0.366 | 0.189 | 0.254 |
| -1 | 0.418 | 0.455 | 0.341 | 0.376 |
| 0 | 0.492 | 0.514 | 0.442 | 0.467 |
| 1 | 0.606 | 0.609 | 0.598 | 0.597 |
| 2 | 0.673 | 0.714 | 0.715 | 0.765 |
| 3 | 0.736 | 0.749 | 0.827 | 0.792 |
| 4 | 0.741 | 0.775 | 0.860 | 0.854 |
| 5 | 0.760 | 0.775 | 0.899 | 0.894 |
| 6 | 0.737 | 0.748 | 0.899 | 0.866 |
| 7 | 0.714 | 0.682 | 0.905 | 0.810 |
| 8 | 0.667 | 0.635 | 0.827 | 0.748 |
| 9 | 0.582 | 0.547 | 0.665 | 0.625 |
| 10 | 0.514 | 0.488 | 0.575 | 0.530 |

Specification curve, 1256 configurations, mean test objective over all subjects: min 0.489, median 0.572, max 0.696; Pearson r between development and test means 0.94.

## Post hoc: selection optimism and signal quality

**Both analyses are post hoc and exploratory.** Neither was in the plan; both were chosen after
the development and test results above had been read. They feed the paper as steps 2b and 7 of
the [order of work](../paper-structure.md#order-of-work). No choice changes.

- **Commands:** `uv run --extra riemann python -m tools.experiments.sweep_develop_curves --record reports/experiments/data/rq4-sweep-finger-tapping --n-jobs 8`,
  then `uv run python -m tools.experiments.sweep_report --record reports/experiments/data/rq4-sweep-finger-tapping`
- **Run:** 2026-11-19 at `9ed58ee`. The tree held uncommitted report text, no code, so
  `develop-curves-two/settings.json` says dirty.
- **Data:** `develop-curves-two/` (the two configurations' development curves),
  `selection-optimism.csv` and `signal-quality.csv`; the paper's numbers are the
  `\sweepSelection…` and `\sweepQuality…` lines of `numbers.tex`.

**Development curves, scored again.** The development record keeps only objectives, so its values
at 3 and 6 s were gone. `sweep_develop_curves` scored the overall choice (`047b7c4010`) and the
program's default (`d97983d73e`) again on the 32 development splits. It used the sweep's code
and the development record's settings: splits cut for the whole grid's 10 s, seed 0, five replays.
All 64 objectives equal `develop/objectives.csv` exactly, and the five replayed pairs matched.

### Selection optimism (step 2b)

This is the shortcut of scoring the chosen configuration on the data that chose it. It is
measured on the 16 development subjects, the only ones with both a development and a test score.
Development scores run 3 and the test run 2, so each stage is read relative to the default on the
same split:

- the **development gain** is the chosen minus the default on development, the mean of a
  subject's two splits, as selection averaged them;
- the **test gain** is the same on the test (run 1 → 2);
- the **optimism** is the development gain minus the test gain, per subject.

The default is the program's (LDA's first configuration), so the overall choice's development
gain is 3.4 pp. The 3.9 pp quoted above is against logistic regression's own default (0.671).

- **The gain is a third of what development showed.** On development the choice is +0.034 above
  the default (t CI +0.015 to +0.053). On the test the same 16 show +0.010 (−0.021 to +0.040).
  The optimism is +0.025 (t CI −0.004 to +0.053, bootstrap −0.002 to +0.050, Wilcoxon
  p = 0.13; positive for 9 of the 16). The direction is the expected one, but with 16 subjects
  it isn't distinguishable from 0.
- **At 3 and 6 s** (descriptive) the optimism is +0.051 and +0.036. On the test the choice is at
  or below the default there (−0.014 and −0.002).
- **Per model** (context only, not for the paper): the linear models and MiniRocket lose
  2–4 pp of their development gain on the test. The other four keep it (optimism −0.007 to
  +0.004): their development gains of 4.5–5.6 pp hold on the test.

The overall choice against the program's default, the 16 development subjects; mean (t-based 95 % CI). Gains are chosen minus default; the optimism is the development gain minus the test gain:

| | Mean over 1–10 s | t = 3 s | t = 6 s |
|---|---|---|---|
| Chosen, development | 0.710 (0.646 to 0.773) | 0.719 (0.647 to 0.792) | 0.810 (0.728 to 0.892) |
| Default, development | 0.676 (0.621 to 0.731) | 0.682 (0.618 to 0.746) | 0.776 (0.696 to 0.856) |
| Development gain | +0.034 (+0.015 to +0.053) | +0.037 (+0.005 to +0.070) | +0.034 (+0.013 to +0.056) |
| Chosen, test | 0.694 (0.625 to 0.763) | 0.769 (0.703 to 0.834) | 0.764 (0.656 to 0.873) |
| Default, test | 0.685 (0.626 to 0.743) | 0.783 (0.727 to 0.839) | 0.766 (0.672 to 0.861) |
| Test gain | +0.010 (-0.021 to +0.040) | -0.014 (-0.075 to +0.047) | -0.002 (-0.042 to +0.038) |
| Optimism | +0.025 (-0.004 to +0.053) | +0.051 (-0.017 to +0.120) | +0.036 (-0.012 to +0.085) |

Optimism of the overall choice, mean over t = 1–10 s, n = 16: +0.025, t 95 % CI -0.004 to +0.053, bootstrap 95 % CI -0.002 to +0.050, Wilcoxon two-sided p = 0.130.

Each model's chosen configuration against that model's default, the development subjects, mean over t = 1–10 s; mean (t-based 95 % CI):

| Pool | Chosen | Default | Development gain | Test gain | Optimism |
|---|---|---|---|---|---|
| lda | `1e800e36b8` | `d97983d73e` | +0.030 (+0.014 to +0.047) | +0.006 (-0.024 to +0.037) | +0.024 (-0.004 to +0.052) |
| logistic | `047b7c4010` | `d65a0f1d83` | +0.039 (+0.021 to +0.057) | +0.011 (-0.013 to +0.034) | +0.028 (-0.000 to +0.057) |
| svm | `7d0a12a554` | `d65a0f1d83` | +0.037 (+0.021 to +0.053) | -0.000 (-0.023 to +0.023) | +0.037 (+0.012 to +0.062) |
| xgboost | `23e435b687` | `83954d1189` | +0.046 (+0.019 to +0.073) | +0.042 (+0.018 to +0.066) | +0.004 (-0.023 to +0.030) |
| rbf_svm | `0cb08bf6b9` | `9249f2a977` | +0.051 (+0.031 to +0.072) | +0.048 (+0.029 to +0.068) | +0.003 (-0.023 to +0.029) |
| knn | `e7f25fa9d1` | `cd596893dc` | +0.056 (+0.025 to +0.087) | +0.064 (+0.020 to +0.107) | -0.007 (-0.049 to +0.034) |
| riemann | `db7ca0112d` | `1df5a87a5b` | +0.045 (+0.000 to +0.090) | +0.045 (-0.002 to +0.092) | +0.000 (-0.041 to +0.041) |
| minirocket | `25759f4a1a` | `c45c884064` | +0.033 (+0.010 to +0.056) | +0.011 (-0.019 to +0.042) | +0.022 (-0.017 to +0.060) |

### Signal quality (step 7)

The six good-signal subjects (the inclusion rule fixed in advance, see Plan) against the other
16, on the test's 22, under the overall choice and under the default. The rule was fixed before
the data; comparing the two groups was chosen after. Under the default some scores are tied, so
the Mann–Whitney p comes from the normal approximation with tie correction; under the choice it
is exact.

- **The six score higher under both configurations:** by 14.3 pp under the choice (p = 0.021) and
  10.4 pp under the default (p = 0.020).
- This doesn't show that signal quality causes the difference (see R2 in the
  [evidence map](../evidence-map.md)). There is no second multi-subject dataset to confirm it on.

Test objective (mean over t = 1–10 s) of the included subjects against the other ones; mean (t-based 95 % CI), Mann–Whitney two-sided:

| Pool | Included | Other | Difference | p |
|---|---|---|---:|---:|
| overall | n = 6: 0.777 (0.718 to 0.837) | n = 16: 0.634 (0.572 to 0.696) | +0.143 | 0.021 |
| default | n = 6: 0.748 (0.687 to 0.810) | n = 16: 0.644 (0.592 to 0.695) | +0.104 | 0.020 |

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

- **Fixed timing.** Before onset (t = −5 … 0 s) the chosen configuration's curve is below chance
  (0.25 to 0.49), as the default's is (0.23 to 0.51), and at t = 1 s both are at 0.61. Nothing
  there suggests it scores by tracking the 20 s cycle, and its 4 s window is shorter than the
  default's 10 s. Step 5 checks the choice on jittered timing.
- **The six.** With n = 6 a Wilcoxon test can't go below p = 0.031; their results are descriptive.
- **Development and test share people and a run.** The 16 development subjects are among the 22,
  and run 1 is the training run in both stages; only the scored run (2, not 3) is new.
- **One dataset and one label scheme** (L1, rest vs tap).
