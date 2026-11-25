# Rest vs tap on the predictable-order recording

_Under the open-access choice, rest vs tap doesn't rise above its level before onset: by the
reading rule the record says so. With the cued rest and the late rest as rest, rest vs tap is
0.540 before onset (95 % CI 0.485–0.596, chance 0.50, Holm p = 0.61) and 0.598 over 1–10 s
(0.560–0.638, Holm p = 0.0004): a rise of +0.058 (−0.006 to +0.122, Holm p = 0.36), peaking at
0.731 at 9 s. The matched control (the cued rests and the taps whose previous cued trial was a
tap) is at 0.561 before onset and 0.560 after: rise −0.001 (−0.099 to +0.097). No finger scheme
rises. The subject has 2–4 bad pairs per run, more than the good-signal subgroup's limit of 2._

- **Status:** pre-specified, on data already seen (rerun 25 November 2026 with the open-access
  development choice of the new sweep; first run 21 November 2026 at `70d34fc` with `047b7c4010`)
- **RQ:** RQ2 (trial order and timing)
- **Paper elements:** Fig. 3b, Table II block 3, R9, R15, R17
- **Plan committed:** `35315a3`; the tool in `581a202`, its open-access choice in `4a9ea6b`
- **Run:** 25 November 2026, at `22dc947`, from a clean worktree with `data/` linked
  (`settings.json`: `"dirty": false`); about 100 s
- **Command:** `PYTHONUTF8=1 uv run python -m tools.experiments.own_recording_schemes --subject 01 --prefix pred --stills 9 --out reports/experiments/data/own-recording-predictable`
- **Data:** `reports/experiments/data/own-recording-predictable/`

The middle rung of the paper's ladder of designs. The open-access dataset alternates rest and
tapping in a fixed order and timing. This recording jitters the timing (rests of 12–20 s), but its
rule that no condition follows itself makes every cued rest follow a tap, while a tap follows a
tap or a cued rest. The balanced-order recording, of a second subject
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
the matched control holds the 42 cued rests and 44 taps after a tap. The tables are the tool's
output; the paper's numbers are in `numbers.tex`. CIs come from the bootstrap over trials; p for
(a) and (b) from the within-run permutation, for (c) from the sign flip, each with 10 000 draws.

Every held-out run is scored by the open-access development choice of the new RQ4 sweep (the
`overall` row of `rq4-sweep/open-develop/chosen.csv`): logistic regression `d3db289f1a`, built on
this dataset's grid, plain leave one run out. L2b, L3b and L3 use it rebuilt on their classes.

Value (95 % CI):

| Curve | Chance | Before onset (−5 to −1 s) | t = 0 s | Mean over 1–10 s | Rise | t = 3 s | t = 6 s | Peak (time) |
|---|---:|---|---|---|---|---|---|---|
| L1 | 0.500 | 0.540 (0.485 to 0.596) | 0.533 (0.464 to 0.601) | 0.598 (0.560 to 0.638) | +0.058 (−0.006 to +0.122) | 0.515 (0.440 to 0.589) | 0.611 (0.537 to 0.680) | 0.731 (0.663 to 0.794) (9 s) |
| L1 matched | 0.500 | 0.561 (0.479 to 0.644) | 0.563 (0.470 to 0.656) | 0.560 (0.502 to 0.618) | −0.001 (−0.099 to +0.097) | 0.490 (0.385 to 0.595) | 0.592 (0.486 to 0.696) | 0.675 (0.571 to 0.770) (9 s) |
| L2b | 0.500 | 0.503 (0.430 to 0.579) | 0.529 (0.429 to 0.630) | 0.484 (0.424 to 0.547) | −0.019 (−0.112 to +0.072) | 0.443 (0.342 to 0.551) | 0.520 (0.418 to 0.628) | 0.563 (0.461 to 0.664) (7 s) |
| L3b | 0.333 | 0.338 (0.266 to 0.413) | 0.353 (0.261 to 0.446) | 0.343 (0.280 to 0.407) | +0.005 (−0.085 to +0.092) | 0.329 (0.237 to 0.429) | 0.352 (0.252 to 0.453) | 0.409 (0.306 to 0.512) (8 s) |
| L3 | 0.250 | 0.273 (0.228 to 0.322) | 0.289 (0.228 to 0.355) | 0.298 (0.258 to 0.339) | +0.025 (−0.035 to +0.082) | 0.264 (0.205 to 0.328) | 0.347 (0.274 to 0.425) | 0.356 (0.281 to 0.432) (7 s) |
| L3 matched | 0.250 | 0.282 (0.216 to 0.352) | 0.285 (0.203 to 0.377) | 0.286 (0.232 to 0.343) | +0.005 (−0.082 to +0.090) | 0.294 (0.202 to 0.393) | 0.302 (0.203 to 0.404) | 0.356 (0.252 to 0.462) (7 s) |

Tests. Holm over L1, L2b, L3b and L3 within each of (a), (b) and (c); the matched curves
uncorrected:

| Curve | (a) mean over 1–10 s vs chance | (b) before onset vs chance | (c) rise vs 0 |
|---|---|---|---|
| L1 | p = 0.0001, Holm 0.0004 | p = 0.15, Holm 0.61 | p = 0.089, Holm 0.36 |
| L1 matched | p = 0.042 | p = 0.16 | p = 0.98 |
| L2b | p = 0.64, Holm 1 | p = 0.94, Holm 1 | p = 0.68, Holm 1 |
| L3b | p = 0.77, Holm 1 | p = 0.90, Holm 1 | p = 0.92, Holm 1 |
| L3 | p = 0.019, Holm 0.058 | p = 0.32, Holm 0.96 | p = 0.42, Holm 1 |
| L3 matched | p = 0.18 | p = 0.34 | p = 0.92 |

The curve, balanced accuracy:

| Curve | −5 s | −3 s | −1 s | 0 s | 1 s | 3 s | 5 s | 7 s | 10 s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| L1 | 0.515 | 0.550 | 0.521 | 0.533 | 0.532 | 0.515 | 0.554 | 0.634 | 0.669 |
| L1 matched | 0.527 | 0.562 | 0.550 | 0.563 | 0.491 | 0.490 | 0.523 | 0.545 | 0.596 |
| L2b | 0.545 | 0.487 | 0.495 | 0.529 | 0.479 | 0.443 | 0.476 | 0.563 | 0.468 |
| L3b | 0.354 | 0.377 | 0.309 | 0.353 | 0.319 | 0.329 | 0.361 | 0.386 | 0.331 |
| L3 | 0.240 | 0.297 | 0.274 | 0.289 | 0.260 | 0.264 | 0.343 | 0.356 | 0.272 |
| L3 matched | 0.240 | 0.319 | 0.295 | 0.285 | 0.263 | 0.294 | 0.297 | 0.356 | 0.288 |

L1 by group, the share of trials predicted right (all and matched: balanced accuracy):

| Group | Trials | −3 s | 0 s | 3 s | 6 s | 9 s |
|---|---:|---:|---:|---:|---:|---:|
| Cued rest after a tap | 42 | 0.74 | 0.79 | 0.55 | 0.55 | 0.69 |
| Late rest | 45 | 0.73 | 0.67 | 0.60 | 0.64 | 0.69 |
| Tap after a tap | 44 | 0.39 | 0.34 | 0.43 | 0.64 | 0.66 |
| Tap after a cued rest | 44 | 0.34 | 0.34 | 0.48 | 0.61 | 0.89 |
| All | 175 | 0.55 | 0.53 | 0.51 | 0.61 | 0.73 |
| Matched | 86 | 0.56 | 0.56 | 0.49 | 0.59 | 0.67 |

(No cued rest follows a cued rest in this design.) Permutation threshold for the mean over
1–10 s: L1 0.536, L1 matched 0.551, L2b 0.552, L3b 0.387, L3 0.284, L3 matched 0.295. L3's recall
over 1–10 s: rest 0.548, thumb 0.197, index–middle 0.263, ring–little 0.182. Bad pairs per run,
by the good-signal subgroup's rule: 2, 2, 4, 3, 3.

**Reading.**

- **Rest vs tap doesn't rise** by the reading rule: its rise of +0.058 has Holm p = 0.36 and a CI
  that includes 0. It is above chance over 1–10 s (0.598, Holm p = 0.0004) and peaks at 0.731 at
  9 s. The matched control, whose classes share their previous cued trial, is at 0.561 before
  onset and stays there (rise −0.001).
- **Before onset the groups pull apart.** A cued rest is called rest 0.74 of the time at −3 s,
  a tap after a cued rest is called tap 0.34 of the time: the seconds before it are a late rest,
  trained as rest. Over all trials the level before onset is 0.540 (Holm p = 0.61).
- **Taps after a cued rest** reach 0.89 at 9 s, against 0.66 for taps after a tap.
- **No finger scheme rises** (Holm p = 1), and L3's margin above chance is rest's (recall 0.548).

## Deviations

- **Rerun with the new RQ4 sweep's open-access choice** (25 November 2026). The plan named the
  first sweep's `047b7c4010` (logistic regression with balanced class weights; 4 s windows, mean
  and slope, Butterworth 0.02–0.2 Hz). After the sweep was redone ([sweep plan](../sweep-plan.md)),
  which doesn't sweep this recording, every run is scored by the open-access development choice,
  logistic regression `d3db289f1a` (class-balanced in the new grid), built on this dataset's
  grid, plain leave one run out. L2b, L3b and L3 use it rebuilt on their classes. Training
  follows the configuration's training windows, as in the sweep. The rest class, trial rule,
  scoring, statistics and reading rule are unchanged. The first run (21 November, `70d34fc`)
  had rest vs tap rising +0.107 (Holm p = 0.013) with the matched control flat.

## Limits

- One subject; the paper's claims about this recording are scoped to it.
- Runs 1 and 2 share one trial order, so testing run 1 uses a model trained on its twin, and the
  reverse.
- Leave one run out isn't in time order: a later run trains a model for an earlier one.
- The data were analysed before this plan, with this rest class and the same tool settings.
- The configuration was chosen on the open-access dataset, not on this recording.
