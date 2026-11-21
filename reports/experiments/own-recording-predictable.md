# Rest vs tap on the predictable-order recording

_With the cued rest as the only rest, rest vs tap is already above chance before onset and doesn't
rise after it. Its level before onset is 0.636 (95 % CI 0.566–0.702, chance 0.50, Holm p = 0.002),
its value at onset 0.611, and its mean over 1–10 s 0.654 (0.598–0.708): a rise of +0.018 (−0.063 to
+0.099, Holm p = 1). The matched control (the cued rest against taps after a tap) is at 0.598 before
onset and doesn't rise either (−0.002, −0.099 to +0.096). So the predictable order gives rest vs tap
its score before any response to the current trial. No finger scheme rises. The subject has 2–4 bad
pairs per run, more than the good-signal subgroup's limit of 2._

- **Status:** pre-specified, on data already seen
- **RQ:** RQ2 (trial order and timing)
- **Paper elements:** Fig. 2b, Table II block 3, R15, R17
- **Plan committed:** `c3dafdf`; the tool in `3eb76b6`
- **Run:** 2026-11-21, at `f7eaadf`, from a clean worktree with `data/` linked (`settings.json`: `"dirty": false`); 61 s
- **Command:** `PYTHONUTF8=1 uv run python -m tools.experiments.own_recording_schemes --subject 01 --prefix pred --out reports/experiments/data/own-recording-predictable`
- **Data:** `reports/experiments/data/own-recording-predictable/`

The middle rung of the paper's ladder of designs. The open-access dataset alternates rest and
tapping in a fixed order and timing. This recording jitters the timing (rests of 12–20 s), but its
rule that no condition follows itself makes every cued rest follow a tap, while a tap follows a
tap or a cued rest. So the preceding trial predicts the label. The balanced-order recording of the
same subject ([its record](own-recording-balanced.md)) changes only the order.

The data were analysed before (with a different rest class, in records now deleted), so this
record is pre-specified but runs on data already seen. The paper says so.

## Plan

| | |
|---|---|
| Data | `data/bids/eps-finger-tapping-2026`, sub-01, runs 1–5 (NIRSport2 through Aurora, 16 × 16, 5.09 Hz, 48 pairs), recorded 18 November 2026 ([protocol](../own-recording-protocol.md)). All runs used seed 1, and runs 1 and 2 were both started as run 1, so they share one trial order. |
| Rest | **The cued rest only** (`still`, marker 9). It is the only rest with a live marker: a live session knows when a cued rest starts and nothing else about the rests between trials. The rests between trials are in no class. A check stops the run unless each run has 9 cued rests and 18 taps. |
| Labels | Rest vs tap (**L1**, all trials, chance 0.50) is the scheme the paper reports. Thumb vs other (L2b, 0.50), thumb vs index–middle vs ring–little (L3b, 0.33) and rest vs the three finger groups (L3, 0.25) run as well and stay in this record. Every score is a balanced accuracy. |
| Split | Leave one run out: each of the 5 runs is held out once and scored by a model trained on every window with a class in the other 4. Not in time order. |
| Trials | A held-out trial counts when it starts at least W_max − ½ s = 9.5 s after its run's baseline ends (W_max = 10 s, the grid's longest window). Every run's first trial starts at the baseline's end, so it is left out. Expected: **42 cued rests and 88 taps** (30 thumb, 30 index–middle, 28 ring–little). |
| Configuration | The sweep's overall choice `047b7c4010`, built on this dataset's setup: Butterworth band-pass 0.02–0.2 Hz of order 2 after optical density and Beer–Lambert; 4 s windows every 1 s, no label delay; mean and slope of HbO and HbR per pair; logistic regression (C = 1) with balanced class weights. The baseline is the initial rest, from the markers. A guard checks the point's id. No other configuration runs. |
| Scoring | Every window of the held-out run predicted (`within_trial=False`), t = −5 to 10 s since onset in 1 s steps; the five held-out runs' trials pooled into one curve per scheme, each trial tested once. |
| Quantities | **The level before onset**: the mean over t = −5 to −1 s. **The value at onset**: t = 0. **The mean over 1–10 s.** **The rise**: the mean over 1–10 s minus the level before onset. The values at 3 and 6 s; the peak over t = 0–10 s and its time (first on a tie). |
| Matched control | L1 and L3 on the trials whose previous cued trial is a tap: the cued rests (all 42 follow a tap) and the taps after a tap. Same models; only the scored trials change. |
| Groups | L1's share right per t for the cued rest, the tap after a tap and the tap after a cued rest. |
| Bad pairs | Each run's pairs flagged bad by the good-signal subgroup's own rule (SCI < 0.6 or CV > 15 % over the baseline from the markers; at most 2 for the subgroup), in `settings.json`, `quality.csv` and as `\predBadPairsMin` and `\predBadPairsMax`. Descriptive: the paper sets this subject beside the subgroup and reports the counts. |
| Statistics | One subject, so trials are the unit. **CIs**: bootstrap over trials, resampled within class, 10 000 draws, seed 0, percentile 95 %. **p**: (a) the mean over 1–10 s and (b) the level before onset against chance, with the labels permuted within each held-out run (10 000 permutations, two-sided); (c) the rise against 0, a per-trial sign flip weighted so that the statistic is the balanced rise (10 000, two-sided). Holm over L1, L2b, L3b and L3 within each of (a), (b) and (c). The matched curves' tests are reported uncorrected, outside the families. **Permutation threshold**: per curve, the 95th percentile of the permutation null for the mean over 1–10 s. |
| Reading rule | **The order explains rest vs tap's rise** when the matched control's rise has a 95 % CI that includes 0. If the matched control rises (CI above 0), the order explains at most the difference between the pooled rise and the matched rise, and the paper says that instead. The level before onset and the value at onset are reported for both curves either way. |
| Outputs | `settings.json` (subject, prefix, runs, rest class, bad-pair counts, commit, `dirty`), `trials.csv`, `curves-schemes.csv`, `groups.csv`, `comparisons.csv`, `recall-L3.csv`, `confusion-L3b.csv`, `null.csv`, `quality.csv`, `numbers.tex` (prefix `pred`). |
| Run | Once, from a clean worktree at a commit that holds this plan and the tool. |

