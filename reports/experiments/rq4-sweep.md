# RQ4 sweep: every dataset chooses its own configuration

_On the open-access test, the configuration chosen on development (logistic regression,
Butterworth 0.02–0.2 Hz order 2, common average on, 6 s window, mean and slope per second) scores
0.703 for the 22 (95 % CI 0.652–0.754, chance 0.50; 0.718 on development). No model's own choice
differs from it after Holm, and selection optimism is +0.15 pp (p = 0.82). On the own recordings,
the nested leave-one-run-out result is 0.700 (0.673–0.727) for the balanced order and 0.898
(0.873–0.922) for the fixed order. Per-second features beat whole-window features on every
dataset, and more so for longer windows._

- **Status:** pre-specified, on data already seen. Every unit ran as the committed
  [sweep plan](../sweep-plan.md) says, the open-access test against a choice committed before it
  ran; but the open-access run 2 (the first sweep's test) and both own recordings (their records)
  had been analysed before the plan was written. See Deviations for the 22 configurations that
  can't be fitted.
- **RQ:** RQ4 (the model comparison included); its choices feed the regimes, finger-scheme and
  own-recording records
- **Paper elements:** Fig. 4a and 4b, C4, R1, R10, R11
- **Plan committed:** `fb79cfe` (plan and tool, 2026-11-24); the open-access choice frozen in
  `5d492a3` (`open-develop/chosen.csv`) before the test ran
- **Run:** open-access development and both own recordings 2026-11-25 at `642844f`, clean tree
  (committed in `5d492a3` and `99fc607`); open-access test 2026-11-25 at `286e4a7`, clean tree
  (committed in `821e0ca`)
- **Command:** `uv run python -m tools.experiments.rq4_sweep run --bucket <container> --unit …`,
  then `rq4_sweep fetch` and `rq4_sweep collect --unit <unit>` for each unit; the tables below and
  `numbers.tex` from `PYTHONUTF8=1 uv run python -m tools.experiments.rq4_sweep numbers`
- **Data:** `reports/experiments/data/rq4-sweep/`: one folder per unit (`open-develop/`,
  `open-test/`, `own-balanced/`, `own-fixed/`) and the derived files `open-subjects.csv`,
  `curve.csv`, `comparisons.csv`, `choices.csv`, `nested.csv`, `resolution.csv`, `counts.csv` and
  `numbers.tex`

This record replaces [the first sweep's](rq4-sweep-finger-tapping.md). The selection rule, the
grid and their reasons are in the [sweep plan](../sweep-plan.md), the one place they are written
down; this record says how they were applied and what came out. Configuration ids are shared across
models, so a configuration is always a model and an id.

## Plan

| | |
|---|---|
| Data | `finger-tapping-2025` runs 1–3 (S15 and S23 have one run and aren't used; S25 isn't read); `eps-finger-tapping-2026` sub-02 (balanced order, runs 1–5) and sub-03 (fixed order, runs 1–4). |
| Subjects | Open access: develop on the 16 with three runs, test on all 22 with two; the six with good signal (S01, S05, S06, S09, S11, S20, at most 2 bad pairs in runs 1 and 2) reported next to the 22. Own recordings: one subject each. |
| Labels | L1, rest vs tap, chance 0.50, balanced accuracy. Own recordings: the records' rest class (balanced: still + late rest; fixed: the 10 s rest), each run's first trial left out. |
| Signal, input, models | The [sweep plan's](../sweep-plan.md#what-is-tuned) axes: 814 configurations per model, 4070 in all, the same on every unit (`rq4_grid.py`): the input factorial (684 per model) and the screen (130 per model). Five models: shrinkage LDA, logistic regression, linear SVM, XGBoost, RBF SVM, all class-balanced. |
| Selection | Open access: per model and overall, the best mean development objective (each subject averaged over run 1 → 3 and 3 → 1, then the 16), with the delay tie-breaker. Own recordings: nested leave-one-run-out, each graded run chosen on the inner folds of the other runs ([plan](../sweep-plan.md#the-own-recordings-nested-leave-one-run-out)). A configuration that fails on any split or fold can't be chosen there. |
| Test | Open access: train run 1, score run 2, all 22, once. Own recordings: each graded run scored by its fold's choice, trained on the other runs; the graded runs pooled. |
| Metrics | The mean balanced accuracy over t = 1–10 s; the curve from −5 to 10 s; the level before onset (−5 to −1 s). |
| Statistics | Open access: subjects as n, mean with t-based 95 % CI. Each model's choice minus the overall choice, paired over the 22: Wilcoxon two-sided, Holm over the four models; the six alongside (with n = 6 a Wilcoxon test can't go below p = 0.031). Selection optimism: development minus test of the overall choice per development subject (16), one Wilcoxon test. Own recordings: CIs from the bootstrap over trials, each class resampled, 10,000 draws, seed 0, as the own records. |

## Runs

Each unit is a set of jobs: one subject (or own recording) under at most 12 configurations that
share one input (`rq4_sweep.py`). Machines shared the jobs through a queue in an Azure Blob Storage
container (`rq4_queue.py`); every job file holds the commit it ran at, and `collect` refuses jobs of
mixed commits.

- **Development and own recordings:** 17,694 jobs at `642844f` on Modal (100 containers), a Google
  Cloud VM and a laptop. The jobs' own times add up to 12.2 h (open-access development), 25.1 h
  (balanced) and 4.9 h (fixed order) of CPU (`settings.json`, `cpu_seconds`).
- **Test:** 21,626 jobs at `286e4a7`, after the development record was committed. Between the two
  commits only the queue and the own recordings' `collect` changed (`git diff 642844f 286e4a7 --
  tools src`); `collect` checked that the test's configurations are the development record's, id
  for id. The jobs' own times add up to 8.9 h.
- **Identity:** on both open-access units the five seeded split × configuration pairs replayed in a
  headless session matched exactly (`settings.json`, `replayed`).
- **Failures:** 22 configurations per unit fail on every split and fold, by design (Deviations);
  every other fit succeeded. `counts.csv`: 4070 configurations per unit, 4048 scored.

## Results

### Open access

- **The overall choice** is logistic regression `d3db289f1a`: Butterworth 0.02–0.2 Hz, order 2,
  standard Beer–Lambert, common average on, CBSI off, the dataset's bad-pair thresholds, HbO+HbR,
  a 6 s window with {mean, slope} per second (6 parts per feature), every feature kept, no spatial
  PCA, label delay 0, all training windows, C = 1. It is a point of the input factorial.
- **The tie-breaker decided it.** The best development objective was logistic regression
  `72ce32f8b9` at 0.727 (a 10 s window per second); `d3db289f1a` is within 1 pp (0.718) and has
  the smallest total delay there.
- **Development 0.718 (0.649–0.787) for the 16, test 0.703 (0.652–0.754) for the 22.** The six with
  good signal score 0.797 (0.736–0.858).
- **Its delay, as facts:** the filter's group delay at 0.1 Hz is 1.91 s; the window is 6 s, with
  one value of each feature per second, the last of them over the window's last second; label
  delay 0.
- **The test curve** (the 22): 0.286 before onset (95 % CI 0.200–0.371), 0.512 at 0 s, a peak of
  0.812 at 4 s, back to 0.498 at 10 s. The six: 0.152 before onset, 0.475 at 0 s, a peak of 0.928
  at 5 s. Below chance before onset, as in the first sweep: in the fixed cycle the window before
  a trial's onset holds the previous trial, of the other class, so a model that reads it
  correctly scores below chance there.
- **Models: none differs from the overall choice after Holm.** On the test, each model's own
  choice minus the overall choice, for the 22: linear SVM −1.5 pp (Holm p = 0.49), LDA −0.8 pp,
  RBF SVM −0.2 pp, XGBoost +0.2 pp (Holm p = 1 each). For the six all four are within ±1.2 pp,
  Holm p = 1.
- **Selection optimism is +0.15 pp** (t 95 % CI −2.7 to +3.0 pp, bootstrap −2.2 to +2.8 pp,
  Wilcoxon p = 0.82; positive for 7 of the 16): the 16 development subjects score 0.718 on
  development and 0.716 on the test.
- **Spread (Fig. 4a):** over the 4048 scored configurations the test objective runs from 0.307 to
  0.722 (median 0.669).

Open access, each pool's choice: development (the 16) and test (the 22, the six); mean over 1–10 s (t-based 95 % CI):

| Pool | Model | Configuration | Dev, 16 | Test, 22 | Test, 6 |
|---|---|---|---|---|---|
| lda | lda | `97f2758fe2` | 0.714 (0.649–0.779) | 0.695 (0.640–0.751) | 0.786 (0.723–0.849) |
| logistic | logistic | `d3db289f1a` | 0.718 (0.649–0.787) | 0.703 (0.652–0.754) | 0.797 (0.736–0.858) |
| svm | svm | `6b19fc23f5` | 0.724 (0.656–0.792) | 0.687 (0.630–0.745) | 0.809 (0.761–0.856) |
| xgboost | xgboost | `a668bce356` | 0.711 (0.646–0.776) | 0.704 (0.650–0.759) | 0.803 (0.751–0.854) |
| rbf_svm | rbf_svm | `9141a586d2` | 0.715 (0.646–0.784) | 0.701 (0.651–0.751) | 0.800 (0.733–0.867) |
| overall | logistic | `d3db289f1a` | 0.718 (0.649–0.787) | 0.703 (0.652–0.754) | 0.797 (0.736–0.858) |

Paired, on the test's mean over 1–10 s; Wilcoxon two-sided, Holm over the four models within each group; the optimism is development minus test for the 16, one test:

| Comparison | Group | n | Mean | t 95 % CI | Bootstrap 95 % CI | p | p (Holm) |
|---|---|---:|---:|---|---|---:|---:|
| lda minus overall | all | 22 | −0.008 | −0.031 to +0.016 | −0.029 to +0.014 | 0.590 | 1.000 |
| svm minus overall | all | 22 | −0.015 | −0.035 to +0.004 | −0.034 to +0.002 | 0.122 | 0.488 |
| xgboost minus overall | all | 22 | +0.002 | −0.017 to +0.021 | −0.016 to +0.019 | 0.972 | 1.000 |
| rbf_svm minus overall | all | 22 | −0.002 | −0.014 to +0.010 | −0.013 to +0.009 | 0.823 | 1.000 |
| lda minus overall | good | 6 | −0.011 | −0.057 to +0.036 | −0.043 to +0.021 | 0.562 | 1.000 |
| svm minus overall | good | 6 | +0.012 | −0.017 to +0.040 | −0.008 to +0.032 | 0.562 | 1.000 |
| xgboost minus overall | good | 6 | +0.006 | −0.035 to +0.047 | −0.022 to +0.035 | 1.000 | 1.000 |
| rbf_svm minus overall | good | 6 | +0.003 | −0.022 to +0.027 | −0.014 to +0.019 | 0.688 | 1.000 |
| optimism | all | 16 | +0.002 | −0.027 to +0.030 | −0.022 to +0.028 | 0.816 | – |

The overall choice's mean test curve (t-based 95 % CI); peak over 0–10 s in bold:

| t (s) | All 22 | Good 6 |
|---:|---|---|
| -5 | 0.211 (0.138–0.285) | 0.075 (-0.003–0.153) |
| -4 | 0.228 (0.151–0.304) | 0.098 (0.014–0.182) |
| -3 | 0.273 (0.178–0.369) | 0.089 (0.036–0.142) |
| -2 | 0.326 (0.217–0.435) | 0.194 (0.004–0.385) |
| -1 | 0.390 (0.266–0.513) | 0.301 (0.018–0.584) |
| 0 | 0.512 (0.408–0.615) | 0.475 (0.200–0.750) |
| 1 | 0.597 (0.509–0.685) | 0.621 (0.392–0.850) |
| 2 | 0.731 (0.671–0.791) | 0.738 (0.596–0.881) |
| 3 | 0.789 (0.737–0.841) | 0.855 (0.725–0.985) |
| 4 | **0.812 (0.753–0.870)** | 0.911 (0.823–0.998) |
| 5 | 0.786 (0.710–0.861) | **0.928 (0.853–1.003)** |
| 6 | 0.772 (0.694–0.850) | 0.906 (0.825–0.987) |
| 7 | 0.737 (0.639–0.835) | 0.927 (0.886–0.968) |
| 8 | 0.689 (0.576–0.801) | 0.832 (0.646–1.018) |
| 9 | 0.617 (0.487–0.747) | 0.710 (0.402–1.017) |
| 10 | 0.498 (0.390–0.607) | 0.542 (0.255–0.829) |

### Own recordings: nested leave-one-run-out

Each graded run's configuration was chosen on the inner folds of the other runs (balanced: 4 inner
folds training on 3 runs; fixed order: 3 inner folds training on 2), then trained on all the other
runs and scored on the graded run. The graded runs are pooled.

- **Balanced order (sub-02): 0.700 (bootstrap 95 % CI 0.673–0.727)** over 5 folds and 205 trials;
  0.502 before onset (0.470–0.535). The folds chose four different configurations of four models,
  none at the base point: their inner objectives are 0.718–0.736, their graded runs 0.657–0.736.
- **Fixed order (sub-03): 0.898 (0.873–0.922)** over 4 folds and 120 trials; 0.050 before onset
  (0.025–0.079). Every fold chose the base signal (Butterworth 0.02–0.2 Hz, order 2, no common
  average) with windows of 4–7 s, LDA or XGBoost: inner objectives 0.906–0.926, graded runs
  0.863–0.930.
- **Delays, as facts.** Balanced folds 1–3 chose label delay D = 3 s, so those models switch about
  3 s after onset by training; the pooled balanced curve stays at 0.47–0.54 up to 4 s and reaches
  0.80 at 6 s. Balanced fold 4 chose a causal linear detrend, whose group delay isn't known; the
  collected mean total delay (3.24 s) counts only its W/2 and is a lower bound. Every fixed-order
  fold has label delay 0 and a group delay of 1.92 s.
- **Training windows:** balanced folds 4 and 5 chose training windows within one trial; every
  other fold, and every open-access choice, trains on all windows.
- **The plain leave-one-run-out spread is descriptive only** (Fig. 4a): balanced 0.432–0.738
  (median 0.603), fixed order 0.131–0.926 (median 0.863), over 4048 configurations each. Nothing is
  chosen from it, and its best is above the nested result by selection on the graded runs.

Every choice's settings; the filter's group delay at 0.1 Hz (none known for a detrend); chosen on: development (open access) or the inner folds (own); graded: the test's 22 or the graded run:

| Unit | Run | Pool | Model | Configuration | Filter | Band (Hz) | Order | CAR | CBSI | Quality | W (s) | Resolution | Features | Measures | Kept | PCA | D (s) | Training windows | Setting | Filter delay (s) | Chosen on | Graded |
|---|---:|---|---|---|---|---|---:|---|---|---|---:|---|---|---|---|---:|---:|---|---|---:|---:|---:|
| open-develop | – | lda | lda | `97f2758fe2` | butterworth | 0.03–0.2 | 2 | off | off | dataset | 4 | window | mean+slope | hbo+hbr | all | 0 | 0 | all | shrinkage-auto | 2.22 | 0.714 | 0.695 |
| open-develop | – | logistic | logistic | `d3db289f1a` | butterworth | 0.02–0.2 | 2 | on | off | dataset | 6 | second | mean+slope | hbo+hbr | all | 0 | 0 | all | C-1 | 1.91 | 0.718 | 0.703 |
| open-develop | – | svm | svm | `6b19fc23f5` | butterworth | 0.02–0.1 | 2 | off | off | dataset | 4 | window | mean+slope | hbo+hbr | all | 0 | 0 | all | C-1 | 3.39 | 0.724 | 0.687 |
| open-develop | – | xgboost | xgboost | `a668bce356` | butterworth | 0.02–0.2 | 2 | on | off | dataset | 7 | second | mean+slope+peak | hbo+hbr | all | 0 | 0 | all | depth-3-trees-200 | 1.91 | 0.711 | 0.704 |
| open-develop | – | rbf_svm | rbf_svm | `9141a586d2` | butterworth | 0.02–0.2 | 2 | on | off | dataset | 5 | window | mean+slope | hbo+hbr | 80 | 0 | 0 | all | C-10-gamma-0.001 | 1.91 | 0.715 | 0.701 |
| open-develop | – | overall | logistic | `d3db289f1a` | butterworth | 0.02–0.2 | 2 | on | off | dataset | 6 | second | mean+slope | hbo+hbr | all | 0 | 0 | all | C-1 | 1.91 | 0.718 | 0.703 |
| own-balanced | 1 | overall | svm | `678e42b5c8` | butterworth | 0.02–0.2 | 1 | on | on | sci-0.8-cv-7.5 | 2 | window | mean+slope+peak | hbt | 80 | 2 | 3 | all | C-0.1 | 1.11 | 0.718 | 0.712 |
| own-balanced | 2 | overall | xgboost | `568c9ad38e` | exponential_moving_average | 0.005–0.5 | 4 | off | off | sci-0.75-cv-10 | 8 | second | mean+slope+skewness+kurtosis | hbo+hbr | 20 | 1 | 3 | all | depth-3-trees-200 | 1.17 | 0.729 | 0.691 |
| own-balanced | 3 | overall | xgboost | `568c9ad38e` | exponential_moving_average | 0.005–0.5 | 4 | off | off | sci-0.75-cv-10 | 8 | second | mean+slope+skewness+kurtosis | hbo+hbr | 20 | 1 | 3 | all | depth-3-trees-200 | 1.17 | 0.729 | 0.709 |
| own-balanced | 4 | overall | logistic | `c1341ca48d` | detrend | – | – | on | on | sci-0.8-cv-7.5 | 5 | second | mean+slope+variance | hbt | 20 | 2 | 0 | within-trial | C-1 | unknown | 0.736 | 0.736 |
| own-balanced | 5 | overall | lda | `78918c7f4e` | exponential_moving_average | 0.03–0.5 | 1 | on | on | sci-0.75-cv-10 | 1 | window | mean+slope+peak | hbo+hbr | all | 1 | 0 | within-trial | shrinkage-auto | 0.73 | 0.719 | 0.657 |
| own-fixed | 1 | overall | lda | `0072e3b0ca` | butterworth | 0.02–0.2 | 2 | off | off | dataset | 7 | second | mean+slope | hbo+hbr | 80 | 0 | 0 | all | shrinkage-auto | 1.92 | 0.916 | 0.907 |
| own-fixed | 2 | overall | xgboost | `4e8d2dd2b9` | butterworth | 0.02–0.2 | 2 | off | off | dataset | 4 | second | mean+slope+variance | hbo+hbr | all | 0 | 0 | all | depth-3-trees-200 | 1.92 | 0.926 | 0.863 |
| own-fixed | 3 | overall | lda | `c360891eab` | butterworth | 0.02–0.2 | 2 | off | off | dataset | 4 | window | mean+slope | hbo+hbr | all | 2 | 0 | all | shrinkage-auto | 1.92 | 0.906 | 0.893 |
| own-fixed | 4 | overall | xgboost | `7b1f4a62dd` | butterworth | 0.02–0.2 | 2 | off | off | dataset | 6 | second | mean+slope+skewness+kurtosis | hbo+hbr | all | 0 | 0 | all | depth-3-trees-200 | 1.92 | 0.908 | 0.930 |

Own recordings, nested leave-one-run-out: the graded runs pooled; 95 % CIs from the bootstrap over trials. The plain leave-one-run-out spread is descriptive only:

| Unit | Folds | Trials | Objective (CI) | Before onset (CI) | Plain min, median, max |
|---|---:|---:|---|---|---|
| own-balanced | 5 | 205 | 0.700 (0.673–0.727) | 0.502 (0.470–0.535) | 0.432, 0.603, 0.738 |
| own-fixed | 4 | 120 | 0.898 (0.873–0.922) | 0.050 (0.025–0.079) | 0.131, 0.863, 0.926 |

The per-model choices of every fold are in `own-*/nested-choices.csv`, the pooled trials in
`own-*/nested-trials.csv`.

### Input factorial: per second against whole window (Fig. 4b)

Each pair differs only in resolution, at each model's base point: the same model, window,
feature set, count kept and common average. On every dataset the per-second features score higher
on average at every window of 2–10 s, and the gain grows with the window: on the open-access test
from +0.4 pp at 2 s to +1.8 pp at 10 s (+1.2 pp over all pairs, higher in 71 % of them), on the
balanced order from +1.8 to +7.0 pp (+4.9 pp, 99 %) and on the fixed order from +1.4 to +3.2 pp
(+2.6 pp, 74 %). On the open-access development it is +0.7 pp over all pairs (`open-develop/`,
not in the figure).

Input factorial: per second minus whole window, mean over the pairs that differ only in resolution (5 models × 6 feature sets × 3 counts kept × 2 references = 180 per window); share of pairs above 0 in brackets:

| W (s) | open-test | own-balanced | own-fixed |
|---:|---|---|---|
| 2 | +0.004 (0.65) | +0.018 (0.93) | +0.014 (0.73) |
| 3 | +0.007 (0.68) | +0.031 (0.98) | +0.023 (0.76) |
| 4 | +0.008 (0.54) | +0.041 (0.99) | +0.026 (0.64) |
| 5 | +0.009 (0.59) | +0.047 (0.99) | +0.022 (0.53) |
| 6 | +0.012 (0.66) | +0.052 (1.00) | +0.026 (0.67) |
| 7 | +0.016 (0.79) | +0.057 (1.00) | +0.030 (0.73) |
| 8 | +0.019 (0.79) | +0.059 (1.00) | +0.030 (0.84) |
| 9 | +0.018 (0.81) | +0.063 (1.00) | +0.028 (0.86) |
| 10 | +0.018 (0.89) | +0.070 (1.00) | +0.032 (0.92) |
| all | +0.012 (0.71) | +0.049 (0.99) | +0.026 (0.74) |

| Unit | Configurations | Per model | Factorial | Failed | Scored |
|---|---:|---:|---:|---:|---:|
| open-develop | 4070 | 814 | 3420 | 22 | 4048 |
| open-test | 4070 | 814 | 3420 | 22 | 4048 |
| own-balanced | 4070 | 814 | 3420 | 22 | 4048 |
| own-fixed | 4070 | 814 | 3420 | 22 | 4048 |

The paper's numbers are the `\sweep…` lines of `numbers.tex`, generated with the tables above.

## Deviations

- **22 configurations can't be fitted, on every unit.** Every screen point with training windows
  within one trial and a 10 s window (each model's, at label delay 0, 3 or 6 s) fails with "no
  training windows": the trials are 10 s, so no 10 s window fits inside one. The plan didn't
  foresee it; it now says so. These configurations are scored NaN, kept in `failures.csv` (704 rows
  on development, 484 on the test, 330 and 220 fits on the own recordings), and can't be chosen.
  They are 22 of 4070; no other fit failed.
- **The test ran at `286e4a7`, not at the development's `642844f`.** Only the queue and the own
  recordings' `collect` changed between them, and `collect` checked the test's configurations
  against the committed development record.
- **Left out by plan, not deviations:** the Riemannian tangent space and MiniRocket (dropped from
  this sweep on 2026-11-24) and kNN (the lowest model in the first sweep). The first sweep's
  comparison with the program's default configuration isn't made.

## Limits

- **Data already seen.** The grid was designed with the first sweep's development results (the
  base point, high-pass 0.02 Hz, the common average as an axis); the open-access run 2 was that
  sweep's test, and both own recordings were analysed in their records. Nothing was chosen on
  them here, but they aren't new.
- **Development and test share people and run 1** on the open access: the 16 development subjects
  are among the 22, and run 1 trains in both stages.
- **One subject per own recording.** The nested CIs are over trials of one person; with 3 or 2
  training runs per inner fold the folds choose different configurations, and the choice can't be
  read as that recording's best setting.
- **Delays.** Total delay (group delay plus W/2) is the tie-breaker's measure, not the model's
  latency: a model reads its features, and with per-second features the last second of the window
  is visible on its own. A linear detrend's delay isn't known, and label delay D adds its own
  switch time.
- **The six with good signal.** With n = 6 their tests are reported but can't carry a claim.
- **Fixed timing on the open access.** The curve below chance before onset comes from the fixed
  rest–tap cycle (the [early-rise record](early-rise-rest-vs-tap.md)); one label scheme, L1.
