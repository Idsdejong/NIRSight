# Rest vs tap on the balanced-order recording

_Outcome A by the decision rule: rest vs tap's rise passes Holm and its CI lies above 0. With the
order balanced and each held-out run scored by the sweep's nested choice for it, rest vs tap is
0.502 before onset (95 % CI 0.470–0.535, chance 0.50, Holm p = 1) and 0.700 over 1–10 s
(0.673–0.727, Holm p = 0.0004): a rise of +0.198 (+0.159 to +0.236, Holm p = 0.0004). It peaks
at 0.887 at 8 s. The matched control rises alike (+0.194, +0.137 to +0.248). The subject, a
second team member, has 0–1 bad pairs per run._

- **Status:** done (rerun 25 November 2026 with the new sweep's nested choices; first run
  24 November 2026 at `a6e0cd2` with `047b7c4010`)
- **RQ:** RQ2 (trial order and timing)
- **Paper elements:** Fig. 3b, Table II block 3, R16, R17, M10; the A or B text of the abstract,
  P4, P16, P19 and P22
- **Plan committed:** `d00819a` (first `c3dafdf`, with 9 cued rests)
- **Run:** 25 November 2026 at `22dc947` (the tool change in `4a9ea6b`), from a clean worktree
  (`"dirty": false`); about 100 s
- **Command:** `PYTHONUTF8=1 uv run python -m tools.experiments.own_recording_schemes --subject 02 --prefix bal --stills 12 --nested own-balanced --out reports/experiments/data/own-recording-balanced`
- **Data:** `reports/experiments/data/own-recording-balanced/`

The last rung of the paper's ladder of designs. In the [predictable-order
recording](own-recording-predictable.md) no condition could follow itself, and the cued rest is
one condition against five fingers, so every cued rest followed a tap and the preceding trial
predicted the label. This recording keeps the cap, montage, device, cue screen, 10 s
trials, rests of 12–20 s, 18 taps per run, five runs and the rest class (the cued rest plus the
late rest), and changes the order. The subject is a second team member, not the
predictable-order recording's (decided on 24 November, before the recording). Repeats are allowed (at most twice in a row), and each run has
12 cued rests instead of 9. With the late rest in the rest class, only that many cued rests let a
seed balance the preceding trial: with 9, a cued rest would precede 67.8 % of the rest class but
33.0 % of the taps. The order, with the share of cued rests it needs, is therefore the one change
between the two records. The [fixed-order recording](own-recording-fixed-order.md) of this
subject follows in the same session as sub-03. Protocol and run orders:
[own-recording-protocol-fixed.md](../own-recording-protocol-fixed.md).

## Plan

