# Rest vs tap on the predictable-order recording

_Rest vs tap rises above its level before onset, but the matched control doesn't, so the trial
order explains the rise. With the cued rest and the late rest as rest, rest vs tap is 0.523 before
onset (95 % CI 0.471–0.578, chance 0.50, Holm p = 1) and 0.630 over 1–10 s (0.586–0.676): a rise
of +0.107 (+0.041 to +0.172, Holm p = 0.013), peaking at 0.720 at 8 s. The matched control (the
cued rests and the taps whose previous cued trial was a tap) is at 0.589 before onset and 0.588
after: rise −0.000 (−0.090 to +0.089). No finger scheme rises. The subject has 2–4 bad pairs per
run, more than the good-signal subgroup's limit of 2._

- **Status:** pre-specified, on data already seen
- **RQ:** RQ2 (trial order and timing)
- **Paper elements:** Fig. 3b, Table II block 3, R9, R15, R17
- **Plan committed:** `35315a3`; the tool in `581a202`
- **Run:** 2026-11-21, at `70d34fc`, from a clean worktree with `data/` linked (`settings.json`: `"dirty": false`); 72 s
- **Command:** `PYTHONUTF8=1 uv run python -m tools.experiments.own_recording_schemes --subject 01 --prefix pred --stills 9 --out reports/experiments/data/own-recording-predictable`
- **Data:** `reports/experiments/data/own-recording-predictable/`

The middle rung of the paper's ladder of designs. The open-access dataset alternates rest and
tapping in a fixed order and timing. This recording jitters the timing (rests of 12–20 s), but its
rule that no condition follows itself makes every cued rest follow a tap, while a tap follows a
tap or a cued rest. The balanced-order recording of the same subject
([its record](own-recording-balanced.md)) changes the order and adds cued rests.

The data were analysed before with the same rest class (in a record that this one replaces), so
this record is pre-specified but runs on data already seen. The paper says so.

## Plan

| | |
|---|---|
| Data | `data/bids/eps-finger-tapping-2026`, sub-01, runs 1–5 (NIRSport2 through Aurora, 16 × 16, 5.09 Hz, 48 pairs), recorded 18 November 2026 ([protocol](../own-recording-protocol.md)). All runs used seed 1, and runs 1 and 2 were both started as run 1, so they share one trial order. |
| Rest | **The cued rest (`still`, marker 9) plus the late rest**, the last 10 s of each rest that directly follows a cued rest (`with_late_rests`, added in memory before the windows are labelled, in training and in the held-out run alike). The recording was designed for this rest class, and the program schedules every rest, so a live session knows when a late rest starts. The other rests between trials are in no class. A check stops the run unless each run has 9 cued rests, 9 late rests and 18 taps. |
| Labels | Rest vs tap (**L1**, all trials, chance 0.50) is the scheme the paper reports. Thumb vs other (L2b, 0.50), thumb vs index–middle vs ring–little (L3b, 0.33) and rest vs the three finger groups (L3, 0.25) run as well and stay in this record. Every score is a balanced accuracy. |
| Split | Leave one run out: each of the 5 runs is held out once and scored by a model trained on every window with a class in the other 4. Not in time order. |
| Trials | A held-out trial counts when it starts at least W_max − ½ s = 9.5 s after its run's baseline ends (W_max = 10 s, the grid's longest window). Every run's first trial starts at the baseline's end, so it is left out. Expected: **87 rests (42 cued, 45 late) and 88 taps** (30 thumb, 30 index–middle, 28 ring–little); a late rest after a run's first trial counts. |
| Configuration | The sweep's overall choice `047b7c4010`, built on this dataset's setup: Butterworth band-pass 0.02–0.2 Hz of order 2 after optical density and Beer–Lambert; 4 s windows every 1 s, no label delay; mean and slope of HbO and HbR per pair; logistic regression (C = 1) with balanced class weights. The baseline is the initial rest, from the markers. A guard checks the point's id. No other configuration runs. |
| Scoring | Every window of the held-out run predicted (`within_trial=False`), t = −5 to 10 s since onset in 1 s steps; the five held-out runs' trials pooled into one curve per scheme, each trial tested once. |
| Quantities | **The level before onset**: the mean over t = −5 to −1 s. **The value at onset**: t = 0. **The mean over 1–10 s.** **The rise**: the mean over 1–10 s minus the level before onset. The values at 3 and 6 s; the peak over t = 0–10 s and its time (first on a tie). |
| Matched control | L1 and L3 on the trials whose previous cued trial is a tap: the cued rests (all 42 follow a tap) and the 44 taps after a tap. Late rests and taps after a cued rest are left out. Same models; only the scored trials change. |
| Groups | L1's share right per t for the cued rest after a tap, the late rest, the tap after a tap and the tap after a cued rest. |
| Bad pairs | Each run's pairs flagged bad by the good-signal subgroup's own rule (SCI < 0.6 or CV > 15 % over the baseline from the markers; at most 2 for the subgroup), in `settings.json`, `quality.csv` and as `\predBadPairsMin` and `\predBadPairsMax`. Descriptive: the paper sets this subject beside the subgroup and reports the counts. |
| Statistics | One subject, so trials are the unit. **CIs**: bootstrap over trials, resampled within class, 10 000 draws, seed 0, percentile 95 %. **p**: (a) the mean over 1–10 s and (b) the level before onset against chance, with the labels permuted within each held-out run (10 000 permutations, two-sided); (c) the rise against 0, a per-trial sign flip weighted so that the statistic is the balanced rise (10 000, two-sided). Holm over L1, L2b, L3b and L3 within each of (a), (b) and (c). The matched curves' tests are reported uncorrected, outside the families. **Permutation threshold**: per curve, the 95th percentile of the permutation null for the mean over 1–10 s. |
| Reading rule | **The order explains rest vs tap's rise** when rest vs tap rises (test (c), Holm p < 0.05) but the matched control's rise has a 95 % CI that includes 0. If the matched control rises too (CI above 0), the order explains at most the difference between the two rises, and the paper says that instead. If rest vs tap doesn't rise, the paper says so. The level before onset and the value at onset are reported for both curves either way. |
| Outputs | `settings.json` (subject, prefix, runs, stills per run, rest class, bad-pair counts, commit, `dirty`), `trials.csv`, `curves-schemes.csv`, `groups.csv`, `comparisons.csv`, `recall-L3.csv`, `confusion-L3b.csv`, `null.csv`, `quality.csv`, `numbers.tex` (prefix `pred`). |
| Run | Once, from a clean worktree at a commit that holds this plan and the tool. The data and results of the earlier run of this record, with the cued rest only (`7f2a0ef`, `56c955b`), are replaced. |

