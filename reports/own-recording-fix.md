# Fixing the own recording: a balanced trial order

Status 2026-11-20: **planned**. New recording on Tuesday 24 November, paper deadline Wednesday
25 November. The recording replaces `eps-finger-tapping-2026` sub-01 in the paper; it is recorded
as **sub-02** in the same dataset. Protocol and run orders:
[own-recording-protocol-fixed.md](own-recording-protocol-fixed.md). If anything goes wrong, the
current paper (commit `8e94386` and later) is submitted as it is.

## Why

The own recording exists to show what is decodable when the trial order can't help, since the
open-access dataset's fixed order lets a classifier read the previous block instead of the
response. The 18 November recording didn't fully achieve that.

- **Its rule made its own shortcut.** No condition could follow itself, and the cued rest is one
  condition against five fingers. So every cued rest followed a tap, while a tap followed a tap
  or a rest. The preceding trial predicted the label.
- **What that did to the result.** Rest vs tap rose from 52.3 % before onset to 63.0 % over
  1–10 s. Compared only with taps that also followed a tap, cued rests scored 58.9 % before onset
  and 58.8 % after: the whole gain came from the preceding trial. The level before onset sat near
  chance only because two order effects of opposite sign cancelled.
- **The late rest made it worse.** The rest class added the last 10 s of the rest after each cued
  rest. A late rest always follows a still, so it carries the order by construction.

The paper can say only that order still carries the gain in this subject. It can't say whether
the response is decodable once order is removed.

## The change

Only the trial order changes. The device, montage, rate, cue screen, 10 s trials, 12–20 s rests,
trial counts (18 taps and 9 stills per run) and five runs stay as on 18 November, so any
difference from the old recording can be credited to the order.

- **Repeats allowed.** The design `balanced` shuffles all 27 trials together and allows a
  condition twice in a row (never three times).
- **Balanced for the preceding trial.** Seed 43584 was chosen from 200 000 so that, over the five
  runs, the preceding trial carries almost no information about the label:

  | Scored trials | n | Preceded by a rest |
  |---|---|---|
  | Rest (cued) | 42 | 33.3 % |
  | Tap, all | 88 | 33.0 % |
  | Thumb | 30 | 36.7 % |
  | Index–middle | 28 | 25.0 % |
  | Ring–little | 30 | 36.7 % |

  Thumb vs other: 20.0 % of thumbs and 20.7 % of other taps follow a thumb. Over the 4 × 4 table of
  preceding against current group, χ² = 4.1 (9 df), and every group's mean position in its run is
  within 2.6 % of the middle, so drift can't stand in for a class. All 36 ordered pairs of
  conditions occur, so the app's balance check shows the session as balanced.
- **Rest is the cued rest only.** The late rest is dropped. That gives 42 rests against 88 taps,
  each run's first trial left out as before.

## The decision rule, fixed before recording

The analysis is the existing varied-order analysis (`tools/experiments/own_recording_schemes.py`),
run on sub-02 with the rest class above. Its tests stay as they are: (b) the level before onset
against chance, a permutation test; (c) the rise against 0, a per-trial sign-flip test; each
Holm-corrected over the four schemes.

| Outcome | Rule | What the paper says |
|---|---|---|
| Stop | Rest vs tap's level before onset differs from chance (Holm p < 0.05), fewer than 4 runs are usable, or the signal fails the quality rule | Something other than order is at work, or the data can't answer. Submit the current paper. |
| A | Rest vs tap's rise has Holm p < 0.05 and a 95 % CI above 0 | With the order effect removed, rest vs tap is decodable in this subject. |
| B | Otherwise | With the order effect removed, nothing is decodable in this subject. |

Finger schemes: the paper keeps "no finger-only scheme rises above its level before onset" unless
one has a rise with Holm p < 0.05. In that case it states that scheme's rise and nothing more.

## What to fix in the paper

Every number comes from the record's macros, so the numbers follow the data. The text below has to
be written in advance, in both versions where it says A/B.

**Names.** "The varied-order recording" becomes "the balanced-order recording" everywhere,
including the figure labels and Table I.

