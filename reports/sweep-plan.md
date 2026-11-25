# Sweep plan: RQ4, every dataset choosing its own configuration

What the sweep searches, on which data each dataset chooses, and the sources behind each axis.
This file is the one place the selection rule is written down. It is kept to the current state;
git keeps the history (the first sweep's plan is at `83057c2`).

The sweep answers RQ4, the model comparison included, and it is the tuning step for the rest of
the paper. It is run again from scratch (decided 2026-11-24) for two reasons:

1. **The first sweep's features were always computed over the entire window.** Slope, peak,
   minimum, variance, skewness and kurtosis existed only as one value per window (only the mean had
   segment sets, and those stood alone), so recent change could only reach a model through a short
   window. Each feature is now built at two resolutions, over the whole window or per second, for
   every feature set and every window length.
2. **It chose only on the open-access dataset's fixed design.** Nothing was optimised for the
   balanced or fixed-order recordings, which then ran the open-access choice. Now every dataset
   chooses its own configuration, and a configuration is never graded on a dataset other than the
   one it was chosen on.

Its results replace every number that depends on the chosen configuration: the offline-only
regimes, the finger schemes, the three own records, Figs. 3 and 4 and Table II.

## Decisions

| Question | Decision |
|---|---|
| Who chooses | **Each dataset for itself.** The open-access dataset on its development splits; each own recording by nested leave-one-run-out ([data policy](#data-policy-choices-never-see-the-reported-test)). |
| Configurations | One per dataset (for the open-access dataset, one for all its subjects), plus one per model on the open-access dataset for the model comparison. |
| What is reported | Open-access: all 22 on run 1 → 2, the six with good signal next to them. Own recordings: the held-out runs of the nested procedure, pooled, with the records' statistics. |
| Labels | Rest vs tap (L1) chooses. The finger schemes reuse the configuration their dataset chose for L1. |
| Objective | The mean balanced accuracy over t = 1–10 s. **Tie-breaker on delay:** among the configurations within 1 pp of the best objective, the one with the smallest total delay (the filter's group delay at 0.1 Hz plus W/2). A configuration whose delay isn't known (a linear detrend) can't win on delay. A tie goes to the grid's first configuration. |
| Class weights | Balanced in every model, on every dataset: LDA with equal priors, logistic regression and both SVMs with `class_weight="balanced"`, XGBoost with balanced sample weights. |
| Decision rules | The balanced record's A/B rule and the fixed-order record's reading rule apply unchanged to the new results. |

## Data policy: choices never see the reported test

**The rule, for every dataset.** Every choice is made on data that shares nothing with the part
it is graded on, within the same dataset.

### finger-tapping-2025

Unchanged from the first sweep: develop on run 3, test on run 1 → 2.

```
R1 ──── R2 ──── R3
develop:  train R1 → score R3, and train R3 → score R1   (the 16 with ≥ 3 runs)
test:     train R1 → score R2                            (all 22, scored once)
```

| | Subjects | Splits |
|---|---|---|
| Develop (choose) | The 16 with ≥ 3 runs: S02, S04, S05, S06, S08, S09, S10, S11, S13, S14, S16, S17, S20, S21, S22, S24 | R1 → R3 and R3 → R1: 32 splits |
| Test (once) | All 22 with ≥ 2 runs | R1 → R2 |
| Reported | All 22 as the primary result; the 6 with good signal (S01, S05, S06, S09, S11, S20) as a subgroup | – |

- **No leak.** Run 2 never enters a development split, and the launcher refuses one that does.
- **The choice.** Per model, the configuration with the best mean development objective: each
  subject averaged over its two splits, then the 16 averaged. Overall, the best across models, with
  the tie-breaker.
- **Most subjects have two runs**, so a nested leave-one-run-out isn't possible here; the
  development split is the dataset's own held-out data.
- **The trial rule.** A trial that starts less than W_max − ½ s (9.5 s) after the scored run's
  baseline ends isn't scored, so every window length grades the same trials. W_max stays 10 s, so
  the test grades the same trials as the first sweep.

### The own recordings: nested leave-one-run-out

Each own recording is one subject: the balanced order (sub-02, 5 runs) and the fixed order (sub-03,
4 runs). The predictable order (sub-01, the appendix) isn't swept: it shows the order effect with
the open-access choice, as its record does, and needs no tuned configuration for that.

```
for each run k (the graded run):
    inner: leave one run out over the other runs only
           → every configuration's objective over the inner held-out runs, pooled
           → the choice, with the tie-breaker
    train the chosen configuration on all other runs → score run k
pool the graded runs → the curve, its CIs and tests, as in the records
```

- **Run k never helps choose the configuration that grades it.** Choosing the best configuration
  by plain leave-one-run-out over all runs would grade on the choosing data, and the best of
  thousands is inflated by chance alone.
- **Folds.** Balanced: 5 outer folds, each with 4 inner folds training on 3 runs. Fixed order: 4
  outer folds, each with 3 inner folds training on 2 runs. The inner fold of outer run k that
  leaves out run j trains on the same runs as the inner fold of outer run j that leaves out run k,
  so one fit predicts both: 15 fits per configuration for the balanced order (5 + 10), 10 for the
  fixed order (4 + 6).
- **Each outer fold may choose a different configuration.** The record lists each fold's choice.
  The paper says the configuration was chosen within each training set by leave one run out.
- **The records' statistics stay**: the bootstrap over trials, the within-run label permutation and
  the per-trial sign flip, Holm over the four schemes. They stay valid because the choice never
  sees the graded run's labels.
- **Every configuration's plain leave-one-run-out score** is also kept, for the figure's spread
  only. Nothing is chosen from it.
- **A smaller grid helps here.** Choosing from thousands of configurations on three runs of one
  subject inflates the inner winner by chance, which shows as a lower, noisier nested result. The
  grid is kept to axes with a reason to matter for that.
- **Late rests and trials.** The rest class and the trial rule are the records': the cued rest plus
  the late rest in the balanced and predictable orders, the 10 s rest in the fixed order, each
  run's first trial left out.

## Search procedure

Two blocks per model, the same size for every model, both scored on every split of every dataset.

1. **The input factorial** (the core question): window 1–10 s × feature set × resolution ×
   features kept {all, 20, 80} × common-average reference {off, on}, at each model's base point.
   With a 1 s window the two resolutions are the same, so it has one.
   (6 sets × 2 resolutions × 9 windows (2–10 s) + 6 sets × 1 s) × 3 counts kept × 2:
   **684 points per model**.
2. **The screen of the other axes**: one factor at a time around the base point (the signal axes,
   label delay, training windows, measures, spatial PCA and the model's settings), then a seeded
   random sample of 100 points of the model's full joint space (seed 0). About **130 points per
   model**.

**The base point.** Butterworth 0.02–0.2 Hz, order 2, standard Beer–Lambert, CBSI off, the
dataset's bad-pair thresholds, HbO+HbR, label delay 0, all training windows, no spatial PCA, and
the model's base setting ([models](#models)). On the factorial's axes, which the screen varies
around, it is the first sweep's overall choice: a 4 s window, {mean, slope} over the whole window,
every feature kept, no common average. The first sweep's development showed a high-pass of
0.02 Hz raising every model (+2.3 to +4.0 pp against 0.01 Hz) and the common average raising every
model (+0.4 to +4.5 pp), so the factorial runs on that signal and the common average is one of its
axes. This uses the first sweep to design the grid; nothing is chosen from it.

**Why label delay is in the screen.** The objective scores 1–10 s after onset, and a model trained
with delay D switches about D s after onset, so D costs accuracy by design: in the first sweep's
development, D = 3 s lost 5–8 pp and D = 4 s 7–13 pp for every model. It stays as screen points
around every base, where it can still win on a dataset whose response comes late.

About 815 configurations per model and 4,100 in all. Then:

3. **Freeze.** Commit the open-access development record with the chosen configurations, per model
   and overall. The own recordings' nested choices are made inside their run and need no freeze.
4. **Test once.** Score every configuration on the open-access test split. The chosen ones are the
   result. Selection optimism (development minus test for the choice) is reported as before.

## What is tuned

Everything is causal. Latency comes only from the filter's group delay and the window length (a
window mean lags by about W/2). Both are axes, and the sweep records each configuration's group
delay. L-numbers are rows of the [evidence map](evidence-map.md).

### Signal

One preset per combination, processed once per run. As in the first sweep, with a high-pass of
0.03 Hz added.

| Axis | Values | Notes | Delay | Source |
|---|---|---|---|---|
| Filter family | Butterworth (`sosfilt`), moving average, EMA, detrend only | – | Group delay, recorded | Filter choice changes accuracy (Khan et al. 2020); Butterworth is the most common (Hocke et al. 2018); EMA in Cui et al. 2010 |
| Low-pass | 0.1, 0.15, 0.2, 0.3, 0.5 Hz | – | Lower cutoff, more delay | 0.2 Hz now; 0.15 Hz in Khan et al. 2021 |
| High-pass | off, 0.005, 0.01, 0.02, **0.03** Hz; causal linear detrend | Off and detrend only with the moving average and EMA, since the standard Butterworth is a band-pass. 0.03 Hz is added because 0.02 Hz, the edge of the first grid, was best there | Small; a detrend's isn't known | Below the 0.05 Hz task cycle of the fixed design (10 s on, 10 s off); the balanced design's cycle is about 0.03–0.045 Hz, so 0.03 Hz is a screen point, not the base |
| Order | 1–4 | – | Higher order, more delay | 4th order in Khan et al. 2020, 2021 |
| OD / Beer–Lambert | Standard, TS implementation | – | None | M10.4 |
| Common-average reference | off / on, **a factorial axis** | The median over each measure's channels at each sample, after the filter | None | Shared systemic physiology (L18); PCA form in Zhang et al. 2005 |
| CBSI | off / on | After the filter and the common average; α from each pair's samples since the baseline's end | None | Cui, Bray & Reiss 2010. It only matched HbO there (L2). |
| Bad-pair thresholds | The dataset's (SCI 0.6 / CV 15 %); flag nothing; 0.75 / 10 %; 0.8 / 7.5 % | Set at the baseline's end; they change which pairs a model reads as missing | None | Pollonini et al. 2014, 2016; QT-NIRS (0.75); FRESH (L16) |

### Window and labels

| Axis | Values | Source |
|---|---|---|
| Window W | **1–10 s, every second.** Not 12 s: every run's second trial starts 10 s after the baseline ends | L6, L12; Benerradi et al. 2023; Hong, Naseer & Kim 2015 |
| Label delay D | **0, 3 and 6 s**, screen points ([why](#search-procedure)). Training names the class D s before a window's end, so a model switches about D s after each onset. 0: no delay, the base. 6 s: the haemodynamic response's peak, about 6 s after stimulus onset. 3 s: halfway to the peak | Cui et al. 2010 (`cui2010speeded`; checked, [literature check](literature-check.md) 7.2) |
| **Training windows** (new) | **all**, the base: every window with a class at its label time e − D; **within one trial**: only the windows whose span, shifted by D, holds no marker, so no class change or pause falls inside them. Training only: every window is still predicted and scored. With a 10 s window none fits within a 10 s trial, so the 22 within-trial points at W = 10 s can't be fitted: they fail by design and are recorded in each unit's `failures.csv` | A long window that ends shortly after onset is labelled with the new class while it mostly holds the old one; per-second features make that mix visible to the model | Introduced here |
| Step | 1 s, fixed | The tools refuse > 1 s |

### Input

| Axis | Values | Notes | Source |
|---|---|---|---|
| Measures | HbO, HbR, HbO+HbR, HbT | – | Cui et al. 2010: HbO+HbR best, HbT worst (L2) |
| Feature set | {mean}, {mean, slope}, and {mean, slope} plus one of: peak, minimum, variance, skewness and kurtosis | Each set beyond {mean, slope} adds one feature, so each feature's effect reads directly. The k-segment means are gone: per-second resolution covers them | Naseer & Hong 2015; Naseer et al. 2016 (L13); Buccino et al. 2016 (L14); Cui et al. 2010 (L1) |
| **Resolution** (new) | **whole window**: each feature once per channel; **per second**: each feature once per channel and per 1 s part of the window, in time order (W parts) | Skewness and kurtosis stay whole-window at both resolutions: a 1 s part holds 4–5 samples. Per second, peak and minimum over 4–5 samples come close to the mean. Parts as the k-segment means divide samples (neighbours share a boundary sample when the samples don't divide evenly) | Introduced here |
| Features kept (`select_best`) | all, 20, 80 | Fitted on the training windows only. In the first sweep 10–80 lowered the linear models by 1.4–4.1 pp and raised the RBF SVM by at most 0.7 pp; per-second features make many more, so selection stays an axis at three levels | Cui et al. 2010 (L3); Robinson et al. 2016 (L10); Nazeer et al. 2020 |
| Spatial PCA | off; remove the first 1 or 2 components | A model step, per feature, fitted on the training rest windows | Zhang et al. 2005; Yücel et al. 2021 (L4) |

### Models

Every model gets the same number of configurations (BenchNIRS, L5). The base setting, the first
listed, is the model's best in the first sweep's development where that was more than 1 pp above
its first setting (only the RBF SVM: C 10, γ 0.001 scored +3.6 pp); otherwise its first setting.

| Model | Settings (base first) | Source |
|---|---|---|
| Shrinkage LDA | shrinkage auto, 0.1, 0.4, 0.8 | Blankertz et al. 2011; L5 |
| Logistic regression | C 1, 0.01, 0.1, 10 | – |
| Linear SVM | C 1, 0.01, 0.1, 10 | Cui et al. 2010; Robinson et al. 2016 |
| XGBoost | depth 3 × 200 trees, and depth {2, 4} × trees {100, 300} | Chen & Guestrin 2016 |
| RBF SVM | C 10 × γ 0.001, then C {1, 10} × γ scale and C 1 × γ 0.001 | Khan et al. 2020; BenchNIRS |

### Left out

| Option | Why |
|---|---|
| Riemannian tangent space, MiniRocket | Dropped from this sweep (decided 2026-11-24) |
| kNN | Dropped: the lowest model in the first sweep's development (0.585 against LDA's 0.676) |
| Kalman filter, HRF matched filter, FIR band-pass | They add delay: an HRF filter several seconds; an FIR filter (N − 1)/2 samples |
| TDDR, spline and wavelet motion correction | Not causal: they work on the whole recording (Fishburn et al. 2019) |
| CNN, LSTM, GRU | No gain over classical models on small data (BenchNIRS) |

## What the paper takes from it

- **Fig. 4a:** every configuration's mean balanced accuracy over 1–10 s against its total delay,
  coloured by dataset as Fig. 3b: the open-access test blue, the own fixed order pink, the own
  balanced order green. Filled markers per second, open markers whole window. The open-access spread
  is its test score; each own recording's is its plain leave-one-run-out score (descriptive). The
  marked point per colour is that dataset's fair result: the open-access choice on its test, and
  each own recording's nested result (its folds' mean delay).
- **Fig. 4b:** per second minus whole window against window length (1–10 s), one line per dataset,
  from the input factorial at each model's base point.
- **The model comparison:** each model's open-access choice on the test, as its paired difference
  from the overall choice over the 22.
- **Downstream:** the regimes and finger schemes use the open-access choice; the own records use
  their nested procedure.

## Compute

About 79 fits per configuration: 32 development and 22 test splits on the open-access dataset, 15
for the balanced order nested and 10 for the fixed order. 4,070 configurations (814 per model),
about 320,000 fits, single-threaded, run on a rented many-core VM.

**Calibrated** (18 jobs across the units, 10 processes on a laptop): about 395 vCPU-hours in all.
Open-access development 86, test 59, balanced order 201 (15 fits of 3–4 runs each, each predicting
one or two runs), fixed order 50. A fit with its predictions takes 1.6–3.6 s on the open-access
dataset and 8–17 s on the balanced order, by model. The costliest single job (the balanced order,
per-second 10 s windows) took about 50 min, which bounds the wall time from below.

- **Jobs:** one subject (or own recording) under all the configurations that share one input
  (752 inputs), run by `tools/experiments/rq4_sweep.py` (`run`, `collect`, `calibrate`).

- **Features once per input:** a window's features depend on the signal, the window, the feature
  set and the resolution, not on the label delay, the training windows, the features kept or the
  model. They are computed once per input and reused.

- **Calibrate first:** a dry run on a sample of configurations, per-second features with 10 s
  windows among them, gives the real time per fit before the VM is sized
  (`rq4_sweep calibrate`).
- **One thread per process** (BLAS, OpenMP and XGBoost), one process per vCPU.
- **Checkpoints:** each job's scores are written when it finishes (`data/sweeps/rq4/<unit>/`),
  so a run resumes where it stopped.

## Records

- `reports/experiments/rq4-sweep.md` replaces `rq4-sweep-finger-tapping.md`, with its data in
  `reports/experiments/data/rq4-sweep/`: the open-access development and test, and the own
  recordings' nested and plain scores.
- The balanced and fixed-order records and the regimes and finger-scheme records are run again
  with the new choices; each says so in its Deviations. The predictable record reruns with the
  open-access choice.

## Sources

Already in [references.bib](references.bib): Khan et al. 2021 (`khan2021fingers`), Cui et al.
2010 (`cui2010speeded`), Naseer & Hong 2015 (`naseer2015review`), Naseer et al. 2016
(`naseer2016features`), Buccino et al. 2016 (`buccino2016hybrid`), Robinson et al. 2016
(`robinson2016realtime`), Hong, Naseer & Kim 2015 (`hong2015threeclass`), Yücel et al. 2021
(`yucel2021best`), Yücel et al. 2025, FRESH (`yucel2025fresh`), Benerradi et al. 2023, BenchNIRS
(`benerradi2023benchnirs`), Pinti et al. 2019 (`pinti2019filtering`), Tachtsidis & Scholkmann 2016
(`tachtsidis2016false`).

Not in the bib, checked when cited: Cawley & Talbot 2010; Varoquaux et al. 2017; Bergstra & Bengio
2012; Steegen et al. 2016; Khan R.A. et al. 2020; Hocke et al. 2018; Blankertz et al. 2011;
Fishburn et al. 2019; Cui, Bray & Reiss 2010 (CBSI); Nazeer et al. 2020; Chen & Guestrin 2016;
Pollonini et al. 2014, 2016; Zhang et al. 2005 (not opened yet).
