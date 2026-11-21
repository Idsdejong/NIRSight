# Rest vs tap on the predictable-order recording

_Results pending: the plan below, with the late rest in the rest class, is committed before the
run._

- **Status:** planned; once run, pre-specified on data already seen
- **RQ:** RQ2 (trial order and timing)
- **Paper elements:** Fig. 2b, Table II block 3, R9, R15, R17
- **Plan committed:** this commit; the tool with the late rest in the next
- **Run:** pending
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

Pending.

## Deviations

Pending.

## Limits

- One subject; the paper's claims about this recording are scoped to it.
- Runs 1 and 2 share one trial order, so testing run 1 uses a model trained on its twin, and the
  reverse.
- Leave one run out isn't in time order: a later run trains a model for an earlier one.
- The data were analysed before this plan, with this rest class.
