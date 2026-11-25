# Rest vs tap on the fixed-order recording

_The pattern reproduces. In the balanced-order recording's subject and session, with each held-out
run scored by the sweep's nested choice for it, the fixed order puts rest vs tap at 0.050 before
onset (95 % CI 0.025–0.079, chance 0.50, Holm p = 0.0004) and 0.317 at onset, then 0.898 over
1–10 s, peaking at 0.975 at 8 s: a rise of +0.848 (+0.808 to +0.884). The model reads the
previous block, whose label is always the other class. 0 bad pairs in every run._

_Plan note: the recording was made on Tuesday 24 November 2026, after the balanced-order runs.
This plan is committed before any of its files exist or are opened. Changed on 24 November, after
the recording and before the record ran: four runs were recorded on purpose, so the record uses
runs 1–4 (four folds, 60 rests and 60 taps); sub-03 is the second subject, the same person as
sub-02 and not sub-01._

- **Status:** done (rerun 25 November 2026 with the new sweep's nested choices; first run
  24 November 2026 at `a6e0cd2` with `047b7c4010`)
- **RQ:** RQ2 (trial order and timing)
- **Paper elements:** Fig. 3b, Table I, Table II, R19, M11; P9 and P15
- **Plan committed:** `d00819a`; the tool in `a6686cb`, its nested choices in `4a9ea6b`
- **Run:** 25 November 2026 at `22dc947`, from a clean worktree (`"dirty": false`); about 100 s
- **Command:** `PYTHONUTF8=1 uv run python -m tools.experiments.own_recording_schemes --subject 03 --prefix fix --fixed-order --runs 1 2 3 4 --nested own-fixed --out reports/experiments/data/own-recording-fixed-order`
- **Data:** `reports/experiments/data/own-recording-fixed-order/`

The open-access dataset's design, recorded in the own subject. On the open-access dataset (22
subjects, a NIRScout), rest and tapping alternate in 10 s blocks in a fixed finger order, and
rest vs tap is at 0.286 before onset and 0.512 at onset, peaking at 0.812 at 4 s ([offline
regimes](offline-regimes-rest-vs-tap.md)). Before onset the window can only hold the previous
block, so that pattern comes from the design. This recording checks it in one person: the subject
of the [balanced-order](own-recording-balanced.md) recording, in its session, with the same cap, NIRSport2, pipeline and
configuration. Protocol: [own-recording-protocol-fixed.md](../own-recording-protocol-fixed.md).

## Plan

| | |
|---|---|
| Data | `data/bids/eps-finger-tapping-2026`, sub-03 (the same person as sub-02, a second team member; not sub-01), runs 1–4, design `fixed order`, recorded right after sub-02's five runs with the cap left on. Four runs were recorded on purpose; the tool's default is runs 1–3, so the command names `--runs 1 2 3 4`. |
| Order and timing | Every run is the same: 20 s initial rest, a 10 s rest, then thumb, index, middle, ring and little three times, each 10 s tap followed by a 10 s rest, and a 20 s final rest. Every rest follows a tap, and every tap a rest. |
| Rest | The 10 s rest (marker 2), as in the open-access dataset. No late rest: the design has no cued rest. A check stops the run unless each run has 16 rests and 15 taps. |
| Tool | `own_recording_schemes --fixed-order` (`a6686cb`): rest is marker 2, there are no late rests and no matched control (no `groups.csv`, no `group` or `matched` column in `trials.csv`), and the trial check expects 16 rests and 15 taps per run. The predictable record reproduces byte for byte under the changed tool. |
| Labels | Rest vs tap (L1, chance 0.50) is the scheme the paper reports. L2b, L3b and L3 run as well and stay in this record only. Balanced accuracy throughout. |
| Analysis | Exactly the predictable record's otherwise: the same configuration (`047b7c4010`, logistic regression with balanced class weights), split (leave one run out, not in time order: four folds), trial rule, scoring (every window, t = −5 to 10 s), quantities, bootstrap, permutations, sign flips and Holm families. See [its plan](own-recording-predictable.md#plan). The baseline is the 20 s initial rest. The trial rule leaves out each run's first trial, the rest before the first thumb. Expected with four runs: **60 rests and 60 taps** (12 thumb, 24 index–middle, 24 ring–little). |
| Matched control | None. In a strict alternation every rest follows a tap and every tap a rest, so no two classes share their previous trial. |
| Bad pairs | Each run's count under the good-signal subgroup's rule, as `\fixBadPairsMin` and `\fixBadPairsMax`; descriptive, no exclusion. |
| Failed runs | As in the balanced record: a failed run is recorded again with the same run number; a run that can't be is left out with `--runs`, and the record and the paper say so. |
| Run | Once, from a clean worktree at a commit that holds this plan and the tool. Nothing is written into the data folder before that run. |

