# What zero-phase filtering and random k-fold add to rest vs tap

_For the 22, random k-fold adds 18.9 pp to the mean over t = 1–10 s (0.892 against 0.703 under
causal replay; paired 95 % CI +14.4 to +23.4 pp, Holm p = 1.2 × 10⁻⁴), and k-fold with zero-phase
filtering adds 21.3 pp (0.916; +16.5 to +26.1 pp, Holm p = 1.2 × 10⁻⁴). Every one of the 22 gains
under both. Zero-phase filtering alone adds 1.2 pp (0.715; −0.2 to +2.6 pp, Holm p = 0.077). By
R7's rule it doesn't move the curve earlier: +1.1 pp over t = 1–4 s against +1.2 pp over 5–10 s,
and no single t in 1–10 s differs from causal at 95 %. K-fold doesn't decode the response any
better: it predicts each window's own label. Before onset it falls from 0.21–0.39 to 0.03–0.05,
against chance 0.50. Nothing was retuned, so each gain is a lower bound. Rerun on 2026-11-25 with
the redone sweep's open-access choice, `L1-logistic-d3db289f1a` (see Deviations)._

- **Status:** confirmatory
- **RQ:** RQ3
- **Paper elements:** C3, T2, R7
- **Plan committed:** `9c92079`; the tool and its tests in `1feb0cb`, before the first run; the
  tool's change to the new sweep's choice in `cf40c57`, before the rerun
- **Run:** 2026-11-25, at `0e6269e` (the tool change `cf40c57`, then the old data removed), from a
  clean worktree of that commit. `settings.json` says clean. The first run was on 2026-11-19 at
  `1feb0cb` with the old sweep's choice; its files are in git history.
- **Command:** `PYTHONUTF8=1 uv run python -m tools.experiments.offline_regimes --out reports/experiments/data/offline-regimes-rest-vs-tap --n-jobs 4`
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

Run on 2026-11-25 at `0e6269e` from a clean tree: 22 subjects, four regimes, the redone sweep's
open-access choice `L1-logistic-d3db289f1a` (Butterworth band-pass 0.02–0.2 Hz order 2 after
standard Beer–Lambert, then the common-average reference; 6 s windows every 1 s, D = 0; mean and
slope of HbO and HbR per second; every feature; logistic regression C = 1 with balanced class
weights; seed 0). The tables were printed by the tool; nothing is typed by hand.

**Checks.**

- **The causal regime reproduces the sweep's test exactly:** all 352 values of
  `rq4-sweep/open-test/selected.csv` (the `overall` rows, 22 subjects × t = −5 … 10 s, the times
  the sweep stores) are equal. Its mean over 1–10 s is 0.703, the sweep's test score.
- **The zero-phase guard held** for every run: the causal band-pass and common average rerun on
  the `hb` tap gave the program's `filtered` tap exactly. A unit test shows the zero-phase filter
  has no group delay on a 0.1 Hz wave packet, while the causal filter delays it by 1.91 s.
- **Trials:** regimes 1 and 2 score run 2's 29–30 trials per subject, regimes 3 and 4 score both
  runs' 58–60.