| Where | Change |
|---|---|
| Abstract | Second sentence: "…and on a single-subject recording whose order was balanced, so that the preceding trial does not predict the next." The varied-order sentence becomes the A or B sentence below. The sweep sentence leads with the result: "The configuration chosen from 1256 scores no higher than the default and rises no sooner, despite a shorter filter and window delay (3.9 against 6.6 s)." |
| Introduction, P5 | Second bullet: "one with a varied order" becomes "one with a balanced order". |
| Section II, P7 | Rewritten: one subject, the balanced order and why, the seed and the predecessor shares, rest as the cued rest only. The twin-run sentences go (each run now has its own order). The ethics sentence stays. |
| Table I | Second column for the new recording: trial order "Shuffled, repeats allowed, balanced for the preceding trial"; "Before each class": "A rest before about a third of every class"; trial counts per scheme 42 / 88, 30 / 58, 30 / 28 / 30 and 42 / 30 / 28 / 30; footnote without the late rest. |
| Section III, P11 | The matched-control sentence goes; the balanced order makes it unnecessary. |
| Results, P15 | The live-path check keeps its captured run of the earlier recording ("a captured run of an earlier recording"), or is rerun on a sub-02 run if time allows. |
| Results, P16, second paragraph | Rewritten for A or B (below). The matched-control and cancelling-effects sentences go. |
| Results, P18 | The check of the sweep on the own recording stays, with new macros. The matched-difference sentence goes. |
| Fig. 2 | The orange curves come from the new record; the matched line goes; labels say "balanced-order". Caption updated. |
| Discussion, P19 | "The rule that no condition follows itself made its own shortcut" goes. The sentence on what the model reads under k-fold drops "for rest vs tap on the varied-order recording". |
| Discussion, P20 | The exploratory back-to-back numbers (91–98 % and 66–70 %) came from the old recording and go. |
| Discussion, P21 | The one-subject limitation stays; the split is still not in time order. |
| Discussion, P22 | The conclusion takes the A or B sentence; future work keeps "more subjects in a balanced order". |
| Evidence map | R6, R8 and R9 are rewritten for the new record; T1 and F2 rows updated; L-rows unchanged. |

**The A and B sentences**, in the abstract and the conclusion:

- A: "On the balanced-order recording, the level before onset is at chance ([X] %, against 31.1 % on
  the fixed order), and rest vs tap rises to [Y] % over 1–10 s, peaking [Z] s after onset."
- B: "On the balanced-order recording, the level before onset is at chance ([X] %, against 31.1 % on
  the fixed order), and rest vs tap stays there after onset ([Y] %), so in this subject no response
  is decodable without the help of trial order."

**Results, P16 second paragraph**, in outline:

- A: the level before onset at chance; the rise with its CI and Holm p; the peak and its time,
  against 5 s on the fixed cycle; the finger schemes.
- B: the level before onset at chance; no rise (CI and p); the cued rest evokes about half a tap's
  response (Section V), so rest vs tap is harder here than on the open-access dataset; the finger
  schemes.

## What has to be ready, and when

| When | What |
|---|---|
| Fri 20 – Sat 21 | Design `balanced` in `stimulus.json` (done 2026-11-20). Rehearsal without the device: run 1 end to end into a capture under sub-02, with `fnirs_streaming.replay_stream` standing in for Aurora. |
| Sat 21 – Sun 22 | Analysis: `own_recording_schemes.py` takes the subject as a setting and drops the late rest for sub-02. Dry run on sub-01's data with the rest class as for sub-02, so Wednesday's run is one command. `make_figures.py` reads the new record and draws no matched line. |
| Sun 22 – Mon 23 | The text: everything in the table above, with A and B written out. A build of each branch, with sub-01's dry-run numbers standing in, to check that the paper fits 5 pages. |
| Tue 24 | Recording, then the dataset conversion and the quality check. |
| Wed 25 | The analysis, the figures, the branch the rule selects, a build, a read-through, submission. |

## Open points

- **Who is sub-02?** If it is the same person as sub-01, BIDS would normally use `sub-01` with a
  second session. The paper then still says "one subject, one of the authors". If it is someone
  else, the paper names neither but says the subject is not an author.
- **`participants.tsv`** needs a row for sub-02 (age), and the dataset's description of the runs.
