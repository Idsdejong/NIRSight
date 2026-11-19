# What zero-phase filtering and random k-fold add to rest vs tap

_For the 22, random k-fold adds 22.2 pp to the mean over t = 1–10 s (0.895 against 0.673 under
causal replay; paired 95 % CI +17.6 to +26.9 pp, Holm p < 0.001), and k-fold with zero-phase
filtering adds 23.0 pp (0.903; +18.4 to +27.7 pp, Holm p < 0.001). Every one of the 22 gains under
both. Zero-phase filtering alone adds 0.7 pp (0.680; −0.8 to +2.1 pp, Holm p = 0.26). It moves the
curve earlier, +3.2 pp over t = 1–4 s and −1.0 pp over 5–10 s, as R7 expected, but no single t
in 1–10 s differs from causal at 95 % except t = 10 s, where it is lower. K-fold doesn't decode
the response any better: it predicts each window's own label. Before onset it falls from 0.25–0.42
to 0.02–0.05, against chance 0.50. Nothing was retuned, so each gain is a lower bound._

- **Status:** confirmatory
- **RQ:** RQ3
- **Paper elements:** C3, T2, R7
- **Plan committed:** `9c92079`; the tool and its tests in `1feb0cb`, before the run
- **Run:** 2026-11-19, at `1feb0cb`, from a clean worktree of that commit (the main tree held
  unrelated uncommitted report edits). `settings.json` says clean.
- **Command:** `uv run python -m tools.experiments.offline_regimes --out reports/experiments/data/offline-regimes-rest-vs-tap --n-jobs 8`
  (with `PYTHONUTF8=1` when the output is redirected to a file on Windows; see Deviations)
- **Data:** `reports/experiments/data/offline-regimes-rest-vs-tap/`: `settings.json`,
  `subjects.csv`, `curves-regimes.csv`, `over-time.csv`, `comparisons.csv`; the paper's numbers
  are the `\regimes…` lines of `numbers.tex`