### The reading rule

Fixed before the recording. It reads rest vs tap's level before onset, the mean over t = −5 to
−1 s, test (b): the within-run label permutation, Holm-corrected over L1, L2b, L3b and L3.

| Outcome | Rule | What the paper says |
|---|---|---|
| **The pattern reproduces** | L1's level before onset is below 0.50 with Holm p < 0.05 | In the same subject and session as the balanced-order recording, the fixed order gives the open-access dataset's pattern before onset. The level before onset, the value at onset, the rise and the time to peak, beside the open-access and balanced-order values. |
| **It doesn't** | Otherwise | The fixed order's pattern before onset doesn't reproduce in this subject. The same four values are reported. If L1's mean over 1–10 s doesn't differ from chance (test (a), Holm p ≥ 0.05) either, the paper says the fixed-order runs carry too little signal to be read. |

- The level before onset alone decides. The value at onset, the rise and the time to peak are
  reported, not tested against the open-access values.
- The accuracy over 1–10 s isn't compared with the balanced-order recording's: the rest classes
  differ (an uncued rest here, the cued rest plus the late rest there), and the cued rest evokes
  about half a tap's response.

## Results

Each run had 16 rests and 15 taps before the trial rule. After it the pooled curves hold 60 rests
and 60 taps (12 thumb, 24 index–middle, 24 ring–little), as expected. CIs, p values and draws as
in the balanced record.

Each held-out run is scored by the configuration the RQ4 sweep chose for it, nested (pool
`overall` of `rq4-sweep/own-fixed/nested-choices.csv`); L2b, L3b and L3 use the same
configuration rebuilt on their classes. L1's predictions equal the sweep's `nested-trials.csv`
trial for trial (a check in the tool).

| Held-out run | Model | Configuration |
|---:|---|---|
| 1 | lda | `0072e3b0ca` |
| 2 | xgboost | `4e8d2dd2b9` |
| 3 | lda | `c360891eab` |
| 4 | xgboost | `7b1f4a62dd` |

Value (95 % CI):

| Curve | Chance | Before onset (−5 to −1 s) | t = 0 s | Mean over 1–10 s | Rise | t = 3 s | t = 6 s | Peak (time) |
|---|---:|---|---|---|---|---|---|---|
| L1 | 0.500 | 0.050 (0.025 to 0.079) | 0.317 (0.233 to 0.400) | 0.898 (0.873 to 0.922) | +0.848 (+0.808 to +0.884) | 0.942 (0.900 to 0.983) | 0.958 (0.917 to 0.992) | 0.975 (0.942 to 1.000) (8 s) |
| L2b | 0.500 | 0.510 (0.436 to 0.588) | 0.594 (0.479 to 0.729) | 0.559 (0.483 to 0.639) | +0.049 (−0.062 to +0.162) | 0.417 (0.365 to 0.469) | 0.594 (0.458 to 0.740) | 0.656 (0.510 to 0.802) (8 s) |
| L3b | 0.333 | 0.385 (0.302 to 0.472) | 0.403 (0.292 to 0.514) | 0.407 (0.319 to 0.500) | +0.022 (−0.082 to +0.128) | 0.444 (0.333 to 0.556) | 0.444 (0.319 to 0.569) | 0.444 (0.319 to 0.569) (6 s) |
| L3 | 0.250 | 0.031 (0.015 to 0.050) | 0.181 (0.110 to 0.260) | 0.515 (0.451 to 0.583) | +0.483 (+0.422 to +0.547) | 0.540 (0.454 to 0.629) | 0.535 (0.444 to 0.633) | 0.585 (0.490 to 0.683) (5 s) |