## Results

Each run had 9 cued rests, 9 late rests and 18 taps before the trial rule. After it the pooled
curves hold 87 rests (42 cued, 45 late) and 88 taps (30 thumb, 30 index–middle, 28 ring–little);
the matched control holds the 42 cued rests and 44 taps after a tap. These numbers are identical
to the earlier late-rest analysis of these data. The tables are the tool's output; the paper's
numbers are in `numbers.tex`. CIs come from the bootstrap over trials; p for (a) and (b) from the
within-run permutation, for (c) from the sign flip, each with 10 000 draws.

Value (95 % CI):

| Curve | Chance | Before onset (−5 to −1 s) | t = 0 s | Mean over 1–10 s | Rise | t = 3 s | t = 6 s | Peak (time) |
|---|---:|---|---|---|---|---|---|---|
| L1 | 0.500 | 0.523 (0.471 to 0.578) | 0.572 (0.504 to 0.641) | 0.630 (0.586 to 0.676) | +0.107 (+0.041 to +0.172) | 0.544 (0.475 to 0.612) | 0.668 (0.600 to 0.737) | 0.720 (0.651 to 0.783) (8 s) |
| L1 matched | 0.500 | 0.589 (0.514 to 0.661) | 0.609 (0.516 to 0.702) | 0.588 (0.523 to 0.654) | −0.000 (−0.090 to +0.089) | 0.515 (0.412 to 0.610) | 0.627 (0.522 to 0.729) | 0.663 (0.560 to 0.757) (9 s) |
| L2b | 0.500 | 0.509 (0.434 to 0.586) | 0.513 (0.420 to 0.613) | 0.516 (0.453 to 0.578) | +0.007 (−0.088 to +0.101) | 0.486 (0.384 to 0.594) | 0.571 (0.470 to 0.672) | 0.596 (0.488 to 0.704) (7 s) |
| L3b | 0.333 | 0.321 (0.255 to 0.390) | 0.309 (0.217 to 0.408) | 0.352 (0.290 to 0.415) | +0.031 (−0.050 to +0.112) | 0.329 (0.237 to 0.430) | 0.374 (0.273 to 0.477) | 0.418 (0.317 to 0.520) (9 s) |
| L3 | 0.250 | 0.270 (0.225 to 0.318) | 0.289 (0.226 to 0.355) | 0.311 (0.269 to 0.355) | +0.041 (−0.017 to +0.100) | 0.249 (0.191 to 0.311) | 0.337 (0.263 to 0.414) | 0.362 (0.287 to 0.441) (7 s) |
| L3 matched | 0.250 | 0.305 (0.238 to 0.378) | 0.323 (0.235 to 0.422) | 0.300 (0.247 to 0.355) | −0.005 (−0.084 to +0.075) | 0.219 (0.147 to 0.301) | 0.342 (0.234 to 0.455) | 0.342 (0.234 to 0.455) (6 s) |

