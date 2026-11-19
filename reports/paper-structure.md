# Paper plan: what and when can a causal fNIRS pipeline decode?

An **evaluation paper**, not a "new classifier" paper. The contribution is a causal pipeline whose
offline replay equals live processing, used as an instrument to measure **what is left of an fNIRS
motor-decoding score once the evaluation's shortcuts are removed, and when it appears**: what can be
decoded from finger tapping, how early, and how much of a score comes from offline evaluation and
trial order instead of the response. 5 pages plus references, IEEE two-column: about 3,500 words
of prose next to three figures and two tables, and only references the text cites.

This is a bachelor project that leads to a conference paper. Every step below feeds a figure, a
table or a sentence of the paper. Everything else is under [if time allows](#if-time-allows).

| Kept in | What |
|---|---|
| This file | The plan: research questions, decisions, datasets, label schemes, order of work |
| [report.tex](report.tex) | The paper: every paragraph with a plan box (why, contents, evidence, flow, length). Prose goes under each box; `\planfalse` hides the boxes. |
| [evidence-map.md](evidence-map.md) | Every paper element, the evidence behind it and its status; the literature and gap claims. Update after every experiment. |
| [sweep-plan.md](sweep-plan.md) | The sweep (RQ4): what it searches, the selection rule and the data it chooses on |
| [own-recording-protocol.md](own-recording-protocol.md) | The recording of 18 November 2026 |
| [experiments/](experiments/README.md) | One record per paper experiment, with its committed plan and data |
| [references.bib](references.bib) | The bibliography the paper cites |

Each fact lives in one of these files, and the others link to it.

## Research questions

| | Question | Data | Steps | Shown in |
|---|---|---|---|---|
| RQ1 | **What** is decodable: at which label granularity does the rise above the level before onset stop? | Both datasets | 3, 5 | F2 |
| RQ2 | **When**: how soon after onset does each label rise, and when does it peak? Does a shorter pipeline delay make it rise sooner? | Both datasets | 0, 2, 3, 5 | F2 |
| RQ3 | **What does offline evaluation add?** Four shortcuts, each against causal replay: zero-phase filtering, random k-fold, scoring the chosen configuration on the data that chose it, and trial order. | finger-tapping-2025; trial order on both | 2b, 3, 4, 5 | T2, F2 |
| RQ4 | **Which preprocessing, feature and model choices matter**, for accuracy and for delay? | finger-tapping-2025, checked on the own recording | 1, 2, 5 | F3 |

- **RQ1 and RQ2 share one figure** and one contribution: accuracy against time since onset, one
  panel per label scheme.
- **The reading rule: every curve is read as its rise above its own level before onset, not
  above chance.** Before onset no response to the current trial exists, so the level there is
  what the trial order gives. Every curve runs from −5 s, and the level differs per dataset:
  - finger-tapping-2025, rest vs tap: **below** chance (0.25 for the 22 at −5 s, 0.11 for the six).
    Rest and tapping alternate on a fixed cycle, so the model reads the previous block.
  - finger-tapping-2025, finger schemes: one finger order in every run, so the previous finger
    predicts the current one. Expected above chance before onset, but by the planned measure
    (−5 to −1 s) they aren't; L2b climbs to 0.595 at t = 0 instead, from windows that end before
    onset, and doesn't rise after it. No finger scheme rises above its level before onset (step 3,
    [finger schemes](experiments/finger-schemes-fixed-order.md), R5). So the value at t = 0 is
    reported next to the level before onset from here on.
  - Own recording: no condition follows itself (`max_in_a_row=1`). Still is one condition and the
    fingers are five, so every still follows a tap, and rest vs tap scores 0.61–0.66 before onset
    ([order confound](experiments/order-confound-own-recording.md), R9). The same rule means a
    thumb never follows a thumb, so the finger schemes aren't free of it either. For the schemes
    with a rest class (L1, L3), the **matched control** is drawn as well: still against tap after
    a tap, the two groups with the same previous trial.
- **Trial order is one of RQ3's four shortcuts.** F2's level before onset measures it; T2 holds
  the other three.
- **RQ2 is answered by the time to peak on finger-tapping-2025, not by an onset** (step 0,
  [early rise](experiments/early-rise-rest-vs-tap.md), R12). Rest vs tap's rise at t = 1 s is the
  previous block's response at its phase in the fixed 20 s cycle. The curve climbs steadily from
  before onset, with no kink at t = 0, and neither the model's output nor HbO/HbR leaves its
  pre-onset trend within 3 s. So "the first t above the level before onset" picks up that climb
  (−2 s), not a response. There the level before onset is a ramp, not a flat line. The time to
  peak is 5 s for the 22 (chosen and default) and 5–7 s for the six. On the own recording's
  matched curve, whose rests are jittered, there is no onset under the chosen configuration
  (step 5), and rest vs tap peaks at 8 s.