Tests, Holm over the four schemes:

| Curve | (a) mean over 1–10 s vs chance | (b) before onset vs chance | (c) rise vs 0 |
|---|---|---|---|
| L1 | p = 0.0001, Holm 0.0004 | p = 0.0001, Holm 0.0004 | p = 0.0001, Holm 0.0004 |
| L2b | p = 0.099, Holm 0.12 | p = 0.82, Holm 0.82 | p = 0.42, Holm 0.84 |
| L3b | p = 0.058, Holm 0.12 | p = 0.21, Holm 0.43 | p = 0.79, Holm 0.84 |
| L3 | p = 0.0001, Holm 0.0004 | p = 0.0001, Holm 0.0004 | p = 0.0001, Holm 0.0004 |

The curve, balanced accuracy:

| Curve | −5 s | −3 s | −1 s | 0 s | 1 s | 3 s | 5 s | 7 s | 10 s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| L1 | 0.034 | 0.042 | 0.092 | 0.317 | 0.717 | 0.942 | 0.967 | 0.958 | 0.700 |
| L2b | 0.465 | 0.476 | 0.604 | 0.594 | 0.562 | 0.417 | 0.562 | 0.604 | 0.625 |
| L3b | 0.367 | 0.396 | 0.472 | 0.403 | 0.375 | 0.444 | 0.403 | 0.431 | 0.347 |
| L3 | 0.021 | 0.029 | 0.071 | 0.181 | 0.390 | 0.540 | 0.585 | 0.552 | 0.398 |

Permutation threshold for the mean over 1–10 s: L1 0.565, L2b 0.559, L3b 0.397, L3 0.297. L3's
recall over 1–10 s: rest 0.908, thumb 0.233, index–middle 0.433, ring–little 0.483. Bad pairs per
run: 0, 0, 0, 0.

**Reading.**

- **The pattern reproduces, more strongly than in the open-access dataset.** L1 is 0.050 before
  onset (open access 0.286) and 0.317 at onset (0.512), so the model calls almost every window
  before onset by the previous block's class. It crosses chance between 0 and 1 s and peaks at
  0.975 at 8 s (open access 0.812 at 4 s).
- **Beside the balanced order** of the same subject and session: 0.050 against 0.502 before onset,
  0.898 against 0.700 over 1–10 s. The accuracies over 1–10 s aren't compared (the rest classes
  differ; see the reading rule).
- **L3 follows L1** (0.031 before onset), carried by rest (recall 0.908). No finger scheme passes
  Holm (L2b and L3b: Holm p ≥ 0.12 for each test).

## Deviations

- **Rerun with the new RQ4 sweep's choices** (25 November 2026). The plan named the first sweep's
  `047b7c4010` (logistic regression with balanced class weights) for every run, as the first run
  on 24 November (`a6e0cd2`) used. After the sweep was redone ([sweep plan](../sweep-plan.md)),
  each held-out run is scored by the configuration the sweep chose for it by nested leave one run
  out on this recording (`rq4-sweep/own-fixed`): LDA for runs 1 and 3, XGBoost for runs 2 and 4,
  each a different configuration and every one class-balanced in the new grid. L2b, L3b and L3
  use each fold's L1 configuration rebuilt on their classes. Training follows the configuration's
  training windows, as in the sweep. The rest class, trial rule, scoring, statistics and reading
  rule are unchanged.
- Four runs were recorded on purpose, not two or three; the plan was changed to runs 1–4 in
  `a6e0cd2`, after the recording and before the run.
- The subject is a second team member, not sub-01, as decided on 24 November before the recording.
- The first run on 24 November wrote `"dirty": true` once, because the balanced output folder was
  there untracked, and was run again with that folder moved out. The rerun of 25 November ran the
  three records together from a clean tree; each wrote `"dirty": false`.

## Limits

- One subject; claims are scoped to this subject.
- The fixed-order runs always come last, after about 80 min of the balanced order, so the two
  designs aren't counterbalanced for time in the session.
- Four runs, each with the same sequence; the finger schemes have 12 thumbs.
- Leave one run out isn't in time order.
- The configuration differs between folds, so the pooled curve mixes two models; each run's
  configuration was chosen without that run.