- **Windows without a class** (fold 1's model, see Plan): 436 (trial, t) cells were scored on
  one, 5 per run. On S01, S02 and S03 all of them lie in the last trial of a run at t = 11–15 s,
  past the reported −5 … 10 s (checked after the run with the record's code, outside the record).
  No reported number uses them.

**Levels.** Each regime, mean (t-based 95 % CI) over subjects; SD of the mean over 1–10 s:

| Regime | Group | n | Mean over 1–10 s | SD | t = 3 s | t = 6 s |
|---|---|---:|---|---:|---|---|
| causal | all | 22 | 0.703 (0.652 to 0.754) | 0.116 | 0.789 (0.737 to 0.841) | 0.772 (0.694 to 0.850) |
| causal | good | 6 | 0.797 (0.736 to 0.858) | 0.058 | 0.855 (0.725 to 0.985) | 0.906 (0.825 to 0.987) |
| zero_phase | all | 22 | 0.715 (0.664 to 0.766) | 0.115 | 0.777 (0.706 to 0.848) | 0.787 (0.705 to 0.869) |
| zero_phase | good | 6 | 0.790 (0.716 to 0.864) | 0.070 | 0.849 (0.704 to 0.994) | 0.921 (0.843 to 1.000) |
| kfold | all | 22 | 0.892 (0.871 to 0.913) | 0.047 | 0.962 (0.939 to 0.985) | 0.968 (0.951 to 0.985) |
| kfold | good | 6 | 0.923 (0.913 to 0.932) | 0.009 | 0.997 (0.990 to 1.004) | 0.997 (0.990 to 1.004) |
| both | all | 22 | 0.916 (0.906 to 0.925) | 0.022 | 0.986 (0.976 to 0.997) | 0.990 (0.984 to 0.996) |
| both | good | 6 | 0.933 (0.927 to 0.939) | 0.006 | 0.997 (0.990 to 1.004) | 0.997 (0.990 to 1.004) |

**Comparisons.** Regimes 2–4 minus causal, paired per subject; Wilcoxon two-sided; Holm over the
three comparisons on the mean over 1–10 s within each group. The test is the 22's; the six and the
values at 3 and 6 s are descriptive. A p printed as 0.000 is below 0.001 (k-fold and both for the
22: 4.0 × 10⁻⁵, Holm 1.2 × 10⁻⁴; every difference is positive, but two absolute differences tie,
so scipy uses the normal approximation instead of the exact distribution).

| Comparison | Group | Metric | Mean difference | t 95 % CI | Bootstrap 95 % CI | p | p (Holm) |
|---|---|---|---:|---|---|---:|---:|
| zero_phase minus causal | all | objective | +0.012 | -0.002 to +0.026 | -0.001 to +0.024 | 0.077 | 0.077 |
| zero_phase minus causal | all | at_3s | -0.012 | -0.050 to +0.026 | -0.048 to +0.021 | 0.500 | – |
| zero_phase minus causal | all | at_6s | +0.015 | -0.018 to +0.048 | -0.016 to +0.045 | 0.352 | – |
| kfold minus causal | all | objective | +0.189 | +0.144 to +0.234 | +0.148 to +0.233 | 0.000 | 0.000 |
| kfold minus causal | all | at_3s | +0.173 | +0.126 to +0.221 | +0.131 to +0.219 | 0.000 | – |
| kfold minus causal | all | at_6s | +0.196 | +0.125 to +0.267 | +0.135 to +0.265 | 0.000 | – |
| both minus causal | all | objective | +0.213 | +0.165 to +0.261 | +0.169 to +0.259 | 0.000 | 0.000 |
| both minus causal | all | at_3s | +0.198 | +0.151 to +0.244 | +0.155 to +0.241 | 0.000 | – |
| both minus causal | all | at_6s | +0.218 | +0.142 to +0.294 | +0.151 to +0.292 | 0.000 | – |
| zero_phase minus causal | good | objective | -0.007 | -0.041 to +0.027 | -0.029 to +0.014 | 0.406 | 0.406 |
| zero_phase minus causal | good | at_3s | -0.006 | -0.033 to +0.021 | -0.023 to +0.011 | 0.750 | – |
| zero_phase minus causal | good | at_6s | +0.016 | -0.034 to +0.066 | -0.025 to +0.044 | 0.562 | – |
| kfold minus causal | good | objective | +0.126 | +0.059 to +0.192 | +0.081 to +0.170 | 0.031 | 0.094 |
| kfold minus causal | good | at_3s | +0.142 | +0.018 to +0.266 | +0.062 to +0.236 | 0.062 | – |
| kfold minus causal | good | at_6s | +0.092 | +0.011 to +0.173 | +0.039 to +0.150 | 0.062 | – |
| both minus causal | good | objective | +0.136 | +0.073 to +0.200 | +0.095 to +0.179 | 0.031 | 0.094 |
| both minus causal | good | at_3s | +0.142 | +0.018 to +0.266 | +0.062 to +0.236 | 0.062 | – |
| both minus causal | good | at_6s | +0.092 | +0.011 to +0.173 | +0.039 to +0.150 | 0.062 | – |

- **Random k-fold, alone or with zero-phase filtering, survives Holm** for the 22; zero-phase
  filtering alone doesn't. Every one of the 22 gains under k-fold (+5.3 to +44.0 pp) and under
  both (+6.7 to +48.0 pp). Under zero-phase filtering 16 of 22 gain (−5.7 to +7.3 pp).
- **Zero-phase adds a little on top of k-fold:** both minus causal is 2.4 pp above k-fold minus
  causal.
- **The six** gain less under k-fold (+12.6 pp), since their causal score is higher (0.797). With
  n = 6 every Wilcoxon p is 0.031 at best, 0.094 after Holm.

**Over time.** Paired difference from causal against time since onset, the 22: mean (t 95 % CI);
causal's own curve first:

| t (s) | causal | zero_phase − causal | kfold − causal | both − causal |
|---:|---|---|---|---|
| -5 | 0.211 (0.138 to 0.285) | -0.024 (-0.048 to -0.000) | -0.184 (-0.247 to -0.120) | -0.198 (-0.266 to -0.130) |
| -4 | 0.228 (0.151 to 0.304) | -0.020 (-0.054 to +0.013) | -0.195 (-0.265 to -0.126) | -0.218 (-0.292 to -0.143) |
| -3 | 0.273 (0.178 to 0.369) | -0.026 (-0.065 to +0.012) | -0.232 (-0.321 to -0.144) | -0.254 (-0.350 to -0.159) |
| -2 | 0.326 (0.217 to 0.435) | -0.018 (-0.051 to +0.014) | -0.287 (-0.391 to -0.184) | -0.319 (-0.428 to -0.211) |
| -1 | 0.390 (0.266 to 0.513) | -0.003 (-0.037 to +0.032) | -0.344 (-0.465 to -0.222) | -0.375 (-0.498 to -0.251) |
| 0 | 0.512 (0.408 to 0.615) | +0.001 (-0.036 to +0.038) | -0.114 (-0.225 to -0.004) | -0.133 (-0.236 to -0.030) |
| 1 | 0.597 (0.509 to 0.685) | +0.032 (-0.001 to +0.065) | +0.007 (-0.073 to +0.087) | +0.016 (-0.073 to +0.106) |
| 2 | 0.731 (0.671 to 0.791) | +0.017 (-0.013 to +0.047) | +0.220 (+0.158 to +0.281) | +0.260 (+0.200 to +0.320) |
| 3 | 0.789 (0.737 to 0.841) | -0.012 (-0.050 to +0.026) | +0.173 (+0.126 to +0.221) | +0.198 (+0.151 to +0.244) |
| 4 | 0.812 (0.753 to 0.870) | +0.009 (-0.008 to +0.026) | +0.154 (+0.103 to +0.204) | +0.179 (+0.123 to +0.235) |
| 5 | 0.786 (0.710 to 0.861) | +0.021 (-0.004 to +0.046) | +0.188 (+0.122 to +0.254) | +0.200 (+0.130 to +0.269) |
| 6 | 0.772 (0.694 to 0.850) | +0.015 (-0.018 to +0.048) | +0.196 (+0.125 to +0.267) | +0.218 (+0.142 to +0.294) |
| 7 | 0.737 (0.639 to 0.835) | +0.023 (-0.020 to +0.065) | +0.229 (+0.138 to +0.319) | +0.251 (+0.154 to +0.349) |
| 8 | 0.689 (0.576 to 0.801) | +0.011 (-0.022 to +0.044) | +0.273 (+0.165 to +0.380) | +0.305 (+0.193 to +0.417) |
| 9 | 0.617 (0.487 to 0.747) | +0.003 (-0.033 to +0.039) | +0.338 (+0.209 to +0.467) | +0.368 (+0.238 to +0.498) |
| 10 | 0.498 (0.390 to 0.607) | +0.002 (-0.034 to +0.037) | +0.115 (+0.000 to +0.230) | +0.137 (+0.029 to +0.244) |

The same for the six, descriptive:

| t (s) | causal | zero_phase − causal | kfold − causal | both − causal |
|---:|---|---|---|---|
| -5 | 0.075 (-0.003 to 0.153) | -0.001 (-0.054 to +0.052) | -0.075 (-0.153 to +0.003) | -0.075 (-0.153 to +0.003) |
| -4 | 0.098 (0.014 to 0.182) | -0.023 (-0.074 to +0.028) | -0.095 (-0.180 to -0.010) | -0.095 (-0.180 to -0.011) |
| -3 | 0.089 (0.036 to 0.142) | +0.006 (-0.055 to +0.066) | -0.075 (-0.130 to -0.020) | -0.081 (-0.135 to -0.026) |
| -2 | 0.194 (0.004 to 0.385) | +0.033 (-0.040 to +0.107) | -0.189 (-0.384 to +0.006) | -0.194 (-0.385 to -0.004) |
| -1 | 0.301 (0.018 to 0.584) | +0.017 (-0.062 to +0.096) | -0.285 (-0.561 to -0.008) | -0.295 (-0.580 to -0.010) |
| 0 | 0.475 (0.200 to 0.750) | +0.024 (-0.075 to +0.123) | -0.096 (-0.361 to +0.170) | -0.153 (-0.429 to +0.122) |
| 1 | 0.621 (0.392 to 0.850) | -0.006 (-0.057 to +0.046) | +0.016 (-0.225 to +0.257) | +0.035 (-0.186 to +0.256) |
| 2 | 0.738 (0.596 to 0.881) | +0.038 (-0.017 to +0.094) | +0.256 (+0.109 to +0.402) | +0.256 (+0.115 to +0.397) |
| 3 | 0.855 (0.725 to 0.985) | -0.006 (-0.033 to +0.021) | +0.142 (+0.018 to +0.266) | +0.142 (+0.018 to +0.266) |
| 4 | 0.911 (0.823 to 0.998) | -0.006 (-0.040 to +0.028) | +0.087 (+0.005 to +0.168) | +0.089 (+0.002 to +0.177) |
| 5 | 0.928 (0.853 to 1.003) | -0.007 (-0.065 to +0.051) | +0.072 (-0.003 to +0.147) | +0.072 (-0.003 to +0.147) |
| 6 | 0.906 (0.825 to 0.987) | +0.016 (-0.034 to +0.066) | +0.092 (+0.011 to +0.173) | +0.092 (+0.011 to +0.173) |
| 7 | 0.927 (0.886 to 0.968) | -0.011 (-0.083 to +0.061) | +0.070 (+0.025 to +0.115) | +0.070 (+0.028 to +0.112) |
| 8 | 0.832 (0.646 to 1.018) | -0.056 (-0.134 to +0.023) | +0.162 (-0.028 to +0.353) | +0.168 (-0.018 to +0.354) |
| 9 | 0.710 (0.402 to 1.017) | -0.017 (-0.102 to +0.068) | +0.274 (-0.028 to +0.575) | +0.285 (-0.024 to +0.594) |
| 10 | 0.542 (0.255 to 0.829) | -0.017 (-0.108 to +0.074) | +0.086 (-0.191 to +0.363) | +0.154 (-0.137 to +0.446) |

R7's comparison, fixed in the plan: the mean paired difference from causal over t = 1–4 s and
5–10 s:

| Regime | Group | 1–4 s | 5–10 s |
|---|---|---:|---:|
| zero_phase | all | +0.011 | +0.012 |
| zero_phase | good | +0.005 | -0.015 |
| kfold | all | +0.138 | +0.223 |
| kfold | good | +0.125 | +0.126 |
| both | all | +0.163 | +0.247 |
| both | good | +0.131 | +0.140 |

- **R7 doesn't hold by its rule for the 22.** Zero-phase filtering adds +1.1 pp over t = 1–4 s
  and +1.2 pp over 5–10 s for the 22 (+0.5 and −1.5 pp for the six). Its difference is negative
  from t = −5 to −1 s, about 0 at 0 s, and positive from 1 to 10 s except at 3 s (−1.2 pp). No
  t in 1–10 s has a 95 % CI that excludes 0; at −5 s the CI ends just below 0 (−4.8 to −0.0 pp).
  Both mean curves peak at 4 s: zero-phase 0.821, causal 0.812. The mean curve at 1 s is 0.629
  against 0.597 and at 2 s 0.748 against 0.731.
- **K-fold's curve is a step, not a response.** It is 0.03–0.05 before onset, 0.40 at t = 0,
  0.60 at 1 s, and 0.95–0.97 from 2 to 9 s (peak 0.973 at 5 s), then 0.61 at 10 s (the next
  onset). Both together: 0.01–0.02 before onset, 0.38 at 0 s, 0.61 at 1 s, 0.99 at 2 s. With
  D = 0 a window's label is the class at its end. From t = 2 s on, a scored window's neighbours,
  sharing 5 of its 6 s, are in other folds' training, so each fold model knows that stretch of the
  run. The same happens before onset, where the label is the previous block's class, which is
  the opposite one.

**Before onset.**

- **K-fold, and both together, push the level before onset far below the causal one:** −18.4 to
  −34.4 pp at t = −5 … −1 s under k-fold for the 22 (from 0.211–0.390 down to 0.028–0.046) and
  −19.8 to −37.5 pp under both (down to 0.007–0.019), every CI below 0. At t = 0 the difference
  is −11.4 pp (CI −22.5 to −0.4) under k-fold and −13.3 pp (−23.6 to −3.0) under both. Read by
  the paper's rule, as a rise above its own level before onset, k-fold's rise is larger still.
- **Zero-phase filtering barely moves it:** −2.4 pp at −5 s (CI −4.8 to −0.0, just below 0), then
  −2.6 to −0.3 pp from −4 to −1 s and +0.1 pp at 0 s, each with a CI that includes 0. The mean
  level over −5 … −1 s is 0.267 against causal's 0.286.

The paper's numbers are generated by `paper_numbers` into `numbers.tex` (174 `\regimes…`
commands from this tool): `\regimes<Regime><Group><Metric><Statistic>` for each regime's level,
and `\regimes<Regime>Gain<Group><Metric><Statistic>` for its difference from causal (`HolmP` on
the objective). Regime is `Causal`, `ZeroPhase`, `KFold` or `Both`; group `All` or `Good`;
metric `Objective`, `AtThree` or `AtSix`. The names are the first run's.

## Sensitivity check: k-fold on run 2's trials only

**Added after the first run's results had been read; not in the plan.** It is a sensitivity
check of one Limit, not a confirmatory result. The k-fold regimes score the trials of runs 1 and 2
(58–60 per subject), causal replay run 2's alone (29–30). So their difference from causal mixes
the shuffled split with the trial set. Here the same k-fold predictions are scored on run 2's
trials only, the trials causal replay scores.

- **Command:** `PYTHONUTF8=1 uv run python -m tools.experiments.offline_regimes_run_two --record reports/experiments/data/offline-regimes-rest-vs-tap --n-jobs 4`
- **Run:** 2026-11-25, at `da3ba24` (this record's rerun data committed), clean tree. The tool
  is unchanged since `bf96bc1`; it takes the configuration and the sweep check from
  `offline_regimes`, so it used the new choice.
- **Data:** `run-two.csv`, `run-two-settings.json`; the numbers are the `\regimesKFoldRunTwo…`
  and `\regimesBothRunTwo…` lines of `numbers.tex` (its other lines unchanged, which the tool
  checks).
- **How:** the per-window predictions weren't saved, so the four regimes were rerun with the
  record's code and seed. The tool refuses to write unless the causal regime equals the sweep's
  `selected.csv` (352 values) and the k-fold and both curves equal this record's
  `curves-regimes.csv` (704 values), exactly; both held. So the folds, models and predictions are
  the record's, and only the trials scored differ.

K-fold regimes scored on run 2's trials only, minus causal, paired per subject; mean (t-based 95 %
CI); Wilcoxon two-sided:

| Regime | Group | n | Trials | Mean over 1–10 s | Minus causal | p | t = 3 s, minus | t = 6 s, minus |
|---|---|---:|---:|---|---|---:|---|---|
| kfold | all | 22 | 29–30 | 0.887 (0.868 to 0.905) | +0.184 (+0.139 to +0.229) | 4e-05 | +0.178 (+0.132 to +0.223) | +0.192 (+0.124 to +0.259) |
| kfold | good | 6 | 29–30 | 0.916 (0.909 to 0.923) | +0.119 (+0.060 to +0.179) | 0.031 | +0.139 (+0.021 to +0.257) | +0.089 (+0.007 to +0.171) |
| both | all | 22 | 29–30 | 0.912 (0.902 to 0.922) | +0.209 (+0.162 to +0.257) | 4e-05 | +0.190 (+0.145 to +0.234) | +0.217 (+0.140 to +0.294) |
| both | good | 6 | 29–30 | 0.932 (0.924 to 0.940) | +0.135 (+0.070 to +0.200) | 0.031 | +0.139 (+0.021 to +0.257) | +0.089 (+0.007 to +0.171) |

- **The scored trials hardly matter.** On run 2's trials k-fold adds +18.4 pp (against +18.9 pp
  on both runs') and both +20.9 pp (against +21.3 pp). The gain is the shuffled split's, not the
  larger trial set's.
- **Every one of the 22 still gains** under both regimes (+5.3 to +43.3 pp under k-fold, +7.0
  to +47.3 pp under both). The p is 4.0 × 10⁻⁵, as in the record's comparison (normal
  approximation over tied absolute differences). No Holm correction is applied; the check is
  outside the plan's family.

