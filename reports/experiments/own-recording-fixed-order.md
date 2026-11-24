# Rest vs tap on the fixed-order recording

_Results pending: the recording is made on Tuesday 24 November 2026, after the balanced-order runs.
This plan is committed before any of its files exist or are opened. Changed on 24 November, after
the recording and before the record ran: four runs were recorded on purpose, so the record uses
runs 1–4 (four folds, 60 rests and 60 taps); sub-03 is the second subject, the same person as
sub-02 and not sub-01._

- **Status:** planned
- **RQ:** RQ2 (trial order and timing)
- **Paper elements:** Fig. 3b, Table I, Table II, R19, M11; P9 and P15
- **Plan committed:** `d00819a`; the tool in `a6686cb`
- **Run:** pending, after the recording
- **Command:** `PYTHONUTF8=1 uv run python -m tools.experiments.own_recording_schemes --subject 03 --prefix fix --fixed-order --runs 1 2 3 4 --out reports/experiments/data/own-recording-fixed-order`
- **Data:** `reports/experiments/data/own-recording-fixed-order/`

The open-access dataset's design, recorded in the own subject. On the open-access dataset (22
subjects, a NIRScout), rest and tapping alternate in 10 s blocks in a fixed finger order, and
rest vs tap is at 0.311 before onset and 0.492 at onset, peaking at 0.760 at 5 s ([offline
regimes](offline-regimes-rest-vs-tap.md)). Before onset the window can only hold the previous
block, so that pattern comes from the design. This recording checks it in one person: the subject
of the [predictable-order](own-recording-predictable.md) and [balanced-order](own-recording-balanced.md)
recordings, in the balanced-order session, with the same cap, NIRSport2, pipeline and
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

Pending.

## Deviations

Pending.

## Limits

- One subject; claims are scoped to this subject.
- The fixed-order runs always come last, after about 80 min of the balanced order, so the two
  designs aren't counterbalanced for time in the session.
- Four runs, each with the same sequence; the finger schemes have 12 thumbs.
- Leave one run out isn't in time order.