- **Pipeline delay isn't the bottleneck** (R10). The sweep's choice has 2.7 s less nominal delay
  than the default, but its curve doesn't rise sooner. On the own recording t = 1–4 s is at chance
  under every configuration. The response sets the floor. One sentence in Results, not a figure.
- **The models are part of RQ4.** The sweep compares them; no other experiment does.
- **The pipeline itself** (replay equals live) is the method, not a question. The paper presents
  the program in Section II.B (P8a in [report.tex](report.tex)):
  - live input from Aurora over LSL, and the app's triggers sent to Aurora and the app;
  - replay through the same session code;
  - the guarantees behind replay = live;
  - the repository link. The repository is private now, so it needs to be public, with a tagged
    release, before submission;
  - F4: a system overview diagram showing Aurora, the trigger input, the program, the
    classifier's output and the BCI, with each pipeline stage's delay written on it (the former
    F1). A placeholder; the diagram is made later.
- **The instrument check (step 6) needs no new recording.** The app doesn't save live
  predictions ([formats](../docs/program/formats.md)), so the own recording's sessions can't be
  compared with their live output. Instead a captured run is played through LSL by
  `fnirs_streaming.replay_stream`, which stands in for Aurora, into the app's live path, and its
  predictions are compared with a headless replay of the same run.