Tests. Holm over L1, L2b, L3b and L3 within each of (a), (b) and (c); the matched curves
uncorrected:

| Curve | (a) mean over 1–10 s vs chance | (b) before onset vs chance | (c) rise vs 0 |
|---|---|---|---|
| L1 | p = 0.0001, Holm 0.0004 | p = 0.40, Holm 1 | p = 0.0033, Holm 0.013 |
| L1 matched | p = 0.0084 | p = 0.019 | p = 0.99 |
| L2b | p = 0.64, Holm 1 | p = 0.85, Holm 1 | p = 0.89, Holm 0.91 |
| L3b | p = 0.57, Holm 1 | p = 0.73, Holm 1 | p = 0.46, Holm 0.91 |
| L3 | p = 0.0034, Holm 0.010 | p = 0.42, Holm 1 | p = 0.18, Holm 0.55 |
| L3 matched | p = 0.079 | p = 0.11 | p = 0.91 |

The curve, balanced accuracy:

| Curve | −5 s | −3 s | −1 s | 0 s | 1 s | 3 s | 5 s | 7 s | 10 s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| L1 | 0.521 | 0.527 | 0.544 | 0.572 | 0.566 | 0.544 | 0.634 | 0.691 | 0.668 |
| L1 matched | 0.564 | 0.620 | 0.611 | 0.609 | 0.550 | 0.515 | 0.605 | 0.604 | 0.628 |
| L2b | 0.502 | 0.510 | 0.495 | 0.513 | 0.454 | 0.486 | 0.528 | 0.596 | 0.493 |
| L3b | 0.354 | 0.317 | 0.297 | 0.309 | 0.310 | 0.329 | 0.340 | 0.396 | 0.352 |
| L3 | 0.277 | 0.262 | 0.291 | 0.289 | 0.283 | 0.249 | 0.337 | 0.362 | 0.296 |
| L3 matched | 0.270 | 0.304 | 0.359 | 0.323 | 0.299 | 0.219 | 0.329 | 0.324 | 0.282 |

L1 by group, the share of trials predicted right (all and matched: balanced accuracy):

| Group | Trials | −3 s | 0 s | 3 s | 6 s | 9 s |
|---|---:|---:|---:|---:|---:|---:|
| Cued rest after a tap | 42 | 0.76 | 0.81 | 0.67 | 0.57 | 0.69 |
| Late rest | 45 | 0.62 | 0.67 | 0.71 | 0.71 | 0.62 |
| Tap after a tap | 44 | 0.48 | 0.41 | 0.36 | 0.68 | 0.64 |
| Tap after a cued rest | 44 | 0.25 | 0.41 | 0.43 | 0.70 | 0.89 |
| All | 175 | 0.53 | 0.57 | 0.54 | 0.67 | 0.71 |
| Matched | 86 | 0.62 | 0.61 | 0.52 | 0.63 | 0.66 |

(No cued rest follows a cued rest in this design.) Permutation threshold for the mean over
1–10 s: L1 0.541, L1 matched 0.556, L2b 0.552, L3b 0.388, L3 0.286. L3's recall over 1–10 s: rest
0.526, thumb 0.197, index–middle 0.293, ring–little 0.229. Bad pairs per run, by the good-signal
subgroup's rule: 2, 2, 4, 3, 3.

**Reading.**

- **Rest vs tap rises, the matched control doesn't.** L1 is at chance before onset (0.523, Holm
  p = 1) and rises +0.107 (Holm p = 0.013). The matched control, whose classes share their previous
  cued trial, is already at 0.589 before onset and stays there. By the plan's reading rule the trial
  order explains the rise.
- **The level before onset is near chance because the groups cancel.** Before onset a cued rest is
  called rest 0.76 of the time, while a tap after a cued rest is called tap only 0.25 of the time:
  the seconds before it are a late rest, trained as rest. The late rest balances the rest class's
  preceding trials overall, but not group by group.
- **Taps after a cued rest** reach 0.89 at 9 s, against 0.64 for taps after a tap; they follow at
  least 34 s without tapping, so no earlier tap's response overlaps theirs (reasoning, not tested).
- **No finger scheme rises** (Holm p ≥ 0.55), and L3's margin above chance is rest's.

## Deviations

None.

## Limits

- One subject; the paper's claims about this recording are scoped to it.
- Runs 1 and 2 share one trial order, so testing run 1 uses a model trained on its twin, and the
  reverse.
- Leave one run out isn't in time order: a later run trains a model for an earlier one.
- The data were analysed before this plan, with this rest class and the same tool settings.