## Deviations

- **Rerun with the redone sweep's choice.** The plan fixes "the sweep's overall choice"; the
  first run (2026-11-19, `1feb0cb`) used the old sweep's `L1-logistic-047b7c4010` (Sweep preset,
  4 s windows, logistic C = 1) and its record `rq4-sweep-finger-tapping/test/selected.csv`. The
  RQ4 sweep was redone ([sweep plan](../sweep-plan.md), records in `data/rq4-sweep/`), and its
  open-access choice is `L1-logistic-d3db289f1a`, taken from the sweep's own grid
  (`rq4_sweep.unit_configurations("open-test")`). The record was rerun with that choice so the
  regimes start from the configuration the redone sweep froze and tested; nothing else in the
  plan's analysis changed. The old data were removed in `0e6269e` before the run (the tool
  refuses a non-empty folder); git history keeps them.
- **Zero-phase with a common average.** The new choice has a common-average reference after the
  band-pass, which the plan's regime 2 doesn't mention. The zero-phase signal is the zero-phase
  band-pass of the `hb` tap followed by the same common average (`CommonAverage`, per sample, no
  state); the guard checks that the causal band-pass and common average rerun on `hb` give the
  program's `filtered` tap exactly. The tool refuses any other stages after Beer–Lambert.
- **The reproduction check covers t = −5 … 10 s.** The new sweep's `selected.csv` stores those
  16 times (wide columns), so the causal regime is compared there: 352 values, against 462
  (t = −5 … 15 s) in the first run. The plan already names −5 to 10 s.