The steps are in the [order of work](#order-of-work); F and T are rows of the
[evidence map](evidence-map.md#figures-and-tables).

## Decisions

| Question | Decision | Why |
|---|---|---|
| Datasets | finger-tapping-2025 and the own recording. Sport2 is [on hold](#on-hold-sport2). No transfer between datasets or subjects. **No more own recordings**: the own recording is the five runs of 18 November 2026. | Sport2's marker timing is unresolved. Transfer is a different paper. |
| Configuration | **One for all subjects, chosen by the sweep on rest vs tap**, then used unchanged for every label scheme, for the RQ3 regimes and on the own recording. The rule is in the [sweep plan](sweep-plan.md#data-policy-choices-never-see-the-reported-test). | Tuning on finger-tapping-2025's finger labels would select for the predecessor shortcut, and one subject is too little to tune on. |
| Reported subjects | **All 22 subjects with two runs are the primary result.** The six with good signal are reported next to them as a subgroup. Their rule was fixed in advance: at most 2 pairs flagged bad (SCI < 0.6 or CV > 15 % over the baseline) in run 1 and in run 2. | With n = 6 a paired Wilcoxon test can't go below p = 0.031, so it can't survive Holm with two comparisons. The six still answer a real question: what a subject with good signal can expect. |
| Label schemes | **Four are reported, from coarse to fine: L1, L2b, L3b and L3** ([label schemes](#label-schemes)). Each panel has its own chance level (50, 50, 33 and 25 %). | They step from rest vs tap to the four commands a BCI could use. L2b and L3b keep rest out, so their score can't come from rest; L3 is the command set with rest, read next to L3b to see what rest adds. |
| Fixed finger order | finger-tapping-2025's finger scores (L2b, L3b, L3) are reported as an **order-confounded upper bound**, labelled "fixed order", with their level before onset, never as the RQ1 answer. The finger answer comes from the own recording, and the paper states that it rests on one subject. | Every run of every subject has the same order (67 of 67 runs), so the previous finger predicts the current one, in a held-out run as much as in training. Khan 2021 used this dataset, so the measurement bears on its finger accuracy. |
| Models | Eight, compared in the sweep only. F2 and T2 use the model the sweep chooses. | In every comparison so far, subjects differ more than models do. |
| RQ3 regimes | The chosen configuration under zero-phase filtering, under random k-fold, and under both together (what a typical offline study does, the figure to set against Khan 2021), **not retuned**. The selection row compares the chosen configuration's development objective with its test objective, each minus the default's, on the 16 development subjects. Trial order is read from F2. | It changes one thing at a time and needs no further sweep. The paper calls the result a lower bound on the inflation. |
| Time axis | Curves run from −5 to 10 s around onset. Single numbers are the mean over t = 1–10 s (the sweep's objective), the values at 3 and 6 s, and the peak with its time. Next to a literature number from whole-trial windows, the value at 5–7 s is given, since the mean over 1–10 s includes seconds in which nothing can be decoded yet. The app predicts and scores only during trials; the part before onset is computed offline, on every window ([decision](../docs/program/decisions.md#predictions-only-during-trials-2026-11-17)). | On finger-tapping-2025, t = 10 s is the next onset, where every model is at chance. |
| Statistics | finger-tapping-2025: subjects as n, the mean with its t-based 95 % CI, paired Wilcoxon tests, Holm within each family. Own recording: one subject, so its intervals and tests come from its test trials (bootstrap over trials, permutation of labels), and the paper states per scheme the smallest accuracy that differs from chance. | A subject's own score rests on about 30 trials, 3 per finger, so finger schemes on finger-tapping-2025 are read at group level only. |
| Own-recording split | **Leave one run out**: each of the 5 runs is held out once and scored by a model trained on the other 4, so every trial is tested once: 90 taps (30 thumb, 30 index–middle, 30 ring–little) and 90 rests. The split isn't in time order, and the paper says so. | The last run alone holds 6 thumb and 6 index–middle trials, which can't answer anything. Each run is a separate recording, so a later run may train a model for an earlier one offline. |
| Figures | F1 (the pipeline strip) is merged into F4: each stage's delay is written on the system diagram. The own recording's group table stays in its record; the paper gives it one sentence and the matched line in F2. | 5 pages hold three figures and two tables at most. |
| Side experiments | Timestral and MtReNIRS run [if time allows](#if-time-allows). They enter the paper only with good results. | |

## Datasets

| | finger-tapping-2025 | Own recording |
|---|---|---|
| Subjects | 24 (S25 excluded). 22 have two runs (the test), 16 have three (development), 6 pass the good-signal rule. | 1, one of the authors (`eps-finger-tapping-2026`; `failed-attempt-own` isn't used in the paper) |
| Device | NIRScout, 3.91 Hz, 48 pairs | NIRSport2 in Aurora's 16 × 16 configuration, 5.09 Hz (half of the 10.17 Hz of a smaller montage), 48 pairs: the same channels and motor montage as finger-tapping-2025 |
| Protocol | 10 s tapping and 10 s rest in turn; thumb, index, middle, ring, little, three times; the same in every run | 10 s trials in random order, with cued rest trials (`still`) and rests of 12–20 s; no condition twice in a row, so never two stills in a row and every still after a tap. All runs used seed 1, and runs 1 and 2 were both started as "run 1", so they share one order (M9) |
| Amount | 15 tap and 16 rest trials per run | 5 runs on 18 November 2026, final. Per run: 18 taps (6 thumb, 3 of each other finger) and 9 stills, plus 9 late rests (below), so 18 against 18 |
| What it can test | Rest vs tap on 22 subjects; finger schemes only as an upper bound | All four schemes with a varied order, in one subject; the instrument check, by playing a captured run through LSL |
| Details | [Dataset notes](../docs/development/datasets/finger-tapping-2025.md) | [Protocol](own-recording-protocol.md) |

## Label schemes

The names are the tools'.

| Scheme | Classes | Trials used | Chance | In the paper |
|---|---|---|---|---|
| L1 | rest vs tap | all | 50 % | F2, T2, F3 |
| L2b | thumb vs another finger | tap trials | 50 % | F2 |
| L3b | thumb vs index–middle vs ring–little | tap trials | 33 % | F2 |
| L3 | rest vs thumb vs index–middle vs ring–little | all | 25 % | F2 |
| L2, L4 | rest / thumb / other; index–middle vs ring–little | | 33 %, 50 % | Not reported |

- **The prediction** (Ejaz 2015, L11): thumb vs other survives; the split of the other fingers
  doesn't, so L3b's errors lie between index–middle and ring–little.
- **L3 against L3b.** Rest can carry L3's whole margin. L3 is read next to L1 and L3b, and its
  per-class recall says whether rest carries it.
- **Class balance.** Per run on finger-tapping-2025: L2b has 3 thumb trials against 12 others; L3
  has 16 rests against 3, 6 and 6. On the own recording: 18 rests, 6 thumb, 6 index–middle and 6
  ring–little. So every score is a balanced accuracy and the models use class weights.
- **L3b** was added to `tools/datasets/finger_tapping.py` in step 3.
- **Rest on the own recording** is the cued rest (`still`) plus a **late rest**: the last 10 s of
  each rest that follows a still, added offline (`with_late_rests` in
  `tools/training/train_eps_finger_tapping_2026.py`). That gives 18 rests against 18 taps per run. The
  other rests between trials follow a tap, so they aren't a class. A live session has no late-rest
  marker, so the late rest exists only in offline scoring, and the paper says so.

## Order of work

Steps 0–4 and 7 are done ([RQ4 sweep](experiments/rq4-sweep-finger-tapping.md),
[early rise](experiments/early-rise-rest-vs-tap.md),
[offline regimes](experiments/offline-regimes-rest-vs-tap.md),
[finger schemes](experiments/finger-schemes-fixed-order.md),
[own-recording schemes](experiments/own-recording-schemes.md)), and step 6
([live-path check](../docs/development/experiments/live-path-check.md)). All steps are done.

**What the steps found, in one line each** (details in the [evidence map](evidence-map.md)):
information stops after rest vs tap on both datasets (C2); random k-fold adds 22 pp, zero-phase
filtering moves the curve 1 s earlier, selection a few uncertain points, trial order a shortcut in
both designs (C3); the sweep's choice doesn't beat the default on either dataset (C4, R8).

| # | Step | Data | Feeds | Needs building |
|---|---|---|---|---|
| 0 | Check the jump from t = 0 to 1 s in rest vs tap: the previous block's decay (R4), or the scoring's switch at onset | Step 2's test split | How RQ2's onset is read (P14), R12 | Done: the previous block's phase; no scoring artefact |
| 1 | Sweep, development stage; commit the chosen configuration | Runs 1 and 3 of 16 subjects, L1 | F3 | Done |
| 2 | Sweep, test stage, run once | Run 1 → 2 of 22 subjects, L1 | F2 (rest vs tap), F3, the model comparison, the good-signal subgroup | Done |
| 2b | Selection optimism: the chosen configuration's development objective against its test objective, each minus the default's | Steps 1 and 2's files, the 16 development subjects | T2's selection row, R11 | Done: optimism +2.5 pp, CI across 0 |
| 3 | The chosen configuration on L2b, L3b and L3, from −5 s | Run 1 → 2 of 22 subjects | F2 (finger panels, "fixed order"), R5 | Done: no finger scheme rises above its level before onset |
| 4 | The chosen configuration under zero-phase filtering and under random k-fold | Run 1 → 2 of 22 subjects, L1 | T2 | Done: k-fold +22.2 pp, both +23.0 pp, zero-phase +0.7 pp |
| 5 | The chosen and the default configuration on the own recording, L1, L2b, L3b and L3, from −5 s, leaving one run out; rest = still + late rest; the matched groups for L1 and L3 | The 5 runs | F2 (own recording), R6, R8, R9 (rerun with the paper's rest class) | Done: only L1 rises, not under the matched control; C ties D |
| 6 | The instrument check: play a captured run through LSL into the app's live path and compare its predictions with a headless replay; latency per sample | One run of the own recording | P15, C1 | Done: live = replay of its capture, 266 of 266; median 26 ms per sample |
| 7 | The signal-quality comparison (R2) as a line of `paper_numbers` | Step 2's `selected.csv` | P20 | Done: +14.3 pp (p = 0.021) under the choice, +10.4 pp (p = 0.020) under the default |

- **Steps 1 and 2** are the [sweep plan](sweep-plan.md). The launcher refuses the test stage until
  the development record is committed.
- **Step 5 checks the sweep's choice.** finger-tapping-2025 alternates rest and tapping on a fixed
  20 s cycle, so a configuration can score there by tracking the cycle. The own recording's rests
  are jittered. Its rest vs tap is order-confounded too (R9), so the check is read on the matched
  control as well. If the chosen configuration beats the default there, the choice holds.
- **Each experiment gets a record** in [experiments/](experiments/README.md), and its rows in the
  [evidence map](evidence-map.md) are updated after it runs.
- **If the pages run out**, cut in this order: F3's model panel to a sentence (done after the
  Introduction and Discussion were written, 2026-11-19), then T1's dataset block to text.

## If time allows

None of these is needed for the paper.

- **Timestral and MtReNIRS** ([plans](../docs/development/plans/)), with the resting-state blocks
  as unlabelled data.
- **A sweep on the own recording** per label scheme: develop on runs 1 → 2.
- **More controls**: rest windows that start later, a global or PCA component fitted on rest, a
  predecessor-only null.
- **Learning curves** on the own recording: accuracy against calibration trials.
- **The GLM of the order-confound record as a tool** (a tap after a long rest gives about 1.2× the
  HbR response). Without it the paper states the overlap qualitatively.
- **L2**, and a hierarchical classifier against a flat one for L3.

## Future work (named in the paper, not done)

These need recordings, and no more are made.

- **A fixed-order run against random runs in the same subject**: what the order adds, measured
  directly.
- **More subjects with a varied order** whose design balances what comes before each class (allow
  still after still, or count the taps as one condition when balancing pairs).
- **Longer trials or rests**, so the response has time to rise and fade within a trial.
- **A dynamic stopping rule.** No fNIRS study was found (G4).

## On hold: Sport2

Sport2 (20 subjects, NIRSport2, five rotated rounds in one run) is out of the plan. Its markers
are the protocol's whole seconds, not recorded triggers, and its authors haven't replied. A timing
check suggests the markers are about 2.3 s late in every subject, but it can't rule out an error
of a whole 20 s cycle for three of them. The check, what would bring Sport2 back and what it would
add are in the [sanity run](../docs/development/experiments/sanity-run.md#sport2-on-hold).
