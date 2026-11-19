# Paper plan: what and when can a causal fNIRS pipeline decode?

An **evaluation paper**, not a "new classifier" paper. The contribution is a causal pipeline whose
offline replay equals live processing, used as an instrument to measure what can be decoded from
finger tapping, how early, and how much of a score is produced by offline evaluation. 5 pages,
IEEE two-column.

This is a bachelor project that leads to a conference paper. Every step below feeds a figure, a
table or a sentence of the paper. Everything else is under [if time allows](#if-time-allows).

| Kept in | What |
|---|---|
| This file | The plan: research questions, decisions, datasets, label schemes, order of work |
| [report.tex](report.tex) | The paper: every paragraph with a plan box (why, contents, evidence, flow, length). Prose goes under each box; `\planfalse` hides the boxes. |
| [evidence-map.md](evidence-map.md) | Every paper element, the evidence behind it and its status; the literature and gap claims. Update after every experiment. |
| [sweep-plan.md](sweep-plan.md) | The sweep (RQ4): what it searches, the selection rule and the data it chooses on |
| [own-recording-protocol.md](own-recording-protocol.md) | The recording of 16–17 November 2026 |
| [experiments/](experiments/README.md) | One record per paper experiment, with its committed plan and data |
| [references.bib](references.bib) | The bibliography the paper cites |

Each fact lives in one of these files, and the others link to it.

## Research questions

| | Question | Data | Steps | Shown in |
|---|---|---|---|---|
| RQ1 | **What** is decodable: at which label granularity does information above chance stop? | Both datasets | 2, 3, 5 | F2 |
| RQ2 | **When**: how soon after onset is each label decodable? | Both datasets | 2, 3, 5 | F2 |
| RQ3 | **What does offline evaluation add?** The same pipeline with zero-phase filtering, and with random k-fold. | finger-tapping-2025 | 4 | T2 |
| RQ4 | **Which preprocessing, feature and model choices matter**, for accuracy and for delay? | finger-tapping-2025, checked on the own recording | 1, 2, 5 | F3 |

- **RQ1 and RQ2 share one figure** and one contribution: accuracy against time since onset, one
  panel per label scheme.
- **The controls are part of RQ1, not a question of their own.** On finger-tapping-2025, the curve
  is drawn from 5 s before onset: no response to the current trial can be there, so a finger score
  above chance before onset is the fixed order, measured. On the own recording, the random order,
  cued rest trials and jittered rests remove the confounds for the finger schemes, **but not for
  rest vs tap**. No still follows a still (`max_in_a_row=1`), so every still follows a tap, and the
  previous trial predicts the class. Rest vs tap scores 0.61–0.66 before onset on eps-finger-tapping-2026
  ([order confound](experiments/order-confound-own-recording.md), R9). So the own-recording panel
  of F2 is drawn from −5 s too, and its control is still against tap after a tap, the two groups
  with the same previous trial. The record's group table is a candidate for the paper: a small
  table next to F2, or one sentence in the discussion of evaluation pitfalls, beside R5.
- **The models are part of RQ4.** The sweep compares them; no other experiment does.
- **The pipeline itself** (replay equals live) is the method, not a question. Step 6 checks it on
  live runs. The paper presents the program in Section II.B (P8a in [report.tex](report.tex)):
  - live input from Aurora over LSL, and the app's triggers sent to Aurora and the app;
  - replay through the same session code;
  - the guarantees behind replay = live;
  - the repository link. The repository is private now, so it needs to be public, with a tagged
    release, before submission;
  - F4: a system overview diagram showing Aurora, the trigger input, the program, the
    classifier's output and the BCI (a placeholder; the diagram is made later).

The steps are in the [order of work](#order-of-work); F and T are rows of the
[evidence map](evidence-map.md#figures-and-tables).

## Decisions

| Question | Decision | Why |
|---|---|---|
| Datasets | finger-tapping-2025 and the own recording. Sport2 is [on hold](#on-hold-sport2). No transfer between datasets or subjects. | Sport2's marker timing is unresolved. Transfer is a different paper. |
| Configuration | **One for all subjects, chosen by the sweep on rest vs tap**, then used unchanged for every label scheme, for the RQ3 regimes and on the own recording. The rule is in the [sweep plan](sweep-plan.md#data-policy-choices-never-see-the-reported-test). | Tuning on finger-tapping-2025's finger labels would select for the predecessor shortcut, and one subject is too little to tune on. |
| Reported subjects | **All 22 subjects with two runs are the primary result.** The six with good signal are reported next to them as a subgroup. Their rule was fixed in advance: at most 2 pairs flagged bad (SCI < 0.6 or CV > 15 % over the baseline) in run 1 and in run 2. | With n = 6 a paired Wilcoxon test can't go below p = 0.031, so it can't survive Holm with two comparisons. The six still answer a real question: what a subject with good signal can expect. |
| Label schemes | **Three binary schemes are reported: L1, L2b and L4** ([label schemes](#label-schemes)). | All three have a chance level of 50 %, so they share one axis. In the schemes with a rest class, rest can carry the whole margin. |
| Fixed finger order | finger-tapping-2025's finger scores (L2b, L4) are reported as an **order-confounded upper bound**, labelled "fixed order", with their pre-onset part, never as the RQ1 answer. The finger answer comes from the own recording, and the paper states that it rests on one subject. | Every run of every subject has the same order (67 of 67 runs), so the previous finger predicts the current one, in a held-out run as much as in training. Khan 2021 used this dataset, so the measurement bears on its finger accuracy. |
| Models | Eight, compared in the sweep only. F2 and T2 use the model the sweep chooses. | In every comparison so far, subjects differ more than models do. |
| RQ3 regimes | The chosen configuration under each regime, **not retuned**. | It changes one thing at a time and needs no further sweep. The paper calls the result a lower bound on the inflation. |
| Time axis | Curves run from −5 to 10 s around onset. Single numbers are the mean over t = 1–10 s (the sweep's objective) and the values at 3 and 6 s. The app predicts and scores only during trials; the part before onset is computed offline, on every window ([decision](../docs/program/decisions.md#predictions-only-during-trials-2026-11-17)). | On finger-tapping-2025, t = 10 s is the next onset, where every model is at chance. |
| Statistics | finger-tapping-2025: subjects as n, the mean with its t-based 95 % CI, paired Wilcoxon tests, Holm within each family. Own recording: one subject, so its intervals and tests come from its test trials (bootstrap over trials, permutation of labels). | A subject's own score rests on about 30 trials, 3 per finger, so finger schemes on finger-tapping-2025 are read at group level only. |
| Side experiments | Timestral and MtReNIRS run [if time allows](#if-time-allows). They enter the paper only with good results. | |

## Datasets

| | finger-tapping-2025 | Own recording |
|---|---|---|
| Subjects | 24 (S25 excluded). 22 have two runs (the test), 16 have three (development), 6 pass the good-signal rule. | 1, one of the authors (`eps-finger-tapping-2026`; `failed-attempt-own` isn't used in the paper) |
| Device | NIRScout, 3.91 Hz, 48 pairs | NIRSport2 in Aurora's 16 × 16 configuration, 5.09 Hz (half of the 10.17 Hz of a smaller montage), 48 pairs: the same channels and motor montage as finger-tapping-2025 |
| Protocol | 10 s tapping and 10 s rest in turn; thumb, index, middle, ring, little, three times; the same in every run | 10 s trials in random order, with cued rest trials (`still`) and rests of 12–20 s; never two stills in a row |
| Amount | 15 tap and 16 rest trials per run | 5 runs on 18 November 2026. Per run: 18 taps (6 thumb, 3 of each other finger) and 9 stills, plus 9 late rests (below), so 18 against 18 |
| What it can test | Rest vs tap on 22 subjects; finger schemes only as an upper bound | All three schemes without the shortcut, in one subject; live runs |
| Details | [Dataset notes](../docs/development/datasets/finger-tapping-2025.md) | [Protocol](own-recording-protocol.md) |

## Label schemes

The names are the tools'.

| Scheme | Classes | Trials used | Chance | In the paper |
|---|---|---|---|---|
| L1 | rest vs tap | all | 50 % | F2, T2, F3 |
| L2b | thumb vs another finger | tap trials | 50 % | F2 |
| L4 | index–middle vs ring–little | tap trials without the thumb | 50 % | F2 |
| L2, L3 | rest / thumb / other; rest / thumb / index–middle / ring–little | all | 33 %, 25 % | Not reported |

- **The prediction** (Ejaz 2015, L11): thumb vs other survives, the finer split doesn't.
- **Class balance.** L2b has 3 thumb trials against 12 others per run on finger-tapping-2025, so
  every score is a balanced accuracy and the models use class weights.
- **Rest on the own recording** is the cued rest (`still`) plus a **late rest**: the last 10 s of
  each rest that follows a still, added offline (`with_late_rests` in
  `tools/training/train_eps_finger_tapping_2026.py`). That gives 18 rests against 18 taps per run. The
  other rests between trials follow a tap, so they aren't a class. A live session has no late-rest
  marker, so the late rest exists only in offline scoring, and the paper says so.

## Order of work

Steps 1–4 use finger-tapping-2025 and don't wait for the recording.

| # | Step | Data | Feeds | Needs building |
|---|---|---|---|---|
| 1 | Sweep, development stage; commit the chosen configuration | Runs 1 and 3 of 16 subjects, L1 | F3 | – |
| 2 | Sweep, test stage, run once | Run 1 → 2 of 22 subjects, L1 | F2 (rest vs tap), F3, the model comparison, the good-signal subgroup | – |
| 3 | The chosen configuration on L2b and L4, from −5 s | Run 1 → 2 of 22 subjects | F2 (finger panels, "fixed order") | The dataset entry lists L1 only |
| 4 | The chosen configuration under zero-phase filtering and under random k-fold | Run 1 → 2 of 22 subjects, L1 | T2 | Both regimes |
| 5 | The chosen and the default configuration on the own recording, L1, L2b and L4 | Train on every session before the last, test on the last | F2 (own recording), the check of the sweep's choice | The dataset entry |
| 6 | Replay each live run and compare it with what the app predicted live; latency per sample | The own recording's live runs | The instrument check (P15) | – |

- **Steps 1 and 2** are the [sweep plan](sweep-plan.md). The launcher refuses the test stage until
  the development record is committed.
- **Step 5 checks the sweep's choice.** finger-tapping-2025 alternates rest and tapping on a fixed
  20 s cycle, so a configuration can score there by tracking the cycle. The own recording's rests
  are jittered. If the chosen configuration beats the default there too, the choice holds.
- **In the lab**, 16–17 November: the pilot, then the sessions
  ([protocol](own-recording-protocol.md)).
- **Each experiment gets a record** in [experiments/](experiments/README.md), and its rows in the
  [evidence map](evidence-map.md) are updated after it runs.
- **If the pages run out**, cut in this order: F1 to one sentence, then F3's model panel to a
  sentence.

## If time allows

None of these is needed for the paper.

- **Timestral and MtReNIRS** ([plans](../docs/development/plans/)), with the resting-state blocks
  as unlabelled data.
- **A sweep on the own recording** per label scheme: develop on session 1 → 2.
- **The fixed-order run** against the random runs in the same subject: what the order adds,
  measured directly.
- **More controls**: rest windows that start later, a global or PCA component fitted on rest, a
  predecessor-only null.
- **More from one subject**: leave-one-session-out, learning curves (accuracy against calibration
  trials).
- **L2 and L3**, and a hierarchical classifier against a flat one.
- **A dynamic stopping rule.** No fNIRS study was found (G4), so the paper names it as future work.

## On hold: Sport2

Sport2 (20 subjects, NIRSport2, five rotated rounds in one run) is out of the plan. Its markers
are the protocol's whole seconds, not recorded triggers, and its authors haven't replied. A timing
check suggests the markers are about 2.3 s late in every subject, but it can't rule out an error
of a whole 20 s cycle for three of them. The check, what would bring Sport2 back and what it would
add are in the [sanity run](../docs/development/experiments/sanity-run.md#sport2-on-hold).
