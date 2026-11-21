# Sweep plan: RQ4, on finger-tapping-2025

What the sweep searches, on which data it chooses, and the sources behind each choice. Steps 1
and 2 of the paper plan's [order of work](paper-structure.md#order-of-work). This file is the one
place the selection rule is written down. It is kept to the current state as decisions change; git
keeps the history.

The sweep answers RQ4, the model comparison included, and it is the tuning step for the rest of
the paper. It runs on finger-tapping-2025 and selects on rest vs tap (L1) only. The chosen
configuration is then used unchanged for the finger schemes, the RQ3 regimes and the own
recording ([decision](paper-structure.md#decisions)). Sport2 is
[on hold](paper-structure.md#on-hold-sport2).

A fit plus prediction takes well under a second, so the grid can be large. The limit is how many
configurations the choosing data can tell apart, not compute: the more configurations are
compared on the same data, the more the winner's score is inflated by chance (Cawley & Talbot
2010; Varoquaux et al. 2017).

## Decisions

| Question | Decision |
|---|---|
| Selection rule | **Develop on run 3, test on run 1 → 2.** Every choice is made on development splits that never touch run 2. The test split is scored once, after the choice is committed. It replaces nested leave-one-subject-out. |
| Configurations | **One for all subjects**, per model, plus one overall: the pipeline RQ1–RQ3 use, on every label scheme. |
| Who informs the choice | **Every subject with three runs**, whatever their signal quality. |
| What is reported | All 22 on run 1 → 2 as the primary result; the six with good signal next to them, as a subgroup whose rule was fixed in advance. |
| Models | Compared here and nowhere else: each model's chosen configuration on the test split, paired per subject. |
| Additions | Every filter, feature and model that adds **no delay** is built and swept. That excludes the Kalman and HRF filters. |
| Objective | The mean balanced accuracy over t = 1–10 s, as before. **Tie-breaker on delay:** among the configurations within 1 pp of the best objective, the one with the smallest total delay (the filter's group delay at 0.1 Hz plus W/2) is chosen. A configuration whose delay isn't known (a linear detrend) can't win on delay. A tie goes to the grid's first configuration. |

## Data policy: choices never see the reported test

**The rule, for every dataset.** Every choice is made on development data that shares nothing
with the reported test part. The test part is scored once, after the chosen configuration is
committed. Development scores can be looked at, and the grid changed and rerun, as often as
needed.

### finger-tapping-2025

*Every choice was made on run 3; the reported numbers train on run 1 and test on run 2, which no
choice saw.* That sentence is what the paper says.

```
R1 ──── R2 ──── R3
develop:  train R1 → score R3, and train R3 → score R1   (the 16 with ≥ 3 runs)
test:     train R1 → score R2                            (all 22, scored once)
```

| | Subjects | Splits |
|---|---|---|
| Develop (choose) | The 16 with ≥ 3 runs: S02, S04, S05, S06, S08, S09, S10, S11, S13, S14, S16, S17, S20, S21, S22, S24 | R1 → R3 and R3 → R1: 32 splits |
| Test (once) | All 22 with ≥ 2 runs | R1 → R2: exactly the [run-to-run](../docs/development/experiments/run-to-run.md) record's split |
| Reported | All 22 as the primary result; the 6 with good signal (S01, S05, S06, S09, S11, S20) as a subgroup | – |

- **No leak.** Run 1 trains in both development and test, which is allowed: training data isn't
  test data. Run 2 never enters a development split, and the launcher refuses one that does.
- **Development after the test.** Run 3 was recorded after run 2, but no information from run 2
  reaches it, since no model in development sees run 2. The sweep is a one-off design choice, like
  picking defaults from a pilot, not the per-session calibration. The paper says so in one
  sentence.
- **R3 → R1** doubles the development data and touches no test run. It only informs the choice and
  is never reported. It can be dropped for a one-direction version.
- **Which runs.** Only runs 1–3 are used. S02 and S04 have more. S15 and S23 have one run and are
  left out. The 6 subjects with two runs, S01 among them, are test-only.
- **Same shape.** Development and test both train on one run and score another, as the app
  calibrates on one run. Run 1 → 3 spans a longer gap than run 1 → 2.
- **The good-signal subgroup** is found on the reported runs (1 and 2) with the fixed rule: at
  most 2 bad pairs at SCI < 0.6 or CV > 15 % in each. This is the run-to-run record's rule and
  gives its six. The tools call it inclusion.
- **Paired comparison.** The test split is the run-to-run record's, so every subject has the
  default pipeline against the chosen one on the identical split.
- **Bad-pair thresholds** as a sweep axis change only which pairs a model reads, never which
  subjects count.
- **The choice.** Per model, the configuration with the best mean development objective: each
  subject is first averaged over its two splits, then the 16 are averaged. Overall, the best
  across models. Within 1 pp of a pool's best, the smallest total delay wins (the
  [tie-breaker](#decisions)). The screen showed why: once high-pass is 0.02 Hz, windows of 5–10 s
  score within about 1 pp of each other, a difference well inside the noise of choosing the best
  of many, while a shorter window answers sooner, which matters for a real-time pipeline. The
  margin was fixed before the refine round's record was scored.
- **Across subjects, not within one.** Within a single subject, a few trials per fold would
  mostly fit noise, so the choice rests on all 16 subjects' splits.
- **What a model tunes itself** (shrinkage, regularisation) is tuned inside the training run,
  leaving out one group of trials at a time. That is part of its fitting, not of the sweep.
- **Fixed timing.** Rest and tapping alternate on a fixed 20 s cycle in this dataset, and LDA is
  already at 0.61 one second after onset
  ([run to run](../docs/development/experiments/run-to-run.md)). So a configuration can score by
  tracking the cycle, and the sweep may favour that. The check is step 5 of the order of work: the
  chosen configuration against the default on the own recording, whose rests are jittered. The
  paper names it as a limitation.
- **Already seen.** Run 2 was scored in [run to run](../docs/development/experiments/run-to-run.md),
  and run 3, the last run of 14 of the 16, in the
  [classifier comparison](../docs/development/experiments/classifier-comparison.md) (M9), both
  with default settings. Nothing was chosen on them. The record says so.

### The own recording

Nothing is chosen on the own recordings. The configuration chosen above runs unchanged on both,
with balanced class weights, each run held out once
([predictable order](experiments/own-recording-predictable.md),
[balanced order](experiments/own-recording-balanced.md)).

Sport2's splits, if it comes back, are in its
[on-hold note](../docs/development/experiments/sanity-run.md#sport2-on-hold).

### Designs considered

All four give one configuration for every subject.

| Design | For | Against |
|---|---|---|
| **Develop on run 3** (chosen) | All 22 and the six reported on run 1 → 2, the run-to-run split, so every number is paired with the defaults. Free iteration. One sentence explains it. | Development runs after the test run in time, and two-run subjects inform nothing. |
| Develop on runs 1 ↔ 2, test on 2 → 3 | Development matches the test's run gap best. | The six's numbers mix splits (five on 2 → 3, S01 on 1 → 2) and isn't comparable with run to run. |
| Develop inside run 1 (rounds 1–2 → 3) | Every choice made within the calibration run, on all 24 subjects. | Ignores the shift between runs, and has about 10 trials per subject. |
| Subject split (choose on the 16 excluded, test the six) | Simple. | Tuned on the noisier subjects, and only the six are reported. |

Two things are not allowed. Picking the best configuration by its test score and reporting that
score: with about ±6 pp of uncertainty per comparison, the best of many is inflated by chance
alone. And selecting a separate configuration for every t, which multiplies the comparisons.

Nested leave-one-subject-out, the paper plan's earlier rule, is fair only when the sweep is run
once without looking; it also gives each subject its own configuration. `nested_selection` stays
in the tools, unused here.

## Search procedure

1. **Time it.** A dry run on S05 for the default and for the slowest new model (MiniRocket). The
   rough estimate is about 1 s per split and configuration, so the 32 development splits on 4
   processes take about 8 s per configuration.
2. **Screen (development).**
   - **One factor at a time** around the default, every axis, to see which axes matter.
   - A **seeded random sample** of the joint space, the same count per model, drawn from each
     model's valid sub-space. Random search finds good settings in fewer trials than a grid when
     few axes matter (Bergstra & Bengio 2012).
3. **Refine (development).** A factorial over the axes that mattered. More rounds are allowed,
   each its own development record.
   - **On finger-tapping-2025** (grid `refine`): the screen showed two axes that each raised the
     linear models' objective on their own, high-pass 0.02 Hz (+3 to +4 pp) and windows of 5–6 s
     (+2 to +3 pp), but never tried them together at the base point. The refine grid is the screen
     grid, unchanged, plus the factorial high-pass {0.01, 0.02} Hz × every window length around
     each model's base point: the 6 points per model it doesn't already hold, 48 in all, so every
     model keeps the same budget (157). Selection and the test run on the whole refine grid, so
     the screen's points still compete.
4. **Freeze.** Commit the record with the chosen configurations, per model and overall. That
   commit is the pre-registration.
5. **Test once.** Score every configuration of the final grid on the test splits. The chosen ones
   are the result. The spread over all configurations is RQ4's post-hoc specification curve
   (Steegen et al. 2016; Simonsohn, Simmons & Nelson 2020), which shows how much the pipeline
   matters, as the many-teams studies did (Botvinik-Nezer et al. 2020; FRESH, L16).

**What the paper takes from it** (F3 in the [evidence map](evidence-map.md#figures-and-tables)):

- **Panel a**: every configuration's test objective against its total delay, labelled post hoc.
  The total delay is the filter's group delay at 0.1 Hz plus half the window (W/2). A linear
  detrend has no known filter delay, so those points are placed at W/2 and marked.
- **Panel b**: each model's chosen configuration, as its paired difference from the overall
  choice over the 22 subjects.
- **The numbers of F2's rest-vs-tap panel**: the overall choice's test curve.

## What is tuned

Every axis below is built and in the grid ([grid.py](../tools/experiments/grid.py)); the notes say
how. Everything is causal. Latency comes only from the filter's group delay and the window length
(a window mean lags by about W/2). Both are axes, and the sweep records each configuration's group
delay. L-numbers are rows of the [evidence map](evidence-map.md).

### Signal

One preset per combination, processed once per run.

| Axis | Values | Notes | Delay | Source |
|---|---|---|---|---|
| Filter family | Butterworth (`sosfilt`), moving average, EMA, detrend only | – | Group delay, recorded | Filter choice changes accuracy (Khan et al. 2020); Butterworth is the most common (Hocke et al. 2018); EMA in Cui et al. 2010 |
| Low-pass | 0.1, 0.15, 0.2, 0.3, 0.5 Hz | – | Lower cutoff, more delay | 0.2 Hz now; 0.15 Hz in Khan et al. 2021 |
| High-pass | off, 0.005, 0.01, 0.02 Hz; causal linear detrend | Off and detrend only with the moving average and EMA, since the standard Butterworth is a band-pass | Small; a detrend's isn't known | Must stay well below the 0.05 Hz task cycle (10 s on, 10 s off) |
| Order | 1–4 | – | Higher order, more delay | 4th order in Khan et al. 2020, 2021 |
| OD / Beer–Lambert | Standard, TS implementation | – | None | M10.4 |
| Common-average reference | off / on | The median over each measure's channels at each sample, after the filter | None | Shared systemic physiology (L18); PCA form in Zhang et al. 2005 |
| CBSI | off / on | After the filter and the common average. α, the SD ratio of HbO to HbR, from each pair's samples since the baseline's end up to the current one: Hb exists only from the baseline's end, so α can't be frozen there | None | Cui, Bray & Reiss 2010. It only matched HbO there (L2). |
| Bad-pair thresholds | The dataset's (SCI 0.6 / CV 15 %); flag nothing; 0.75 / 10 %; 0.8 / 7.5 % | Set at the baseline's end; they change which pairs a model reads as missing, not the signal. A model doesn't hold them, so a chosen pair of thresholds goes into the dataset's settings to run in the app | None | Pollonini et al. 2014, 2016; QT-NIRS (0.75); FRESH (L16) |

### Window and labels

| Axis | Values | Source |
|---|---|---|
| Window W | 2, 3, 4, 5, 6, 8, 10 s. Not 12 s: every run's second trial starts 10 s after the baseline ends, and a 12 s window would grade it later than the others do. A trial that starts less than W_max − ½ s after the test run's baseline ends isn't scored, so every window length grades the same trials (the first trial, at the baseline's end, is left out; the default never graded it within 1–10 s) | L6, L12; Benerradi et al. 2023; Hong, Naseer & Kim 2015 |
| Label delay D | 0–4 s, whole seconds | Training names the class D s before a window's end, so a model switches about D s after each onset. D = 0 is the default ([tools](../docs/development/tools.md#experiments)). |
| Step | 1 s, fixed | The tools refuse > 1 s |

### Input

| Axis | Values | Notes | Source |
|---|---|---|---|
| Measures | HbO, HbR, HbO+HbR, HbT | – | Cui et al. 2010: HbO+HbR best, HbT worst (L2) |
| Feature set | {mean}, {mean, slope} (now), {mean, peak}, {mean, slope, peak, minimum}, + variance, + skewness and kurtosis, k-segment means (k = 2, 3, 5, 10) | The 3-segment means are the thirds | Naseer & Hong 2015; Naseer et al. 2016 (L13: mean + peak best, skewness and kurtosis lowest); Buccino et al. 2016 (L14); Cui et al. 2010 (L1) |
| Features kept (`select_best`) | all, 10, 20, 40, 80 | All for the Riemannian model and MiniRocket, which read every channel's series | Cui et al. 2010 (L3); Robinson et al. 2016 (L10); Nazeer et al. 2020 |
| Spatial PCA | off; remove the first 1 or 2 components | A model step, per feature, fitted on the training rest windows | Zhang et al. 2005. Fitted inside training (Yücel et al. 2021, L4). |

### Models

Every model gets the same number of configurations (BenchNIRS, L5): its one-factor-at-a-time points,
then a random sample up to the same count. A model's first setting is the program's default.

| Model | Settings | Notes | Source |
|---|---|---|---|
| Shrinkage LDA | shrinkage auto, 0.1, 0.4, 0.8 | – | Blankertz et al. 2011; L5 |
| Logistic regression | C 1, 0.01, 0.1, 10 | – | – |
| Linear SVM | C 1, 0.01, 0.1, 10 | – | Cui et al. 2010; Robinson et al. 2016 |
| XGBoost | depth 3 × 200 trees (the default), and depth {2, 4} × trees {100, 300} | – | Chen & Guestrin 2016 |
| RBF SVM | C {1, 10} × γ {scale, 0.001} | Scale is 1 / the number of standardised features | Khan et al. 2020; BenchNIRS |
| kNN | k 5, 11, 21, 41 | – | BenchNIRS |
| Riemannian tangent space + LR | shrinkage {Ledoit–Wolf, 0.5} × C {1, 0.1} | Block-diagonal covariance (one block per measure) of the k-segment means, k ≥ 3: from 2 segments Ledoit–Wolf's shrinkage is 0 and the covariance can't be inverted; the optional extra `riemann` (`pyriemann`) | Barachant et al. 2012; Näher et al. 2025 (L19) |
| MiniRocket + ridge | ridge α 1, 0.1, 10, 100 | On the 10 segment means (its kernels need 9 values or more); our own numpy version of the multivariate MiniRocket | Dempster, Schmidt & Webb 2021 |

### Left out

| Option | Why |
|---|---|
| Kalman filter, HRF matched filter, FIR band-pass | They add delay: an HRF filter several seconds; an FIR filter (N − 1)/2 samples, which is about 128 s for Pinti et al. 2019's 1000th order |
| TDDR, spline and wavelet motion correction | Not causal: they work on the whole recording (Fishburn et al. 2019). An RQ3 regime at most. |
| CNN, LSTM, GRU | No gain over classical models on small data (BenchNIRS) |

## Records

- `reports/experiments/rq4-sweep-finger-tapping.md`, with its data in
  `reports/experiments/data/<name>/`. The development rounds are exploratory; the test is
  confirmatory against the committed choice.
- The launcher runs a stage:
  `uv run python -m tools.experiments.sweep_dataset --dataset finger-tapping-2025 --stage develop --grid refine --out <record>`.
  The test stage (`--stage test --development <record>`) refuses to run until the development
  record is committed and the tree is clean.
- The tools are described in [tools.md](../docs/development/tools.md#experiments): the grid, the
  launcher and development selection.

## Sources

Already in [references.bib](references.bib): Khan et al. 2021 (`khan2021fingers`), Cui et al.
2010 (`cui2010speeded`), Naseer & Hong 2015 (`naseer2015review`), Naseer et al. 2016
(`naseer2016features`), Buccino et al. 2016 (`buccino2016hybrid`), Robinson et al. 2016
(`robinson2016realtime`), Hong, Naseer & Kim 2015 (`hong2015threeclass`), Yücel et al. 2021
(`yucel2021best`), Yücel et al. 2025, FRESH (`yucel2025fresh`), Benerradi et al. 2023, BenchNIRS
(`benerradi2023benchnirs`), Näher et al. 2025 (`naher2025riemannian`), Pinti et al. 2019
(`pinti2019filtering`), Tachtsidis & Scholkmann 2016 (`tachtsidis2016false`).

New, each checked before it goes into the bib:

- Cawley & Talbot 2010, JMLR 11:2079–2107. <https://www.jmlr.org/papers/v11/cawley10a.html>
- Varoquaux et al. 2017, NeuroImage 145:166–179. <https://arxiv.org/abs/1606.05201>
- Bergstra & Bengio 2012, JMLR 13:281–305. <https://jmlr.org/papers/v13/bergstra12a.html>
- Steegen et al. 2016, Perspect. Psychol. Sci. 11(5):702–712.
- Simonsohn, Simmons & Nelson 2020, Nat. Hum. Behav.
- Botvinik-Nezer et al. 2020, Nature (NARPS).
  <https://link.springer.com/article/10.1038/s41586-020-2314-9>
- Khan R.A. et al. 2020, J. Healthc. Eng., doi 10.1155/2020/9152369.
  <https://search.emarefa.net/en/detail/BIM-1186696-cortical-tasks-based-optimal-filter-selection-an-fnirs-study>
- Hocke et al. 2018, Algorithms 11(5):67. <https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6428450/>
- Hong, Khan & Hong 2018, Front. Hum. Neurosci. 12:246.
  <https://www.frontiersin.org/articles/10.3389/fnhum.2018.00246>
- Blankertz et al. 2011, NeuroImage 56(2):814–825.
- Fishburn et al. 2019, NeuroImage 184:171–179. <https://pmc.ncbi.nlm.nih.gov/articles/PMC6230489>
- Cui, Bray & Reiss 2010 (CBSI), NeuroImage 49:3039–3046.
- Nazeer et al. 2020, Sensors 20(23):6995. <https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7730208/>
- Barachant et al. 2012, IEEE TBME 59(4):920–928.
- Dempster, Schmidt & Webb 2021, KDD '21. <https://arxiv.org/abs/2012.08791>
- Chen & Guestrin 2016, KDD '16.
- Pollonini et al. 2014, Hear. Res. 309:84–93; Pollonini et al. 2016, Biomed. Opt. Express
  7(12):5104. The QT-NIRS thresholds as MNE uses them:
  <https://mne.tools/mne-nirs/dev/auto_examples/general/plot_22_quality.html>
- Zhang et al. 2005, J. Biomed. Opt. 10(1):011014. *Not opened yet; to verify.*