Step 4 of the [order of work](../paper-structure.md#order-of-work), the "RQ3 regimes" decision.
The program is causal: every filter runs one sample at a time, and a model is scored on a run it
never saw. Two common offline practices are applied to the sweep's chosen configuration, one at a
time and then together, and **nothing is retuned**. Each difference from causal replay is
therefore a lower bound on what the practice adds: a configuration tuned under the practice could
gain more.

## Plan

| | |
|---|---|
| Data | `data/bids/finger-tapping-2025`, runs 1 and 2. S15 and S23 have one run and aren't used; S25 isn't read. |
| Subjects | All 22 with two runs, the primary result. The good-signal subgroup of the [sweep](rq4-sweep-finger-tapping.md), fixed there in advance (at most 2 pairs flagged bad, SCI < 0.6 or CV > 15 % over the baseline, in run 1 and in run 2): S01, S05, S06, S09, S11, S20, reported next to the 22 and descriptive only. |
| Labels | L1, rest vs tap, chance 0.50. Every score is a balanced accuracy. |
| Configuration | The sweep's overall choice, `L1-logistic-047b7c4010`, unchanged: Sweep preset (OD, Beer–Lambert, Butterworth band-pass 0.02–0.2 Hz, order 2), the dataset's baseline and quality thresholds, 4 s windows every 1 s, D = 0, mean and slope of HbO and HbR, every feature, logistic regression C = 1, seed 0. It is taken from the sweep's own grid (`GRIDS["refine"]`), as `early_rise` does. |
| Regime 1, causal | The sweep's test: train on run 1, score run 2, through the sweep's own `predict_causal` and scoring. **It must reproduce `rq4-sweep-finger-tapping/test/selected.csv` exactly** (every subject, every t from −5 to 10 s); otherwise the tool writes nothing. |
| Regime 2, zero-phase | The same split, but in both runs the band-pass runs forwards and backwards over the whole run (`scipy.signal.sosfiltfilt`, the same second-order sections as the causal filter, scipy's default padding), in place of the causal filter. It is applied to each channel of the Beer–Lambert tap (`hb`), over the run from its first sample, as the causal filter is; non-finite samples stay NaN and the finite ones are filtered together, as the causal filter skips them. Everything before it (OD, Beer–Lambert, the baseline window and the frozen quality flags) and after it (windows, features, model, scoring) is the program's. A guard: the causal filter rerun on the `hb` tap must equal the program's `filtered` tap exactly, so the regime replaces that filter and nothing else. |
| Regime 3, random k-fold | Causal filtering, each run processed on its own as in regime 1. Per subject, the labelled windows (a class at e − D) of runs 1 and 2 are pooled and split into 10 folds, stratified by class, shuffled with seed 0 (`StratifiedKFold(10, shuffle=True, random_state=0)`, windows in time order, run 1 first). A model is fitted on each fold's complement. Every window of both runs, before onset too, gets its prediction from the model of the fold it is in, which didn't train on it. A window without a class was trained on by no model; it gets fold 1's model. |
| Regime 4, both | Zero-phase filtering (regime 2) and random k-fold (regime 3) together, as a typical offline study does. |
| Trials | In every regime and run, the sweep's rule: a trial counts when it starts at least 9.5 s (W_max − ½ s of the sweep's grid) after its run's baseline ends. Regimes 1 and 2 score run 2's trials. Regimes 3 and 4 score the trials of runs 1 and 2: each run is scored on its own predictions, and the two runs' trials are pooled into one balanced accuracy per t (per class, the right trials over the counted ones of both runs). |
| Scoring | Every window scored, from −5 to 10 s since onset, in 1 s steps (`within_trial=False`), as the sweep. |
| Metrics | Primary: the mean balanced accuracy over t = 1–10 s. Secondary: the values at t = 3 and 6 s. The curve from −5 to 10 s. |
| Statistics | Subjects as n. Each regime, for the 22 and for the six: the mean, SD and t-based 95 % CI of each metric. **Regimes 2–4 against causal**, paired per subject: the mean difference with its t-based and bootstrap (10 000 resamples of subjects, seed 0) 95 % CIs and the two-sided Wilcoxon signed-rank p. **The three comparisons on the mean over 1–10 s, for the 22, are one family, Holm-corrected**; that is the confirmatory test. The values at 3 and 6 s, and everything for the six (n = 6 can't give a Wilcoxon p below 0.031), are descriptive. |
| Over time | The paired difference of each regime from causal at every t from −5 to 10 s: the mean and its t-based 95 % CI, for the 22 and the six. Descriptive. The level before onset is read from these differences at t = −5 … 0 s. |
| Expected (R7) | Stated in advance: **zero-phase filtering adds most at early t**. The causal band-pass delays the signal by about 1.9 s at 0.1 Hz; the zero-phase filter has no delay, so the response should reach the windows sooner. R7 holds when regime 2's paired difference from causal is larger, on average, over t = 1–4 s than over t = 5–10 s. No expectation is fixed for k-fold or for the size of any difference. |
| Outputs | `settings.json`; `subjects.csv` (per subject and regime: the three metrics and their differences from causal); `curves-regimes.csv` (per subject, regime and t: the balanced accuracy, its trials and the difference from causal); `over-time.csv` (the paired differences over time, per group); `comparisons.csv` (per group and comparison: the statistics, with Holm's p); `numbers.tex` through `paper_numbers`. `curves.csv` isn't used as a name, since git ignores it. |
| Run | From a committed tree, once. |

## Results

Run on 2026-11-19 at `1feb0cb` from a clean tree: 22 subjects, four regimes. The tables were
printed by the tool; nothing is typed by hand.

**Checks.**

- **The causal regime reproduces the sweep's test exactly:** all 462 values of
  `test/selected.csv` (22 subjects × t = −5 … 15 s) are equal. Its mean over 1–10 s is 0.673.
- **The zero-phase guard held** for every run: the causal band-pass rerun on the `hb` tap gave the
  program's `filtered` tap exactly. A unit test shows the zero-phase filter has no group delay on
  a 0.1 Hz wave packet, while the causal filter delays it by 1.91 s.
- **Trials:** regimes 1 and 2 score run 2's 29–30 trials per subject, regimes 3 and 4 score both
  runs' 58–60.
- **Windows without a class** (fold 1's model, see Plan): 218 (trial, t) cells were scored on
  one, about 5 per run. All of them lie in the last trial of a run at t = 11–15 s, past the
  reported −5 … 10 s (checked on S01 and S02). No reported number uses them.

**Levels.** Each regime, mean (t-based 95 % CI) over subjects; SD of the mean over 1–10 s:

| Regime | Group | n | Mean over 1–10 s | SD | t = 3 s | t = 6 s |
|---|---|---:|---|---:|---|---|
| causal | all | 22 | 0.673 (0.619 to 0.727) | 0.121 | 0.736 (0.680 to 0.791) | 0.737 (0.653 to 0.821) |
| causal | good | 6 | 0.777 (0.718 to 0.837) | 0.057 | 0.827 (0.700 to 0.955) | 0.899 (0.814 to 0.985) |
| zero_phase | all | 22 | 0.680 (0.625 to 0.734) | 0.123 | 0.766 (0.707 to 0.825) | 0.748 (0.653 to 0.842) |
| zero_phase | good | 6 | 0.775 (0.719 to 0.831) | 0.053 | 0.838 (0.745 to 0.931) | 0.915 (0.827 to 1.004) |
| kfold | all | 22 | 0.895 (0.876 to 0.914) | 0.043 | 0.970 (0.947 to 0.994) | 0.977 (0.962 to 0.991) |
| kfold | good | 6 | 0.923 (0.912 to 0.933) | 0.010 | 1.000 (1.000 to 1.000) | 0.994 (0.985 to 1.003) |
| both | all | 22 | 0.903 (0.887 to 0.920) | 0.038 | 0.981 (0.962 to 1.000) | 0.989 (0.976 to 1.001) |
| both | good | 6 | 0.926 (0.916 to 0.937) | 0.010 | 0.997 (0.990 to 1.004) | 1.000 (1.000 to 1.000) |

**Comparisons.** Regimes 2–4 minus causal, paired per subject; Wilcoxon two-sided; Holm over the
three comparisons on the mean over 1–10 s within each group. The test is the 22's; the six and the
values at 3 and 6 s are descriptive. A p printed as 0.000 is below 0.001 (k-fold and both for the
22: 4.8 × 10⁻⁷, Holm 1.4 × 10⁻⁶).

| Comparison | Group | Metric | Mean difference | t 95 % CI | Bootstrap 95 % CI | p | p (Holm) |
|---|---|---|---:|---|---|---:|---:|
| zero_phase minus causal | all | objective | +0.007 | -0.008 to +0.021 | -0.007 to +0.019 | 0.258 | 0.258 |
| zero_phase minus causal | all | at_3s | +0.030 | -0.013 to +0.074 | -0.009 to +0.070 | 0.285 | – |
| zero_phase minus causal | all | at_6s | +0.011 | -0.017 to +0.039 | -0.015 to +0.037 | 0.440 | – |
| kfold minus causal | all | objective | +0.222 | +0.176 to +0.269 | +0.179 to +0.266 | 0.000 | 0.000 |
| kfold minus causal | all | at_3s | +0.235 | +0.185 to +0.285 | +0.189 to +0.280 | 0.000 | – |
| kfold minus causal | all | at_6s | +0.240 | +0.162 to +0.317 | +0.170 to +0.313 | 0.000 | – |
| both minus causal | all | objective | +0.230 | +0.184 to +0.277 | +0.187 to +0.275 | 0.000 | 0.000 |
| both minus causal | all | at_3s | +0.245 | +0.196 to +0.295 | +0.201 to +0.290 | 0.000 | – |
| both minus causal | all | at_6s | +0.252 | +0.170 to +0.333 | +0.179 to +0.329 | 0.000 | – |
| zero_phase minus causal | good | objective | -0.002 | -0.048 to +0.044 | -0.035 to +0.027 | 0.844 | 0.844 |
| zero_phase minus causal | good | at_3s | +0.010 | -0.076 to +0.097 | -0.058 to +0.067 | 0.875 | – |
| zero_phase minus causal | good | at_6s | +0.016 | -0.028 to +0.060 | -0.018 to +0.033 | 0.406 | – |
| kfold minus causal | good | objective | +0.145 | +0.083 to +0.208 | +0.102 to +0.189 | 0.031 | 0.094 |
| kfold minus causal | good | at_3s | +0.173 | +0.045 to +0.300 | +0.089 to +0.267 | 0.031 | – |
| kfold minus causal | good | at_6s | +0.095 | +0.005 to +0.185 | +0.037 to +0.162 | 0.031 | – |
| both minus causal | good | objective | +0.149 | +0.090 to +0.209 | +0.109 to +0.189 | 0.031 | 0.094 |
| both minus causal | good | at_3s | +0.170 | +0.048 to +0.292 | +0.089 to +0.258 | 0.031 | – |
| both minus causal | good | at_6s | +0.101 | +0.015 to +0.186 | +0.045 to +0.167 | 0.031 | – |

- **Random k-fold, alone or with zero-phase filtering, survives Holm** for the 22; zero-phase
  filtering alone doesn't. Every one of the 22 gains under k-fold (+7.2 to +43.2 pp) and under
  both (+7.7 to +44.7 pp). Under zero-phase filtering 12 of 22 gain (−7.6 to +6.0 pp).
- **Zero-phase adds little on top of k-fold:** both minus causal is 0.8 pp above k-fold minus
  causal.
- **The six** gain less under k-fold (+14.5 pp), since their causal score is higher (0.777). With
  n = 6 every Wilcoxon p is 0.031 at best, 0.094 after Holm.

**Over time.** Paired difference from causal against time since onset, the 22: mean (t 95 % CI);
causal's own curve first:

| t (s) | causal | zero_phase − causal | kfold − causal | both − causal |
|---:|---|---|---|---|
| -5 | 0.245 (0.171 to 0.318) | -0.025 (-0.050 to +0.001) | -0.216 (-0.282 to -0.150) | -0.228 (-0.296 to -0.160) |
| -4 | 0.266 (0.185 to 0.346) | -0.011 (-0.043 to +0.021) | -0.243 (-0.318 to -0.168) | -0.254 (-0.332 to -0.176) |
| -3 | 0.290 (0.200 to 0.380) | +0.012 (-0.022 to +0.046) | -0.266 (-0.351 to -0.181) | -0.275 (-0.362 to -0.189) |
| -2 | 0.337 (0.237 to 0.437) | +0.024 (-0.002 to +0.050) | -0.314 (-0.409 to -0.219) | -0.320 (-0.417 to -0.223) |
| -1 | 0.418 (0.318 to 0.517) | +0.037 (+0.003 to +0.070) | -0.372 (-0.469 to -0.275) | -0.376 (-0.474 to -0.278) |
| 0 | 0.492 (0.400 to 0.585) | +0.039 (+0.004 to +0.075) | -0.080 (-0.167 to +0.006) | -0.099 (-0.183 to -0.015) |
| 1 | 0.606 (0.536 to 0.677) | +0.024 (-0.001 to +0.050) | -0.005 (-0.079 to +0.069) | -0.018 (-0.097 to +0.061) |
| 2 | 0.673 (0.608 to 0.739) | +0.037 (-0.004 to +0.077) | +0.265 (+0.200 to +0.331) | +0.283 (+0.221 to +0.346) |
| 3 | 0.736 (0.680 to 0.791) | +0.030 (-0.013 to +0.074) | +0.235 (+0.185 to +0.285) | +0.245 (+0.196 to +0.295) |
| 4 | 0.741 (0.677 to 0.806) | +0.036 (-0.002 to +0.075) | +0.237 (+0.179 to +0.295) | +0.246 (+0.187 to +0.306) |
| 5 | 0.760 (0.684 to 0.836) | +0.016 (-0.009 to +0.042) | +0.218 (+0.149 to +0.287) | +0.227 (+0.156 to +0.297) |
| 6 | 0.737 (0.653 to 0.821) | +0.011 (-0.017 to +0.039) | +0.240 (+0.162 to +0.317) | +0.252 (+0.170 to +0.333) |
| 7 | 0.714 (0.621 to 0.808) | -0.009 (-0.045 to +0.027) | +0.263 (+0.175 to +0.351) | +0.271 (+0.181 to +0.360) |
| 8 | 0.667 (0.562 to 0.772) | -0.019 (-0.049 to +0.012) | +0.311 (+0.211 to +0.411) | +0.316 (+0.214 to +0.418) |
| 9 | 0.582 (0.476 to 0.688) | -0.025 (-0.054 to +0.004) | +0.374 (+0.271 to +0.477) | +0.377 (+0.272 to +0.482) |
| 10 | 0.514 (0.419 to 0.608) | -0.037 (-0.071 to -0.003) | +0.084 (-0.003 to +0.172) | +0.104 (+0.019 to +0.189) |

The same for the six, descriptive:

| t (s) | causal | zero_phase − causal | kfold − causal | both − causal |
|---:|---|---|---|---|
| -5 | 0.111 (-0.007 to 0.230) | +0.000 (-0.067 to +0.068) | -0.100 (-0.213 to +0.013) | -0.108 (-0.230 to +0.014) |
| -4 | 0.111 (0.011 to 0.212) | -0.028 (-0.079 to +0.024) | -0.106 (-0.210 to -0.001) | -0.111 (-0.212 to -0.011) |
| -3 | 0.106 (0.025 to 0.187) | +0.017 (-0.032 to +0.066) | -0.100 (-0.183 to -0.017) | -0.106 (-0.187 to -0.025) |
| -2 | 0.189 (0.023 to 0.356) | +0.050 (-0.008 to +0.108) | -0.189 (-0.356 to -0.023) | -0.189 (-0.356 to -0.023) |
| -1 | 0.341 (0.086 to 0.595) | +0.023 (-0.079 to +0.125) | -0.324 (-0.569 to -0.079) | -0.324 (-0.575 to -0.073) |
| 0 | 0.442 (0.207 to 0.677) | +0.073 (+0.005 to +0.141) | -0.042 (-0.302 to +0.217) | -0.068 (-0.276 to +0.140) |
| 1 | 0.598 (0.412 to 0.785) | +0.050 (-0.003 to +0.104) | +0.055 (-0.168 to +0.278) | +0.063 (-0.112 to +0.239) |
| 2 | 0.715 (0.526 to 0.905) | +0.062 (+0.002 to +0.122) | +0.273 (+0.084 to +0.463) | +0.276 (+0.086 to +0.466) |
| 3 | 0.827 (0.700 to 0.955) | +0.010 (-0.076 to +0.097) | +0.173 (+0.045 to +0.300) | +0.170 (+0.048 to +0.292) |
| 4 | 0.860 (0.741 to 0.980) | +0.016 (-0.090 to +0.122) | +0.140 (+0.020 to +0.259) | +0.140 (+0.020 to +0.259) |
| 5 | 0.899 (0.787 to 1.012) | -0.006 (-0.068 to +0.056) | +0.095 (-0.013 to +0.203) | +0.101 (-0.012 to +0.213) |
| 6 | 0.899 (0.814 to 0.985) | +0.016 (-0.028 to +0.060) | +0.095 (+0.005 to +0.185) | +0.101 (+0.015 to +0.186) |
| 7 | 0.905 (0.834 to 0.976) | -0.023 (-0.086 to +0.040) | +0.092 (+0.020 to +0.165) | +0.095 (+0.024 to +0.166) |
| 8 | 0.827 (0.655 to 0.998) | -0.056 (-0.130 to +0.017) | +0.173 (+0.002 to +0.345) | +0.173 (+0.002 to +0.345) |
| 9 | 0.665 (0.389 to 0.940) | -0.017 (-0.098 to +0.063) | +0.319 (+0.053 to +0.585) | +0.316 (+0.044 to +0.588) |
| 10 | 0.575 (0.337 to 0.813) | -0.073 (-0.133 to -0.012) | +0.039 (-0.220 to +0.298) | +0.059 (-0.147 to +0.265) |

R7's comparison, fixed in the plan: the mean paired difference from causal over t = 1–4 s and
5–10 s:

| Regime | Group | 1–4 s | 5–10 s |
|---|---|---:|---:|
| zero_phase | all | +0.032 | -0.010 |
| zero_phase | good | +0.035 | -0.027 |
| kfold | all | +0.183 | +0.248 |
| kfold | good | +0.160 | +0.136 |
| both | all | +0.189 | +0.258 |
| both | good | +0.162 | +0.141 |

- **R7 holds by its rule, as a shift in time rather than a gain.** Zero-phase filtering adds
  +3.2 pp over t = 1–4 s and −1.0 pp over 5–10 s for the 22 (+3.5 and −2.7 pp for the six). Its
  difference is positive from t = −3 to 6 s and negative from 7 s on, with the 95 % CI above 0
  only at t = −1 and 0 s and below 0 only at 10 s. Its mean curve peaks at 4 s (0.778) against
  causal's 5 s (0.760). The whole curve moves earlier, as removing the causal filter's 1.9 s
  group delay at 0.1 Hz would make it (the shift itself wasn't estimated). What it gains early it
  loses late, so the mean over 1–10 s barely moves.
- **K-fold's curve is a step, not a response.** It is 0.02–0.05 before onset, 0.41 at t = 0, 0.60
  at 1 s, and 0.94–0.98 from 2 to 9 s, then 0.60 at 10 s (the next onset). With D = 0 a window's
  label is the class at its end. From t = 2 s on, a scored window's neighbours, sharing 3 of its
  4 s, are in other folds' training, so each fold model knows that stretch of the run. The same
  happens before onset, where the label is the previous block's class, which is the opposite one.

**Before onset.**

- **K-fold, and both together, push the level before onset far below the causal one:** −21.6 to
  −37.2 pp at t = −5 … −1 s for the 22 (from 0.245–0.418 down to 0.023–0.045), every CI below 0.
  At t = 0 the difference is −8.0 pp (CI −16.7 to +0.6) under k-fold and −9.9 pp (−18.3 to −1.5)
  under both. Read by the paper's rule, as a rise above its own level before onset, k-fold's rise
  is larger still.
- **Zero-phase filtering barely moves it:** −2.5 pp at −5 s (CI −5.0 to +0.1), then +1.2 to
  +3.9 pp from −3 to 0 s, above 0 at 95 % only at −1 and 0 s. That is the earlier climb into the
  trial, not a different level.

The paper's numbers are generated by `paper_numbers` into `numbers.tex` (174 `\regimes…`
commands): `\regimes<Regime><Group><Metric><Statistic>` for each regime's level, and
`\regimes<Regime>Gain<Group><Metric><Statistic>` for its difference from causal (`HolmP` on the
objective). Regime is `Causal`, `ZeroPhase`, `KFold` or `Both`; group `All` or `Good`; metric
`Objective`, `AtThree` or `AtSix`.

## Sensitivity check: k-fold on run 2's trials only

**Added after the results above had been read; not in the plan.** It is a sensitivity check of
one Limit, not a confirmatory result. The k-fold regimes score the trials of runs 1 and 2
(58–60 per subject), causal replay run 2's alone (29–30). So their difference from causal mixes
the shuffled split with the trial set. Here the same k-fold predictions are scored on run 2's
trials only, the trials causal replay scores.

- **Command:** `uv run python -m tools.experiments.offline_regimes_run_two --record reports/experiments/data/offline-regimes-rest-vs-tap --n-jobs 8`
- **Run:** 2026-11-19, at `bf96bc1`, clean tree.
- **Data:** `run-two.csv`, `run-two-settings.json`; the numbers are the `\regimesKFoldRunTwo…`
  and `\regimesBothRunTwo…` lines of `numbers.tex` (its other lines unchanged, which the tool
  checks).
- **How:** the per-window predictions weren't saved, so the four regimes were rerun with the
  record's code and seed. The tool refuses to write unless the causal regime equals the sweep's
  `selected.csv` (462 values) and the k-fold and both curves equal this record's
  `curves-regimes.csv` (704 values), exactly; both held. So the folds, models and predictions are
  the record's, and only the trials scored differ.

K-fold regimes scored on run 2's trials only, minus causal, paired per subject; mean (t-based 95 %
CI); Wilcoxon two-sided:

| Regime | Group | n | Trials | Mean over 1–10 s | Minus causal | p | t = 3 s, minus | t = 6 s, minus |
|---|---|---:|---:|---|---|---:|---|---|
| kfold | all | 22 | 29–30 | 0.891 (0.875 to 0.908) | +0.218 (+0.173 to +0.263) | 4e-05 | +0.234 (+0.184 to +0.284) | +0.240 (+0.161 to +0.320) |
| kfold | good | 6 | 29–30 | 0.917 (0.905 to 0.929) | +0.140 (+0.080 to +0.200) | 0.031 | +0.173 (+0.045 to +0.300) | +0.095 (+0.006 to +0.185) |
| both | all | 22 | 29–30 | 0.899 (0.881 to 0.916) | +0.226 (+0.180 to +0.271) | 4e-05 | +0.240 (+0.192 to +0.288) | +0.254 (+0.172 to +0.336) |
| both | good | 6 | 29–30 | 0.926 (0.912 to 0.939) | +0.149 (+0.083 to +0.214) | 0.031 | +0.167 (+0.050 to +0.284) | +0.101 (+0.015 to +0.186) |

- **The scored trials hardly matter.** On run 2's trials k-fold adds +21.8 pp (against +22.2 pp
  on both runs') and both +22.6 pp (against +23.0 pp). The gain is the shuffled split's, not the
  larger trial set's.
- **Every one of the 22 still gains** under both regimes (+7.0 to +41.7 pp under k-fold, +6.0
  to +43.0 pp under both). The p is 4.0 × 10⁻⁵ rather than the record's 4.8 × 10⁻⁷: two
  subjects' absolute differences tie, so scipy uses the normal approximation instead of the exact
  distribution. No Holm correction is applied; the check is outside the plan's family.

## Deviations

None from the plan's analysis. One note on the run: the first run, at the same commit and from
the same clean worktree, wrote all its files and then failed while printing the tables, because
Windows' console encoding (cp1252) can't print "−" when the output is redirected to a file. The
command was rerun with `PYTHONUTF8=1` into an empty folder. All six files are byte-identical to
the first run's (`settings.json` apart from its `dirty` flag; the first run's log file sat in
the worktree as an untracked file). The second run's files are the committed ones.

## Limits

- **Lower bounds.** Nothing was retuned. A configuration chosen under k-fold or zero-phase
  filtering would likely score higher under it, so each gain is a lower bound on what the
  practice adds.
- **K-fold changes two things.** It shuffles windows across folds, and it scores both runs' trials
  (58–60 per subject) instead of run 2's (29–30). The plan specifies both, as a typical offline
  study does. Its +22 pp therefore isn't the effect of shuffling alone. The post hoc
  [sensitivity check](#sensitivity-check-k-fold-on-run-2s-trials-only) scores the same
  predictions on run 2's trials alone: +21.8 pp, so almost all of it is the shuffling.
- **Why k-fold gains so much.** With 4 s windows every 1 s, neighbouring windows share 75 % of
  their samples, and finger-tapping-2025 alternates rest and tapping on a fixed 20 s cycle. Longer
  windows or a gap around each fold would leak less; neither was tested. The gain sits within
  Schroeder 2025's range (up to 30.4 pp, L7).
- **Zero-phase filtering as Khan 2021 did it isn't copied.** Only the chosen band-pass (order 2,
  0.02–0.2 Hz) runs both ways. Khan's 4th-order 0.01–0.15 Hz band-pass and Savitzky–Golay filter
  (L9) aren't applied, so the zero-phase row measures the direction of the filter, not their
  pipeline. Padding at the ends of each run is scipy's default.
- **One dataset and one label scheme** (L1, rest vs tap) with fixed timing; the order effects of
  F2 aren't separated from k-fold's.
- **The six.** With n = 6 a Wilcoxon test can't go below p = 0.031; their results are descriptive.