| | |
|---|---|
| Data | `data/bids/eps-finger-tapping-2026`, sub-02 (a second team member, not sub-01; the same person as sub-03), runs 1–5, design `balanced` with 12 cued rests, seed 187996. |
| Order | Over the five runs' scored events, a cued rest precedes 60.2 % of the rest class and 56.3 % of the taps (3.9 pp apart); a thumb precedes 10.3 % of the thumbs and 10.3 % of the other taps. The seed came closest of 200 000 per number of cued rests from 10 to 18. A late rest always follows a cued rest, so the balance holds over the rest class as a whole, not within its two parts; the matched control is the test within them. |
| Rest | The cued rest (`still`) plus the late rest, the last 10 s of each rest that directly follows a cued rest, as in the predictable record. The program schedules every rest, so a live session knows when a late rest starts. A check stops the run unless each run has 12 cued rests, 12 late rests and 18 taps. |
| Labels | Rest vs tap (L1, chance 0.50) decides the outcome and is the scheme the paper reports. L2b, L3b and L3 run as well and stay in this record only. Balanced accuracy throughout. |
| Analysis | Exactly the predictable record's: the same tool, configuration (`047b7c4010`, logistic regression with balanced class weights), split (leave one run out, not in time order), trial rule (each run's first trial left out), scoring (every window, t = −5 to 10 s), quantities, bootstrap, permutations, sign flips and Holm families. See [its plan](own-recording-predictable.md#plan). Expected: **118 rests (58 cued, 60 late) and 87 taps** (29 thumb, 30 index–middle, 28 ring–little); the late rests of runs 1 and 3, whose first trial is a cued rest, count. |
| Matched control | As in the predictable record: the cued rests and the taps whose previous cued trial is a tap, late rests and trials after a cued rest left out. Here cued rests also follow cued rests, and those are left out too. Reported in this record only, descriptively. |
| Bad pairs | Each run's count under the good-signal subgroup's rule, as `\balBadPairsMin` and `\balBadPairsMax`; descriptive, no exclusion. |
| Failed runs | A run that fails during the session is recorded again with the same run number, as the protocol says. A run that can't be recorded again is left out with `--runs`; the record and the paper say which run is missing and give the trial counts. |
| Run | Once, from a clean worktree at a commit that holds this plan. Nothing is written into the data folder before that run: until then the paper's balanced-order numbers are marked stand-ins, made from the predictable record by `make_figures`. |

### The decision rule

Fixed before the recording. It reads rest vs tap's rise, the mean over 1–10 s minus the level
before onset, test (c): the per-trial sign flip, Holm-corrected over L1, L2b, L3b and L3.

| Outcome | Rule | What the paper says |
|---|---|---|
| **A** | L1's rise has Holm p < 0.05 **and** its bootstrap 95 % CI lies above 0 | With the order balanced, rest vs tap rises above its level before onset in this subject. The rise with its CI and Holm p; the peak and its time, against the fixed cycle's 5 s. |
| **B** | Otherwise | Rest vs tap doesn't rise above its level before onset in this subject. The cued rest evokes about half a tap's response (an exploratory GLM on the predictable-order recording, stated in the limitations), which narrows the contrast. |

- The rise alone decides. No other quantity, scheme or curve changes the outcome.
- Both versions report the level before onset with its p, test (b), and don't assert that it is
  "at chance".
- The finger schemes stay in this record. The paper doesn't report them for this recording.
- `make_figures` applies the same rule to `comparisons.csv` (configuration chosen, curve L1,
  quantity rise: `p_holm` < 0.05 and `ci_low` > 0) and writes `\balOutcome`; the paper's build
  takes A or B from it.

## Results

Each run had 12 cued rests, 12 late rests and 18 taps before the trial rule. After it the pooled
curves hold 118 rests (58 cued, 60 late) and 87 taps (29 thumb, 30 index–middle, 28 ring–little),
as expected; the matched control holds 47 cued rests and 38 taps after a tap. The tables are the
tool's output; the paper's numbers are in `numbers.tex`. CIs come from the bootstrap over trials;
p for (a) and (b) from the within-run permutation, for (c) from the sign flip, each with 10 000
draws.

Each held-out run is scored by the configuration the RQ4 sweep chose for it, nested (pool
`overall` of `rq4-sweep/own-balanced/nested-choices.csv`); L2b, L3b and L3 use the same
configuration rebuilt on their classes. L1's predictions equal the sweep's
`nested-trials.csv` trial for trial (a check in the tool).

| Held-out run | Model | Configuration |
|---:|---|---|
| 1 | svm | `678e42b5c8` |
| 2 | xgboost | `568c9ad38e` |
| 3 | xgboost | `568c9ad38e` |
| 4 | logistic | `c1341ca48d` |
| 5 | lda | `78918c7f4e` |

Value (95 % CI):

| Curve | Chance | Before onset (−5 to −1 s) | t = 0 s | Mean over 1–10 s | Rise | t = 3 s | t = 6 s | Peak (time) |
|---|---:|---|---|---|---|---|---|---|
| L1 | 0.500 | 0.502 (0.470 to 0.535) | 0.504 (0.450 to 0.560) | 0.700 (0.673 to 0.727) | +0.198 (+0.159 to +0.236) | 0.467 (0.421 to 0.514) | 0.804 (0.748 to 0.857) | 0.887 (0.844 to 0.928) (8 s) |
| L1 matched | 0.500 | 0.516 (0.480 to 0.556) | 0.528 (0.451 to 0.610) | 0.710 (0.667 to 0.752) | +0.194 (+0.137 to +0.248) | 0.504 (0.428 to 0.581) | 0.770 (0.677 to 0.854) | 0.902 (0.838 to 0.957) (10 s) |
| L2b | 0.500 | 0.538 (0.447 to 0.634) | 0.543 (0.448 to 0.647) | 0.589 (0.504 to 0.672) | +0.051 (−0.022 to +0.125) | 0.560 (0.457 to 0.664) | 0.621 (0.517 to 0.724) | 0.621 (0.517 to 0.724) (6 s) |
| L3b | 0.333 | 0.345 (0.262 to 0.429) | 0.368 (0.265 to 0.470) | 0.426 (0.353 to 0.497) | +0.081 (−0.000 to +0.163) | 0.380 (0.277 to 0.484) | 0.482 (0.379 to 0.585) | 0.482 (0.379 to 0.585) (6 s) |
| L3 | 0.250 | 0.251 (0.225 to 0.281) | 0.251 (0.206 to 0.301) | 0.367 (0.325 to 0.409) | +0.115 (+0.070 to +0.161) | 0.234 (0.199 to 0.273) | 0.432 (0.358 to 0.510) | 0.494 (0.418 to 0.574) (10 s) |
| L3 matched | 0.250 | 0.247 (0.219 to 0.278) | 0.251 (0.197 to 0.321) | 0.400 (0.335 to 0.466) | +0.153 (+0.085 to +0.224) | 0.284 (0.218 to 0.362) | 0.472 (0.355 to 0.590) | 0.524 (0.402 to 0.646) (9 s) |

Tests. Holm over L1, L2b, L3b and L3 within each of (a), (b) and (c); the matched curves
uncorrected:

| Curve | (a) mean over 1–10 s vs chance | (b) before onset vs chance | (c) rise vs 0 |
|---|---|---|---|
| L1 | p = 0.0001, Holm 0.0004 | p = 0.90, Holm 1 | p = 0.0001, Holm 0.0004 |
| L1 matched | p = 0.0001 | p = 0.47 | p = 0.0002 |
| L2b | p = 0.021, Holm 0.021 | p = 0.37, Holm 1 | p = 0.20, Holm 0.20 |
| L3b | p = 0.0065, Holm 0.013 | p = 0.78, Holm 1 | p = 0.059, Holm 0.12 |
| L3 | p = 0.0001, Holm 0.0004 | p = 0.94, Holm 1 | p = 0.0001, Holm 0.0004 |
| L3 matched | p = 0.0001 | p = 0.87 | p = 0.0005 |

The curve, balanced accuracy:

| Curve | −5 s | −3 s | −1 s | 0 s | 1 s | 3 s | 5 s | 7 s | 10 s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| L1 | 0.511 | 0.471 | 0.517 | 0.504 | 0.516 | 0.467 | 0.693 | 0.857 | 0.882 |
| L1 matched | 0.505 | 0.497 | 0.550 | 0.528 | 0.541 | 0.504 | 0.683 | 0.817 | 0.902 |
| L2b | 0.552 | 0.534 | 0.534 | 0.543 | 0.552 | 0.560 | 0.612 | 0.603 | 0.612 |
| L3b | 0.299 | 0.322 | 0.368 | 0.368 | 0.413 | 0.380 | 0.449 | 0.436 | 0.481 |
| L3 | 0.279 | 0.238 | 0.251 | 0.251 | 0.262 | 0.234 | 0.358 | 0.444 | 0.494 |
| L3 matched | 0.286 | 0.252 | 0.213 | 0.251 | 0.268 | 0.284 | 0.408 | 0.462 | 0.517 |

L1 by group, the share of trials predicted right (all and matched: balanced accuracy):

| Group | Trials | −3 s | 0 s | 3 s | 6 s | 9 s |
|---|---:|---:|---:|---:|---:|---:|
| Cued rest after a tap | 47 | 0.91 | 0.87 | 0.85 | 0.72 | 0.85 |
| Cued rest after a cued rest | 11 | 0.73 | 0.82 | 0.91 | 0.82 | 0.73 |
| Late rest | 60 | 0.80 | 0.77 | 0.80 | 0.82 | 0.80 |
| Tap after a tap | 38 | 0.08 | 0.18 | 0.16 | 0.82 | 0.95 |
| Tap after a cued rest | 49 | 0.12 | 0.20 | 0.06 | 0.84 | 0.94 |
| All | 205 | 0.47 | 0.50 | 0.47 | 0.80 | 0.88 |
| Matched | 85 | 0.50 | 0.53 | 0.50 | 0.77 | 0.90 |

Permutation threshold for the mean over 1–10 s: L1 0.531, L1 matched 0.557, L2b 0.563, L3b 0.389,
L3 0.278, L3 matched 0.305. L3's recall over 1–10 s: rest 0.748, thumb 0.276, index–middle
0.213, ring–little 0.229. Bad pairs per run, by the good-signal subgroup's rule: 0, 1, 0, 1, 0.

**Reading.**

- **Outcome A.** L1's rise is +0.198 (CI +0.159 to +0.236), Holm p = 0.0004, so by the rule rest
  vs tap rises above its level before onset in this subject. It peaks at 0.887 at 8 s; the fixed
  cycle of the open-access dataset peaks at 4 s.
- **Before onset L1 is at 0.502** (Holm p = 1), where the fixed order of the same subject is at
  0.050 ([fixed-order record](own-recording-fixed-order.md)).
- **The rise is late.** L1 stays near chance up to 3 s (0.467) and reaches 0.693 at 5 s, 0.857 at
  7 s. Up to 3 s the model calls almost every window rest: taps are right 0.06–0.20 of the time,
  rests 0.77–0.91.
- **The matched control rises alike** (+0.194, uncorrected p = 0.0002), from 0.516 before onset.
- **Finger schemes.** L2b (0.589, Holm p = 0.021) and L3b (0.426, Holm p = 0.013) are above chance
  over 1–10 s, but neither rise passes Holm (0.20, 0.12). L3's rise passes (Holm p = 0.0004), and
  its margin above chance is mostly rest's (recall 0.748).

## Deviations

- **Rerun with the new RQ4 sweep's choices** (25 November 2026). The plan named the first sweep's
  `047b7c4010` (logistic regression with balanced class weights) for every run, as the first run
  on 24 November (`a6e0cd2`, outcome B) used. After the sweep was redone
  ([sweep plan](../sweep-plan.md)), each held-out run is scored by the configuration the sweep
  chose for it by nested leave one run out on this recording (`rq4-sweep/own-balanced`), so the
  five folds use four models (SVM, XGBoost twice, logistic regression, LDA), every one
  class-balanced in the new grid. L2b, L3b and L3 use each fold's L1 configuration rebuilt on
  their classes. Training follows the configuration's training windows, as in the sweep. The
  rest class, trial rule, scoring, statistics and decision rule are unchanged.
- The subject is a second team member, not the predictable-order recording's subject, as decided
  on 24 November before the recording. The plan's "the same person as sub-01" was corrected in
  `a6e0cd2`, before the run.
- Run 2 was recorded again (13:53) after the device switched off during its first attempt; that
  attempt and two aborted run-1 attempts are in `sourcedata/failed-runs/`. All five runs are
  complete, so no `--runs`.

## Limits

- One subject, not the predictable record's; claims are scoped to this subject.
- Leave one run out isn't in time order.
- The configuration differs between folds, so the pooled curve mixes four models; each run's
  configuration was chosen without that run.
- The cued rest isn't a null condition (it evokes about half a tap's HbR response in the
  predictable-order recording), so rest vs tap is a harder contrast than a true rest would give.
- The preceding trial is balanced to within 3.9 pp over the rest class, not exactly.