## Results

Each run had 9 cued rests and 18 taps before the trial rule. After it the pooled curves hold the
planned 42 cued rests and 88 taps (30 thumb, 30 index–middle, 28 ring–little); the matched control
holds the 42 cued rests and 44 taps after a tap. The tables are the tool's output; the paper's
numbers are in `numbers.tex`. CIs come from the bootstrap over trials; p for (a) and (b) from the
within-run permutation, for (c) from the sign flip, each with 10 000 draws.

Value (95 % CI):

| Curve | Chance | Before onset (−5 to −1 s) | t = 0 s | Mean over 1–10 s | Rise | t = 3 s | t = 6 s | Peak (time) |
|---|---:|---|---|---|---|---|---|---|
| L1 | 0.500 | 0.636 (0.566 to 0.702) | 0.611 (0.522 to 0.699) | 0.654 (0.598 to 0.708) | +0.018 (−0.063 to +0.099) | 0.599 (0.510 to 0.692) | 0.643 (0.551 to 0.732) | 0.700 (0.613 to 0.783) (8 s) |
| L1 matched | 0.500 | 0.598 (0.517 to 0.676) | 0.560 (0.455 to 0.665) | 0.596 (0.532 to 0.659) | −0.002 (−0.099 to +0.096) | 0.537 (0.433 to 0.641) | 0.592 (0.487 to 0.697) | 0.638 (0.533 to 0.741) (8 s) |
| L2b | 0.500 | 0.509 (0.434 to 0.586) | 0.513 (0.420 to 0.613) | 0.516 (0.453 to 0.578) | +0.007 (−0.088 to +0.101) | 0.486 (0.384 to 0.594) | 0.571 (0.470 to 0.672) | 0.596 (0.488 to 0.704) (7 s) |
| L3b | 0.333 | 0.321 (0.255 to 0.390) | 0.309 (0.217 to 0.408) | 0.352 (0.290 to 0.415) | +0.031 (−0.050 to +0.112) | 0.329 (0.237 to 0.430) | 0.374 (0.273 to 0.477) | 0.418 (0.317 to 0.520) (9 s) |
| L3 | 0.250 | 0.311 (0.255 to 0.371) | 0.277 (0.209 to 0.348) | 0.320 (0.273 to 0.368) | +0.009 (−0.060 to +0.078) | 0.283 (0.216 to 0.357) | 0.304 (0.226 to 0.382) | 0.363 (0.282 to 0.443) (9 s) |
| L3 matched | 0.250 | 0.289 (0.215 to 0.370) | 0.252 (0.173 to 0.343) | 0.298 (0.240 to 0.359) | +0.009 (−0.085 to +0.102) | 0.239 (0.162 to 0.326) | 0.330 (0.225 to 0.444) | 0.353 (0.248 to 0.461) (4 s) |

Tests. Holm over L1, L2b, L3b and L3 within each of (a), (b) and (c); the matched curves
uncorrected:

| Curve | (a) mean over 1–10 s vs chance | (b) before onset vs chance | (c) rise vs 0 |
|---|---|---|---|
| L1 | p = 0.0001, Holm 0.0004 | p = 0.0005, Holm 0.002 | p = 0.68, Holm 1 |
| L1 matched | p = 0.0056 | p = 0.02 | p = 0.98 |
| L2b | p = 0.64, Holm 1 | p = 0.85, Holm 1 | p = 0.89, Holm 1 |
| L3b | p = 0.57, Holm 1 | p = 0.73, Holm 1 | p = 0.46, Holm 1 |
| L3 | p = 0.0049, Holm 0.015 | p = 0.026, Holm 0.078 | p = 0.81, Holm 1 |
| L3 matched | p = 0.093 | p = 0.27 | p = 0.85 |

The curve, balanced accuracy:

| Curve | −5 s | −3 s | −1 s | 0 s | 1 s | 3 s | 5 s | 7 s | 10 s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| L1 | 0.612 | 0.636 | 0.658 | 0.611 | 0.670 | 0.599 | 0.650 | 0.648 | 0.683 |
| L1 matched | 0.572 | 0.608 | 0.619 | 0.560 | 0.608 | 0.537 | 0.616 | 0.591 | 0.626 |
| L2b | 0.502 | 0.510 | 0.495 | 0.513 | 0.454 | 0.486 | 0.528 | 0.596 | 0.493 |
| L3b | 0.354 | 0.317 | 0.297 | 0.309 | 0.310 | 0.329 | 0.340 | 0.396 | 0.352 |
| L3 | 0.305 | 0.308 | 0.315 | 0.277 | 0.311 | 0.283 | 0.286 | 0.317 | 0.361 |
| L3 matched | 0.263 | 0.302 | 0.294 | 0.252 | 0.283 | 0.239 | 0.293 | 0.317 | 0.327 |

L1 by group, the share of trials predicted right (all and matched: balanced accuracy):

| Group | Trials | −3 s | 0 s | 3 s | 6 s | 9 s |
|---|---:|---:|---:|---:|---:|---:|
| Cued rest | 42 | 0.74 | 0.64 | 0.62 | 0.55 | 0.55 |
| Tap after tap | 44 | 0.48 | 0.48 | 0.45 | 0.64 | 0.66 |
| Tap after a cued rest | 44 | 0.59 | 0.68 | 0.70 | 0.84 | 0.98 |
| All | 130 | 0.64 | 0.61 | 0.60 | 0.64 | 0.68 |
| Matched | 86 | 0.61 | 0.56 | 0.54 | 0.59 | 0.60 |

Permutation threshold (95th percentile of the null) for the mean over 1–10 s: L1 0.552, L1 matched
0.559, L2b 0.552, L3b 0.388, L3 0.292, L3 matched 0.296. L3's recall over 1–10 s: rest 0.471, thumb
0.213, index–middle 0.313, ring–little 0.282. L3b's confusion lies near a third in every cell
(the thumb is predicted as index–middle 0.423 of the time, as thumb 0.297).

Bad pairs per run, by the good-signal subgroup's rule: 2, 2, 4, 3, 3. Every run but runs 1 and 2
exceeds the subgroup's limit of 2.

**Reading.**

- **Rest vs tap scores before any response, and doesn't rise.** Its level before onset (0.636) is
  above chance (Holm p = 0.002), and its mean over 1–10 s (0.654) is no higher: the rise is +0.018,
  CI across 0. The groups show where the score comes from: before onset the cued rest is called
  rest 0.74 of the time and the tap after a cued rest is called tap 0.59 of the time, while the tap
  after a tap sits at 0.48. The preceding trial predicts the label, and the model reads it.
- **The matched control doesn't rise either** (−0.002, CI −0.099 to +0.096). By the plan's reading
  rule the order explains the rise. ⚠ The plan expected a pooled rise for the matched control to
  remove; with the cued rest as the only rest there is none, because the score is already there
  before onset. The record states that instead.
- **Taps after a cued rest** reach 0.84 at 6 s and 0.98 at 9 s, against 0.64–0.66 for taps after a
  tap. These taps follow at least 34 s without tapping (two rests of 12–20 s around a 10 s cued
  rest), so no earlier tap's response overlaps theirs (reasoning, not tested).
- **No finger scheme rises** (Holm p = 1 for L2b, L3b and L3), and L3's margin above chance is
  rest's.

## Deviations

None. The run's commit, `f7eaadf`, is one commit after the tool's `3eb76b6`; it changes documents
only.

## Limits

- One subject; the paper's claims about this recording are scoped to it.
- Runs 1 and 2 share one trial order, so testing run 1 uses a model trained on its twin, and the
  reverse.
- Leave one run out isn't in time order: a later run trains a model for an earlier one.
- The data were analysed before this plan, with another rest class.
