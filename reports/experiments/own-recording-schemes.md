# The four label schemes on the own recording, leaving one run out

_On the own recording only rest vs tap rises above its level before onset, and it doesn't
survive the matched control. Under the chosen configuration L1 scores 0.630 over 1–10 s (95 % CI
0.586–0.676, chance 0.50, Holm p = 0.0004) and rises +0.107 above its level before onset of 0.523
(CI +0.041 to +0.172, Holm p = 0.013). Still against tap after a tap, the two groups with the
same previous trial, is already at 0.589 before onset and stays there (0.588 over 1–10 s, rise
−0.000, p = 0.99): no onset. L2b (0.516), L3b (0.352) and L3 (0.311) don't rise (Holm p = 0.91,
0.91, 0.55). L3's margin above chance is rest's (recall 0.53, the fingers 0.20–0.29), and L3b
recognises no finger. The chosen configuration doesn't beat the default: +0.023 over 1–10 s on L1
(CI −0.029 to +0.075, p = 0.40), −0.001 on the matched trials (p = 0.99)._

- **Status:** confirmatory
- **RQ:** RQ1, RQ2, RQ3, RQ4
- **Paper elements:** F2 (own-recording panels), R6, R8, R9 (rerun with the paper's rest class)
- **Plan committed:** `18ca3e8`; the tool in `60ab2d7`
- **Run:** 2026-11-19, at `60ab2d7`, clean tree
- **Command:** `PYTHONUTF8=1 uv run python -m tools.experiments.own_recording_schemes --out reports/experiments/data/own-recording-schemes`
- **Data:** `reports/experiments/data/own-recording-schemes/`

Step 5 of the [order of work](../paper-structure.md#order-of-work). finger-tapping-2025 taps the
fingers in one order, so its finger scores are an order-confounded upper bound
([finger schemes](finger-schemes-fixed-order.md), R5). The own recording varies the order, but
not freely: no condition follows itself (`max_in_a_row=1`), so every still follows a tap and no
thumb follows a thumb. Its level before onset is therefore not at chance by design
([order confound](order-confound-own-recording.md), R9). Under the
[reading rule](../paper-structure.md#research-questions) every curve is read as its rise above
its own level before onset, with the value at t = 0 next to it, and for the schemes with a rest
class (L1, L3) also on the matched control. The same run checks the sweep's choice against the
default on timing a model can't predict (R8).

## Plan

| | |
|---|---|
| Data | `data/bids/eps-finger-tapping-2026`, sub-01, runs 1–5 (5.09 Hz, 48 pairs), recorded 18 November 2026; final. `failed-attempt-own` isn't used. |
| Rest | The paper's rest class: the cued rest `still` plus the **late rest**, the last 10 s of each rest that follows a still, added in memory by `with_late_rests` (`tools/training/train_eps_finger_tapping_2026.py`) before the windows are labelled, in training and in the held-out run alike. Per run: 18 taps (6 thumb, 3 of each other finger), 9 stills and 9 late rests, so 18 rests against 18 taps (a test checks this on the data). |
| Labels | `LABEL_SCHEMES` of `tools/datasets/finger_tapping.py` with its `rest` class accepting `still` and `late rest` (the recording's between-trial `rest` is in no class). **L1** rest vs tap (all trials, chance 0.50); **L2b** thumb vs another finger (tap trials, 0.50); **L3b** thumb vs index–middle vs ring–little (tap trials, 0.33); **L3** rest vs thumb vs index–middle vs ring–little (all trials, 0.25). Every score is a balanced accuracy. |
| Split | **Leave one run out**: each of the 5 runs is held out once and scored by a model trained on the whole of the other 4 (every window with a class). Not in time order; the paper says so. |
| Trials | The sweep's rule: a held-out trial counts when it starts at least W_max − ½ s = 9.5 s after its run's baseline ends (W_max = 10 s, the grid's longest window), so C and D grade the same trials. Every run's first trial starts at the baseline's end (two taps, ring–little, in runs 1 and 2; three stills in runs 3–5), so these five are left out: **88 taps (30 thumb, 30 index–middle, 28 ring–little) and 87 rests (42 stills, 45 late rests)**. |
| Configurations | **C**, the sweep's overall choice `047b7c4010` (logistic regression C = 1; Butterworth band-pass 0.02–0.2 Hz order 2 after OD and Beer–Lambert; 4 s windows every 1 s, D = 0; mean and slope of HbO and HbR; every feature; no spatial PCA), and **D**, the program's default `d97983d73e` (shrinkage LDA, auto; Butterworth 0.01–0.2 Hz order 2; 10 s windows, D = 0; mean and slope of HbO and HbR). Both are the same grid points (`tools/experiments/grid.py`), built on this dataset's setup and each scheme's classes; a guard checks their ids. The setup: the dataset's OD and Beer–Lambert stages and quality thresholds (`nirsight.json`: SCI < 0.6 or CV > 15 % flags a pair), its source rate, and the baseline from the markers (the initial rest), not `nirsight.json`'s first 20 s. |
| Class weights | Balanced for every scheme under both configurations (step 3 found they don't move L1 on finger-tapping-2025): C's logistic regression with `class_weight="balanced"` (`balanced_logistic_regression`); D's LDA, which has no class weights, with uniform priors (`priors` = 1/k for each class), which weighs each class the same in its pooled covariance and in its decision. That is the one change to each configuration. |
| Scoring | Every window of the held-out run predicted and scored (`within_trial=False`), t = −5 to 10 s since onset in 1 s steps; the five held-out runs' trials pooled into one curve per scheme (each trial tested once). |
| Metrics | Per scheme and configuration. **Primary:** the mean over t = 1–10 s. **Secondary:** the values at 3 and 6 s; the peak over t = 0–10 s and its time (first on a tie). **The level before onset:** the mean over t = −5 to −1 s. **The value at t = 0** (windows that end before onset), next to it, since step 3 found the order shortcut there. **The rise:** the mean over 1–10 s minus the level before onset. |
| Matched control | L1 and L3: only the trials whose previous trial is a tap, i.e. stills (42) and taps after a tap (44); late rests and taps after a still or a late rest are left out. "Previous trial" is the previous cued trial (a tap or a still), so the tap after a late rest is the tap after a still. Same model; only the scored trials change. |
| Groups | L1, per group, the share of trials predicted right at each t: still (42), late rest (45), tap after a tap (44), tap after a still (44), with the trial counts; plus all and matched (balanced). The [order-confound](order-confound-own-recording.md) table, rerun with the paper's rest class. |
| Onset | L1, matched curve only: the first t ≥ 1 s whose 95 % bootstrap interval lies above the matched level before onset (its point value), or "none". |
| L3 recall, L3b confusion | L3's recall per class averaged over 1–10 s (bootstrap CI); L3b's 3 × 3 confusion over 1–10 s, for each true class the share of its scored (trial, t) cells predicted as each class (rows sum to 1), as in step 3. |
| Statistics | One subject, so trials, not subjects. **CIs:** a bootstrap over trials, resampled within class, 10 000 draws, seed 0, percentile 95 %; every quantity is recomputed from the resampled trials (the peak's at its fixed time). **p values:** (a) the mean over 1–10 s against chance and (b) the level before onset against chance: the test labels permuted within each held-out run (among the scheme's, or the matched, trials of that run), the predictions kept, 10 000 permutations, seed 0, two-sided around chance, p = (1 + #extreme) / (1 + 10 000). (c) The rise against 0: a per-trial sign-flip permutation (10 000, seed 0, two-sided) of each trial's rise (its share right over 1–10 s minus over −5 to −1 s), weighted 1 / (k · n_class) so that the statistic is the balanced rise. **Holm** over L1, L2b, L3b and L3 within each of (a), (b) and (c), under C. The matched curves' (a)–(c) are reported uncorrected, outside the families, as the control's reading. D is descriptive except for R8. **Smallest detectable accuracy:** per scheme (and matched curve), under C, the 95th percentile of the permutation null for the mean over 1–10 s and for a single t (t = 5 s). |
| R8 | C against D on L1, on all trials and on the matched trials: the paired per-trial difference in the mean over 1–10 s. Its value is C's minus D's mean over 1–10 s; bootstrap CI (the same resampled trials for both); sign-flip p on the per-trial differences, weighted as in (c). A single test each, no correction. The choice holds if C beats D. |
| Reading | A scheme scores by the order when its level before onset (b), or its value at t = 0, is above chance. It shows a response only if it rises above that level after onset (c). For L1 and L3 the matched curve says how much survives with the previous trial held fixed. L3's recall says whether rest carries its margin, L3b's confusion whether its errors lie between index–middle and ring–little (Ejaz 2015, L11). |
| Outputs | `settings.json`; `trials.csv` (per configuration, scheme, run, trial and t: the trial's class, group, whether matched, the prediction and whether it is right, so later checks don't need a rerun); `curves-schemes.csv` (per configuration, curve and t: balanced accuracy, bootstrap CI, trials); `groups.csv`; `comparisons.csv` (per configuration, curve and quantity: value, CI, the tests with Holm's p; R8; the onset); `recall-L3.csv`; `confusion-L3b.csv`; `null.csv` (the smallest detectable accuracies); `numbers.tex` through `paper_numbers`. |
| Run | From a clean, committed tree, once. |

## Results

Run on 2026-11-19 at `60ab2d7` from a clean tree. Each run had 18 rests (9 stills, 9 late rests)
and 18 taps before the trial rule. After it the pooled curves hold the planned 88 taps (30 thumb,
30 index–middle, 28 ring–little) and 87 rests (42 stills, 45 late rests), and the matched control
holds 42 stills and 44 taps after a tap. The tables are the tool's output; the paper's numbers are
in `numbers.tex`. CIs come from the bootstrap over trials. p for (a) and (b) comes from the
within-run permutation, for (c) and R8 from the sign flip, each with 10 000 draws (the smallest
possible p is 0.0001).

**The chosen configuration** (C, `047b7c4010`), value (95 % CI):

| Curve | Chance | Before onset (−5 to −1 s) | t = 0 s | Mean over 1–10 s | Rise | t = 3 s | t = 6 s | Peak (time) |
|---|---:|---|---|---|---|---|---|---|
| L1 | 0.500 | 0.523 (0.471–0.578) | 0.572 (0.504–0.641) | 0.630 (0.586–0.676) | +0.107 (+0.041 to +0.172) | 0.544 (0.475–0.612) | 0.668 (0.600–0.737) | 0.720 (0.651–0.783) (8 s) |
| L1 matched | 0.500 | 0.589 (0.514–0.661) | 0.609 (0.516–0.702) | 0.588 (0.523–0.654) | −0.000 (−0.090 to +0.089) | 0.515 (0.412–0.610) | 0.627 (0.522–0.729) | 0.663 (0.560–0.757) (9 s) |
| L2b | 0.500 | 0.509 (0.434–0.586) | 0.513 (0.420–0.613) | 0.516 (0.453–0.578) | +0.007 (−0.088 to +0.101) | 0.486 (0.384–0.594) | 0.571 (0.470–0.672) | 0.596 (0.488–0.704) (7 s) |
| L3b | 0.333 | 0.321 (0.255–0.390) | 0.309 (0.217–0.408) | 0.352 (0.290–0.415) | +0.031 (−0.050 to +0.112) | 0.329 (0.237–0.430) | 0.374 (0.273–0.477) | 0.418 (0.317–0.520) (9 s) |
| L3 | 0.250 | 0.270 (0.225–0.318) | 0.289 (0.226–0.355) | 0.311 (0.269–0.355) | +0.041 (−0.017 to +0.100) | 0.249 (0.191–0.311) | 0.337 (0.263–0.414) | 0.362 (0.287–0.441) (7 s) |
| L3 matched | 0.250 | 0.305 (0.238–0.378) | 0.323 (0.235–0.422) | 0.300 (0.247–0.355) | −0.005 (−0.084 to +0.075) | 0.219 (0.147–0.301) | 0.342 (0.234–0.455) | 0.342 (0.234–0.455) (6 s) |

**The default** (D, `d97983d73e`), descriptive:

| Curve | Chance | Before onset | t = 0 s | Mean over 1–10 s | Rise | t = 3 s | t = 6 s | Peak (time) |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| L1 | 0.500 | 0.538 | 0.555 | 0.608 | +0.070 | 0.555 | 0.634 | 0.669 (10 s) |
| L1 matched | 0.500 | 0.523 | 0.573 | 0.589 | +0.065 | 0.571 | 0.594 | 0.630 (10 s) |
| L2b | 0.500 | 0.519 | 0.520 | 0.557 | +0.038 | 0.513 | 0.588 | 0.639 (8 s) |
| L3b | 0.333 | 0.374 | 0.352 | 0.358 | −0.016 | 0.273 | 0.408 | 0.408 (6 s) |
| L3 | 0.250 | 0.289 | 0.270 | 0.279 | −0.010 | 0.211 | 0.282 | 0.366 (10 s) |
| L3 matched | 0.250 | 0.219 | 0.255 | 0.291 | +0.071 | 0.228 | 0.313 | 0.368 (9 s) |

**Tests** under C. Holm over L1, L2b, L3b and L3 within each of (a), (b) and (c); the matched
curves uncorrected, outside the families:

| Curve | (a) mean over 1–10 s vs chance | (b) before onset vs chance | (c) rise vs 0 |
|---|---|---|---|
| L1 | p = 0.0001, Holm 0.0004 | p = 0.40, Holm 1 | p = 0.0033, Holm 0.013 |
| L2b | p = 0.64, Holm 1 | p = 0.85, Holm 1 | p = 0.89, Holm 0.91 |
| L3b | p = 0.57, Holm 1 | p = 0.73, Holm 1 | p = 0.46, Holm 0.91 |
| L3 | p = 0.0034, Holm 0.010 | p = 0.42, Holm 1 | p = 0.18, Holm 0.55 |
| L1 matched | p = 0.0084 | p = 0.019 | p = 0.99 |
| L3 matched | p = 0.079 | p = 0.11 | p = 0.91 |

**The curve** under C, balanced accuracy:

| Curve | −5 s | −3 s | −1 s | 0 s | 1 s | 3 s | 5 s | 7 s | 10 s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| L1 | 0.521 | 0.527 | 0.544 | 0.572 | 0.566 | 0.544 | 0.634 | 0.691 | 0.668 |
| L1 matched | 0.564 | 0.620 | 0.611 | 0.609 | 0.550 | 0.515 | 0.605 | 0.604 | 0.628 |
| L2b | 0.502 | 0.510 | 0.495 | 0.513 | 0.454 | 0.486 | 0.528 | 0.596 | 0.493 |
| L3b | 0.354 | 0.317 | 0.297 | 0.309 | 0.310 | 0.329 | 0.340 | 0.396 | 0.352 |
| L3 | 0.277 | 0.262 | 0.291 | 0.289 | 0.283 | 0.249 | 0.337 | 0.362 | 0.296 |
| L3 matched | 0.270 | 0.304 | 0.359 | 0.323 | 0.299 | 0.219 | 0.329 | 0.324 | 0.282 |

- **L1 rises, but the matched curve doesn't.** L1 sits near chance before onset (0.52), dips at
  3 s (0.54) and climbs to 0.72 at 8 s. The matched curve starts high (0.62 at −3 s) and ends
  where it started. Its mean over 1–10 s (0.588) is above chance only because its level before
  onset is too (0.589, p = 0.019). The groups below show why.
- **No finger scheme leaves its level before onset.** L2b and L3b stay at chance throughout. Their
  highest single points (L2b 0.596 at 7 s, L3b 0.418 at 9 s) are within what the null gives at one
  t (below).
- **L3** is above chance over 1–10 s (Holm p = 0.010) but doesn't rise (Holm p = 0.55). Its margin
  is rest's (recall below).

**Groups** (L1, C): the share of trials predicted right; all and matched are balanced accuracies.
This is the [order-confound](order-confound-own-recording.md) table, rerun with the paper's rest
class:

| Group | Trials | −3 s | 0 s | 3 s | 6 s | 9 s |
|---|---:|---:|---:|---:|---:|---:|
| still | 42 | 0.76 | 0.81 | 0.67 | 0.57 | 0.69 |
| late rest | 45 | 0.62 | 0.67 | 0.71 | 0.71 | 0.62 |
| tap after a tap | 44 | 0.48 | 0.41 | 0.36 | 0.68 | 0.64 |
| tap after a still | 44 | 0.25 | 0.41 | 0.43 | 0.70 | 0.89 |
| all | 175 | 0.53 | 0.57 | 0.54 | 0.67 | 0.71 |
| matched | 86 | 0.62 | 0.61 | 0.52 | 0.63 | 0.66 |

- **Before onset the groups still split by their previous trial, but the taps' split has
  reversed.** With rest = still alone, a tap after a still was predicted right 0.59–0.68 before
  its onset. Now it is 0.25 at −3 s: the 10 s before such a tap are its late rest, which the model
  is trained to call rest. A still (after a tap) is called rest 0.76 of the time. The two
  shortcuts pull opposite ways in the pooled curve, so its level before onset is near chance
  (0.52). The matched pair keeps only the still's, hence its 0.59.
- **After onset the tap after a still rises most** (0.43 at 3 s to 0.89 at 9 s), as in the
  order-confound record. The tap after a tap rises from 0.41 at 0 s to 0.64–0.68, but in the
  matched curve that rise is cancelled by the stills, which fall from 0.81 to 0.57 at 6 s: a still
  evokes a response too (R9).
- Under D, at −3 s and 9 s: still 0.55 and 0.69, late rest 0.80 and 0.60, tap after a tap 0.52
  and 0.57, tap after a still 0.30 and 0.80 (`groups.csv`).

**Onset and time to peak.** On the matched L1 curve under C no t ≥ 1 s has its interval above the
matched level before onset (0.589): **none**. Under D, descriptive, the first such t is 9 s. Time
to peak under C: L1 8 s, L1 matched 9 s, L2b 7 s, L3b 9 s, L3 7 s, L3 matched 6 s; under D 10, 10,
8, 6, 10 and 9 s. Only L1's peak is a rise above its level before onset.

**Smallest detectable accuracy** under C, the 95th percentile of the permutation null:

| Curve | Chance | Mean over 1–10 s | One t (5 s) |
|---|---:|---:|---:|
| L1 | 0.500 | 0.541 | 0.566 |
| L1 matched | 0.500 | 0.556 | 0.582 |
| L2b | 0.500 | 0.552 | 0.578 |
| L3b | 0.333 | 0.388 | 0.417 |
| L3 | 0.250 | 0.286 | 0.307 |
| L3 matched | 0.250 | 0.296 | 0.318 |

These are one-sided 5 % thresholds of a single quantity; the tests above are two-sided. At one t
they match the binomial approximation in R6 (0.56, 0.59, 0.42 and 0.31) to within 0.02.

**L3 recall**, averaged over 1–10 s, C (chance 0.25): rest 0.526 (0.461–0.591), thumb 0.197
(0.120–0.280), index–middle 0.293 (0.190–0.407), ring–little 0.229 (0.146–0.314). Under D: rest
0.495, thumb 0.183, index–middle 0.260, ring–little 0.179. Rest carries L3's margin; no finger
class is above chance.

**L3b confusion** over 1–10 s, rows true, C:

| True \ predicted | thumb | index–middle | ring–little |
|---|---:|---:|---:|
| thumb | 0.297 | 0.423 | 0.280 |
| index–middle | 0.293 | 0.430 | 0.277 |
| ring–little | 0.286 | 0.386 | 0.329 |

Every row is close to the same mix (about 0.29 / 0.41 / 0.30): the model leans to index–middle
whatever the finger and recognises none. Neither the distinct thumb nor the index–middle /
ring–little errors of the prediction (L11) show. Under D: thumb 0.293 / 0.407 / 0.300,
index–middle 0.133 / 0.470 / 0.397, ring–little 0.257 / 0.432 / 0.311.

**R8, C against D** on L1, the paired difference in the mean over 1–10 s:

| Trials | C − D | 95 % CI | Sign-flip p |
|---|---:|---|---:|
| All (175) | +0.023 | −0.029 to +0.075 | 0.40 |
| Matched (86) | −0.001 | −0.072 to +0.070 | 0.99 |

The choice doesn't beat the default on jittered timing, just as on finger-tapping-2025's test
(0.673 against 0.672). C's 4 s windows don't make L1 rise sooner: at 3 s it is at 0.544 against
D's 0.555.

## Sensitivity check: leaving the twin run out too

**Added after the results above had been read; not in the plan.** It is a sensitivity check, not
a confirmatory result. A later check found that all five runs used seed 1 and that runs 1 and 2
were both started as "run 1", so they share one trial order. Under leave one run out the model
tested on run 1 was trained on run 2, its twin, and the reverse, so an order shortcut could have
helped them. Here the analysis is rerun under C with one change: when run 1 or run 2 is held out,
its twin is left out of training too (trained on runs 3–5). Runs 3–5 are scored as before. D, the
groups, recall, confusion and R8 aren't rerun.

- **Command:** `PYTHONUTF8=1 uv run python -m tools.experiments.own_recording_twin_out --record reports/experiments/data/own-recording-schemes`
- **Run:** 2026-11-19, at `b19eb61`, clean tree.
- **Data:** `twin-out.csv` (both trainings, per curve), `twin-out-by-run.csv` (L1 by held-out
  runs), `twin-out-trials.csv` (per scheme, trial and t, as `trials.csv`, with the runs trained
  on) and `twin-out-settings.json`. The numbers are the `\ownTwinOut…` lines of `numbers.tex`.
  Its other lines are unchanged, which the tool checks.
- **The twin, from the data.** The `events.tsv` of runs 1 and 2 hold the same 56 events in the
  same order, with onsets (from the initial rest) within 2.5 ms. Their durations differ only in
  the final rest, where the recording stopped. Their stimulus logs in `sourcedata/nirsight` have
  the same 55 steps (marker and planned seconds), and both log seed 1, run 1. Runs 3–5 log seed 1
  with run 2, 3 and 4, and each has its own order. No other pair of runs matches. The tool finds
  the twins this way and refuses to run unless it finds runs 1 and 2 only.
- **How.** The record's code, seed and configuration, with the training runs per held-out run as
  the one change. The tool refuses to write unless runs 3–5 reproduce the record's predictions
  exactly (5 088 values in `trials.csv`), and unless the record's values recomputed from its
  `trials.csv` equal its `comparisons.csv` (64 values). Both held. CIs and the sign flip are as
  in the plan (10 000 draws, seed 0). Holm is over the four schemes' rises, as (c), but only for
  reading: the check is outside the plan's families.

C, the record (trained on the other four runs) against twin out; value (95 % CI); the rise's
sign-flip p (Holm over the four schemes):

| Curve | Training | Trials | Before onset (−5 to −1 s) | Mean over 1–10 s | Rise | Rise p |
|---|---|---:|---|---|---|---|
| L1 | record | 175 | 0.523 (0.471–0.578) | 0.630 (0.586–0.676) | +0.107 (+0.041 to +0.172) | 0.0033, Holm 0.013 |
| L1 | twin out | 175 | 0.516 (0.462–0.574) | 0.608 (0.564–0.651) | +0.092 (+0.026 to +0.157) | 0.011, Holm 0.042 |
| L1 matched | record | 86 | 0.589 (0.514–0.661) | 0.588 (0.523–0.654) | −0.000 (−0.090 to +0.089) | 0.99 |
| L1 matched | twin out | 86 | 0.582 (0.506–0.655) | 0.559 (0.493–0.625) | −0.022 (−0.115 to +0.069) | 0.66 |
| L2b | record | 88 | 0.509 (0.434–0.586) | 0.516 (0.453–0.578) | +0.007 (−0.088 to +0.101) | 0.89, Holm 0.91 |
| L2b | twin out | 88 | 0.469 (0.395–0.546) | 0.540 (0.477–0.602) | +0.071 (−0.023 to +0.163) | 0.15, Holm 0.44 |
| L3b | record | 88 | 0.321 (0.255–0.390) | 0.352 (0.290–0.415) | +0.031 (−0.050 to +0.112) | 0.46, Holm 0.91 |
| L3b | twin out | 88 | 0.317 (0.252–0.383) | 0.369 (0.306–0.432) | +0.052 (−0.028 to +0.135) | 0.23, Holm 0.44 |
| L3 | record | 175 | 0.270 (0.225–0.318) | 0.311 (0.269–0.355) | +0.041 (−0.017 to +0.100) | 0.18, Holm 0.55 |
| L3 | twin out | 175 | 0.270 (0.224–0.318) | 0.309 (0.268–0.351) | +0.039 (−0.020 to +0.098) | 0.20, Holm 0.44 |
| L3 matched | record | 86 | 0.305 (0.238–0.378) | 0.300 (0.247–0.355) | −0.005 (−0.084 to +0.075) | 0.91 |
| L3 matched | twin out | 86 | 0.316 (0.247–0.388) | 0.296 (0.247–0.345) | −0.020 (−0.100 to +0.060) | 0.65 |

L1 by held-out runs, C (the record's own trials split, and the same under twin out; runs 3–5
are identical by construction):

| Training | Held out | Trials | Before onset | Mean over 1–10 s | Rise | Rise p |
|---|---|---:|---|---|---|---|
| record | runs 1–2 | 70 | 0.484 (0.415–0.550) | 0.643 (0.575–0.712) | +0.159 (+0.064 to +0.256) | 0.0062 |
| record | runs 3–5 | 105 | 0.547 (0.470–0.621) | 0.622 (0.561–0.680) | +0.075 (−0.011 to +0.162) | 0.10 |
| twin out | runs 1–2 | 70 | 0.468 (0.386–0.548) | 0.588 (0.520–0.654) | +0.120 (+0.022 to +0.219) | 0.035 |
| twin out | runs 3–5 | 105 | 0.547 (0.470–0.621) | 0.622 (0.561–0.680) | +0.075 (−0.011 to +0.162) | 0.10 |

- **L1's rise survives, smaller.** Without the twin it rises +0.092 (CI +0.026 to +0.157, Holm
  p = 0.042) against the record's +0.107. Its level before onset hardly moves (0.516 against
  0.523); the loss is after onset (0.608 against 0.630 over 1–10 s).
- **In the record most of the rise came from runs 1 and 2.** They rose +0.159, runs 3–5 +0.075
  (CI −0.011 to +0.162, p = 0.10). Without the twin runs 1–2 still rise +0.120 (p = 0.035). The
  twin didn't lift their level before onset (0.484, then 0.468, both near chance); it added
  0.055 after onset (0.643 to 0.588).
- **Shared order and less training can't be told apart here.** Without the twin, runs 1 and 2 are
  scored by a model trained on three runs, not four. So the 0.055 is at most what the shared
  order gave.
- **The other readings stand.** The matched L1 curve still doesn't rise (−0.022, p = 0.66), and
  L2b, L3b and L3 don't either (Holm p = 0.44 each). L2b's rise grows to +0.071 but stays within
  what chance gives.

## Deviations

None. Before the tool was committed it was smoke-run once with 200 draws and its tables hidden,
to check that it completes; only its trial counts and configurations were read. The record's
files come from the one run at `60ab2d7`.

## Limits

- **One subject.** Every interval and test is over one person's trials, so none of it says what
  another subject would show. The thresholds above are what this recording can detect: a finger
  effect smaller than about +0.05 over 1–10 s (L2b) can't be told from chance here.
- **The matched control has half the trials** (86), so its interval is wider (about ±0.07 over
  1–10 s). Its null result means "no rise this recording can detect", not "no response".
- **The level before onset is two shortcuts that cancel.** The still's (it follows a tap) and the
  tap after a still's (its late rest is trained as rest) pull opposite ways. The groups show both;
  the pooled level (0.52) hides them.
- **The late rest exists only offline.** A live session has no marker for it, so L1 and L3 here
  aren't what a session would score.
- **Leave one run out isn't in time order**: a later run trains the model for an earlier one.
- **The trial rule leaves out each run's first trial** (5 of 180, the sweep's rule), so that C and
  D grade the same trials.
- **D's balanced classes are uniform LDA priors**, the LDA counterpart of balanced class weights,
  not the program's default LDA as it ships.
- One pair of configurations, chosen on finger-tapping-2025's L1 and not retuned for any scheme.