- On Windows the command runs with `PYTHONUTF8=1`, since the console encoding (cp1252) can't
  print "−" when the output is redirected to a file (the first run failed on that while printing,
  after writing its files).

## Limits

- **Lower bounds.** Nothing was retuned. A configuration chosen under k-fold or zero-phase
  filtering would likely score higher under it, so each gain is a lower bound on what the
  practice adds.
- **K-fold changes two things.** It shuffles windows across folds, and it scores both runs' trials
  (58–60 per subject) instead of run 2's (29–30). The plan specifies both, as a typical offline
  study does. Its +18.9 pp therefore isn't the effect of shuffling alone. The post hoc
  [sensitivity check](#sensitivity-check-k-fold-on-run-2s-trials-only) scores the same
  predictions on run 2's trials alone: +18.4 pp, so almost all of it is the shuffling.
- **Why k-fold gains so much.** With 6 s windows every 1 s, neighbouring windows share 5 of their
  6 s, and finger-tapping-2025 alternates rest and tapping on a fixed 20 s cycle. Longer windows
  or a gap around each fold would leak less; neither was tested. The gain sits within
  Schroeder 2025's range (up to 30.4 pp, L7).
- **Zero-phase filtering as Khan 2021 did it isn't copied.** Only the chosen band-pass (order 2,
  0.02–0.2 Hz) runs both ways, followed by the chosen common average. Khan's 4th-order
  0.01–0.15 Hz band-pass and Savitzky–Golay filter (L9) aren't applied, so the zero-phase row
  measures the direction of the filter, not their pipeline. Padding at the ends of each run is
  scipy's default.
- **One dataset and one label scheme** (L1, rest vs tap) with fixed timing; the order effects of
  F2 aren't separated from k-fold's.
- **The six.** With n = 6 a Wilcoxon test can't go below p = 0.031; their results are descriptive.
