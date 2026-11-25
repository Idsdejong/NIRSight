# Paper plan: how much of fNIRS decoding accuracy survives online processing and a balanced trial order?

An **evaluation paper**, IEEE conference format, 5 pages plus references (about 3,500 words of
prose next to four figures and two tables). It makes two points:

1. **Offline-only methods.** Published fNIRS accuracies often rest on methods that can't run
   online: zero-phase filtering needs later samples, and random k-fold trains on later and
   neighbouring windows. On this pipeline they add a lot, but an online system can't use them.
2. **Learnable trial order and timing.** In a fixed alternation the current trial's response and
   the previous trial's fading response always arrive together, so a model can score from the
   previous trial. The evidence is a ladder of three designs: the open-access dataset (fixed order
   and timing), the predictable-order recording (jittered timing, but every cued rest follows a
   tap) and the balanced-order recording (the same subject, cap and montage, with the order
   balanced for the preceding trial). The fixed-order recording puts the open-access design in
   the same subject, in the balanced-order session.

The open-source causal pipeline whose replay equals live processing is the instrument and a
contribution of its own. A sweep over 4070 configurations, each dataset choosing its own, stays, in short. Claims are scoped to the
data ("in this subject", "on this dataset"), with one hedge for the step beyond them.

This is a bachelor project that leads to a conference paper. Every step below feeds a figure, a
table or a sentence of the paper.

| Kept in | What |
|---|---|
| This file | The plan: research questions, decisions, datasets, the macro-name contract, the order of work and the checklist for after the recording |
| [report.tex](report.tex) and [sections/](sections/) | The paper: every paragraph with a plan box (why, contents, evidence, flow, length) and its prose directly below |
| [writing-style.md](writing-style.md) | The writing rules every paragraph follows (local file, not in git) |
| [evidence-map.md](evidence-map.md) | Every paper element, the evidence behind it and its status; the literature and gap claims |
| [literature-check.md](literature-check.md) | The literature checks, with quotes |
| [sweep-plan.md](sweep-plan.md) | The sweep: what it searches, the selection rule and the data it chooses on |
| [own-recording-protocol.md](own-recording-protocol.md) | The predictable-order recording of 18 November 2026 |
| [own-recording-protocol-fixed.md](own-recording-protocol-fixed.md) | The session of 24 November 2026, the balanced-order (sub-02) and fixed-order (sub-03) recordings: designs, seed, run orders and how the operator runs it |
| [experiments/](experiments/README.md) | One record per paper experiment, with its committed plan and data |
| [references.bib](references.bib) | The bibliography the paper cites |

Each fact lives in one of these files, and the others link to it.

## Research questions

| | Question | Data | Shown in |
|---|---|---|---|
| RQ1 | **Offline-only methods.** How much accuracy, and how much earlier a peak, do zero-phase filtering and random k-fold add over causal replay of the same pipeline? | Open-access dataset: all 22 subjects, the good-signal subgroup next to them | Fig. 3a, Table II blocks 1–2 |
| RQ2 | **Trial order and timing.** How much of rest vs tap's score is there before onset and at onset, in a fixed, a predictable and a balanced design? Does rest vs tap rise above its level before onset once the order is balanced? | Open-access dataset; predictable-order, balanced-order and fixed-order recordings | Fig. 3b, Table II blocks 1–3 |
| RQ3 | **The sweep.** What does each dataset's choice score on data it never saw, and do features per second beat features over the whole window? (Redefined 2026-11-25: no default configuration.) | Open-access dataset: develop on 16 subjects, test once on 22; balanced-order and fixed-order recordings: nested leave-one-run-out | Fig. 4 |

The reading rules, defined once in Section III of the paper:

- **The level before onset** is the accuracy over −5 to −1 s. No response to the current trial
  exists yet, so it measures what the order and timing give.
- **The value at onset** is the accuracy at 0 s, from windows that end at onset.
- **The rise** is the mean over 1–10 s minus the level before onset. A curve shows a response only
  if it rises.
- **The matched control**: the cued rests and the taps whose previous cued trial is a tap; late
  rests and trials after a cued rest are left out. The order explains the rise when the matched control
  doesn't rise ([its record](experiments/own-recording-predictable.md#plan) fixes the rule).
- **Latency is the time to peak**, not an onset: on the open-access dataset the curve climbs
  through onset from the previous block's phase, so an onset would measure the cycle.
- The program predicts only within trials ([decision](../docs/program/decisions.md#predictions-only-during-trials-2026-11-17)),
  so the values before onset come from the same models applied to every window of the replay.

## Decisions

Made with the user on 2026-11-20 and 2026-11-21; settled.

| Question | Decision | Why |
|---|---|---|
| Title and order | "How Much of fNIRS Decoding Accuracy Survives Online Processing and a Balanced Trial Order?" Offline-only methods first, then trial order. | The two points are the paper's contribution to the field. |
| Trial order evidence | Three designs, from fixed to balanced. The predictable-order recording stays as the middle rung. The fixed-order recording (sub-03: the open-access design, 4 runs after sub-02's five, cap left on; decided 2026-11-21, four runs 2026-11-24) sets the fixed design beside the balanced one in the same subject and session. The finger schemes get one sentence, as evidence of the order effect. | Sub-01 → sub-02 changes the order and the number of cued rests it needs; the timing, taps, person, cap, montage and device stay. Sub-03 → sub-02 removes the objection that the open-access pattern belongs to that dataset; the A/B test keeps its five runs. |
| Naming | The paper names the own recordings by design: "the predictable-order recording", "the balanced-order recording" and "the fixed-order recording". | The reader needs the design, not the session. |
| Datasets | The open-access finger-tapping dataset (finger-tapping-2025) and eps-finger-tapping-2026 sub-01 (18 Nov), sub-02 and sub-03 (24 Nov), one person. No transfer between datasets or subjects. Sport2 is out (its markers are protocol seconds, not triggers; [sanity run](../docs/development/experiments/sanity-run.md#sport2-on-hold)). | |
| Configuration | Each dataset chooses its own on rest vs tap (redone 2026-11-24): the open-access dataset one for all subjects on its development split, used unchanged for every regime, the finger schemes and the predictable-order recording; the balanced-order and fixed-order recordings one per held-out run by nested leave-one-run-out. Every model is class-balanced. The rule is in the [sweep plan](sweep-plan.md#data-policy-choices-never-see-the-reported-test). | A configuration is never graded on data that chose it. |
| Own recordings | Rest is the cued rest plus the late rest, the last 10 s of the pause that follows a cued rest, as the recordings were designed (decided 2026-11-19, kept 2026-11-21). The paper calls the 12–20 s gaps between trials pauses, so that "rest" names only the class and the cued rest. Each held-out run uses the configuration the nested sweep chose for it on the other runs (the predictable order: the open-access choice). Leave one run out over each recording's runs, not in time order (the paper says so). Each run's first trial isn't scored. | The program schedules every pause, so a live session knows when a late rest starts. The balanced-order recording has more cued rests (12 a run), so that the rest class, late rests included, stays balanced for the preceding trial. The fixed-order recording has no cued rest; its rest is the 10 s rest, as in the open-access dataset. |
| Reported subjects | All 22 subjects with two runs are the primary result. The good-signal subgroup (n = 6) is reported next to them: at most 2 pairs flagged bad (SCI < 0.6 or CV > 15 % over the baseline) in run 1 and in run 2, fixed in advance. The own subject is set beside the subgroup descriptively, with its bad-pair counts: 2–4 per run under the same rule, so it doesn't meet it. | The subgroup is the closest open-access comparison for one subject with a full montage. Device, split, training size and n differ, so no causal wording. |
| Offline-only methods | Zero-phase filtering over whole runs, random k-fold (10 stratified folds over both runs' windows), and both, on the chosen configuration, not re-chosen for them, so the gains likely understate what a study working offline throughout would report. Selection optimism moves into the sweep paragraph. | One change at a time. |
| Table II | Combines both points: before onset, at 0 s, 1–10 s and the peak with its time, for the four regimes (all 22, then the six), and the own subject's curves. | One table carries both points; CIs and tests go in the prose. |
| Fig. 2 | The designs' trial order on one time scale (F1), drawn in Claude Design, first in the source so that it's numbered before the time figure. It carries the trial order and what precedes each class (Table I no longer does), and P8 and P9 say from it why each design gives the class away or not: the fixed order through the previous block, the predictable order through a fixed previous trial for each kind of rest, while the balanced order doesn't. P3, P10, P15, P16 and P19 point to its panels as examples. | Added 2026-11-21: the late rest and the preceding trial were hard to follow from text. |
| Fig. 3 | Rest vs tap only, two panels: (a) offline-only methods, (b) trial order, with the open-access dataset and the three own recordings. | The finger panels no longer carry a point. |
| Balanced outcome | Decided by one rule on the balanced record: **A** if rest vs tap's rise has Holm p < 0.05 and a 95 % CI above 0, otherwise **B**. Both versions report the level before onset with its p. The rule lives in [the record's plan](experiments/own-recording-balanced.md#plan) and in `make_figures`'s outcome function. | Written before the data exist. |
| Fixed-order reading | Decided by one rule on the fixed-order record: **R** (the open-access pattern reproduces in the own subject) if rest vs tap's level before onset is below 0.50 with Holm p < 0.05, otherwise **N**. Only P15's closing sentence differs. The rule lives in [the record's plan](experiments/own-recording-fixed-order.md#the-reading-rule) and in `make_figures`. | Written before the data exist. |
| Stand-ins | Until the session's records exist, every `\bal…` and `\fix…` macro is an alias of its `\pred…` macro, printed red through `\pending{…}`. With the records final (outcome A, fixed order R), that text is written straight into the prose; the A/B and R/N switches were removed on 2026-11-25. | The paper is complete before the recording. |
| Discussion | Ends with three recommendations (P20): evaluate causally on held-out runs; randomise order and timing and balance the preceding trial; report the level before onset, the value at onset and the time to peak. | |
| Current work only | Code, records, documents and the paper describe only the current work. Superseded code paths, records, documents and evidence-map rows are deleted, not kept beside the new ones; git is the backup. | |

## Datasets

| | Open-access dataset | Predictable-order recording | Balanced-order recording | Fixed-order recording |
|---|---|---|---|---|
| Repository name | finger-tapping-2025 | eps-finger-tapping-2026 sub-01 | eps-finger-tapping-2026 sub-02 | eps-finger-tapping-2026 sub-03 |
| Subjects | 24 (S25 excluded); 22 with two runs (the test), 16 with three (development), 6 pass the good-signal rule | 1, one of the authors (appendix, in text only, since 2026-11-24) | A second subject, another team member | The same person as sub-02, in its session, cap left on |
| Device | NIRScout, 3.91 Hz, 48 pairs | NIRSport2 through Aurora (16 × 16), 5.09 Hz, 48 pairs, the same motor montage | The same | The same |
| Order | One finger order in all 67 runs; rest and tapping alternate in 10 s blocks | Shuffled; no condition twice in a row, so every cued rest follows a tap; all runs seed 1, runs 1 and 2 share one order | Shuffled, a condition at most twice in a row; seed 187996 chosen so that a cued rest precedes 60.2 % of the rest class and 56.3 % of the taps | The open-access design: one finger order, rest and tapping alternate in 10 s blocks |
| Per run | 15 taps, 16 rests | 18 taps (6 thumb, 3 of each other finger), 9 cued rests; 10 s trials, rests of 12–20 s | 18 taps, 12 cued rests; 10 s trials, rests of 12–20 s | 15 taps, 16 rests |
| Rest | The 10 s rest | Cued rest + late rest | Cued rest + late rest | The 10 s rest |
| Scored | Run 1 → run 2 | 5 runs, leave one run out; 87 rests (42 cued, 45 late), 88 taps | 5 runs, leave one run out; 118 rests (58 cued, 60 late), 87 taps | 4 runs, leave one run out; 60 rests, 60 taps |
| Record | [offline regimes](experiments/offline-regimes-rest-vs-tap.md), [finger schemes](experiments/finger-schemes-fixed-order.md), [sweep](experiments/rq4-sweep.md) | [own-recording-predictable](experiments/own-recording-predictable.md) | [own-recording-balanced](experiments/own-recording-balanced.md) | [own-recording-fixed-order](experiments/own-recording-fixed-order.md) |
| Details | [Dataset notes](../docs/development/datasets/finger-tapping-2025.md) | [Protocol](own-recording-protocol.md) | [Protocol](own-recording-protocol-fixed.md) | [Protocol](own-recording-protocol-fixed.md) |

## Macro-name contract

Every result number in the paper is a macro. The prose and the tables are written against these
names, so they can be written before the data exist.

| Source | Names |
|---|---|
| Offline regimes record | `\regimes<Regime><Group><Quantity><Stat>`: Regime Causal, ZeroPhase, KFold, Both; Group All, Good; Quantity Objective, AtThree, AtSix; Stat Mean, CiLow, CiHigh, Sd. Gains: `\regimes<Regime>Gain<Group><Quantity>{Mean,CiLow,CiHigh}` and `…ObjectiveP`, `…ObjectiveHolmP`. |
| Finger schemes record | `\fingersLOne<Group><Quantity>{Mean,CiLow,CiHigh}` (rest vs tap, causal): Group All, Good; Quantity Objective, BeforeOnset, Rise, AtThree, AtSix, Peak; `\fingersLOne<Group>PeakTime`. `\fingersLTwoB…` (thumb vs other), `\fingersLThreeB…` (three groups) and `\fingersLThree…` with the same names, and for All `…{BeforeOnset,Objective,Rise}{P,HolmP}`. |
| Sweep record (`rq4-sweep`) | `\sweepChosen<Group><Quantity>{Mean,CiLow,CiHigh}` (the open-access choice on the test): Group All, Good; Quantity Objective, BeforeOnset, AtZero, AtThree, AtSix, Peak; `\sweepChosen<Group>{PeakTime,Subjects}`; `\sweepChosenDevObjective{Mean,CiLow,CiHigh}`. The choice: `\sweepChosen{HighPass,LowPass,Order,Window,FilterDelay}` (the filter's group delay at 0.1 Hz, in s). `\sweepModel<Model>{Dev,All,Good}Objective…` and `\sweepModel<Model>MinusChosen{All,Good}{Mean,CiLow,CiHigh,P,HolmP}` (Model Lda, Svm, Xgboost, RbfSvm; Logistic without the difference). `\sweepSelectionOptimismObjective{Mean,CiLow,CiHigh,P,…}`, `\sweepSelection{Dev,Test}ObjectiveMean`. The own recordings' nested results: `\sweep{Balanced,Fixed}Nested{Objective,BeforeOnset}{Mean,CiLow,CiHigh}`, `\sweep{Balanced,Fixed}{Folds,Trials,FoldsUnknownDelay,PlainMedian,PlainMax}`. Per second against whole window: `\sweepResolution{Open,Balanced,Fixed}{Mean,Positive,AtTwo,AtTen}`. Counts: `\sweepConfigurations{,PerModel,Failed,Scored}`. |
| Own-recording records | `\pred…` (predictable), `\bal…` (balanced) and `\fix…` (fixed order, without the matched curves): `\<p><Curve><Quantity><Stat>` with Curve LOne, LOneMatched, LTwoB, LThreeB, LThree, LThreeMatched; Quantity Objective, BeforeOnset, AtZero, Rise, AtThree, AtSix, Peak; Stat Mean, CiLow, CiHigh; `\<p><Curve>PeakTime`; for Objective, BeforeOnset and Rise `…P` and, for the four schemes, `…HolmP`; `\<p><Curve>Detectable{Objective,AtFive}`; `\<p>BadPairs{Min,Max}`. |
| `figures/numbers.tex` (`make_figures`) | No delay macros: the filter's delay is the sweep record's `\sweepChosenFilterDelay`. `\curve<Regime><Group>{BeforeOnset,AtZero,AtTwo,Peak,PeakTime}` from the regimes' group curves (peak over 0–10 s, first on a tie); `\curveThumb{All,Good}AtZero`. While the balanced record is missing: `\balIsStandIn` = 1 and `\bal<X>` = `\pred<X>` for every predictable macro. Once it exists: `\balIsStandIn` = 0 and `\balOutcome` = A or B. Likewise for the fixed-order record: `\fixIsStandIn` = 1 and `\fix<X>` = `\pred<X>` for every predictable macro without `Matched`; once it exists, `\fixIsStandIn` = 0 and `\fixOutcome` = R (the pattern before onset reproduces) or N. |
| `report.tex` | `\pct`, `\pp`, `\pval` (prose), `\pctn`, `\ppn` (tables); `\pending{…}` around every `\bal…` and `\fix…` number (red while the session is pending). |

A typed number (a design fact or a value from a document without macros) carries a
`% typed: <source>` comment on its line.

## Page budget

The body ends on page 5 and the references follow; `\label{body-end}`
sits before the bibliography, and its page in the `.aux` is the check. The Appendix comes after
the references and isn't counted (decided 2026-11-25). If the pages run out, cut in this order:

1. P17, the sweep, to three sentences.
2. The side-by-side with the good-signal subgroup (P16) to one clause.
3. P21's limitations merged into fewer sentences.
4. Fig. 4, the sweep, from 2.4 to 2.0 in high.
5. P5's opening sentence on what the program does for a user.

## Order of work

| Phase | What | Status |
|---|---|---|
| 1 | Plan, style, this file, the two record plans, `report.tex` mechanics; bad-pair count; the own-recording tool and `make_figures` reworked; literature checks | Done (2026-11-21) |
| 2 | The predictable-order record from a clean worktree; Fig. 3b, Table II block 3; superseded records and code deleted | Done: the record found no rise at all, so the paper states that its score is there before onset |
| 3 | Prose: Sections II → III → IV → V → I → abstract, against the macros; A/B through `\AorB` | Done |
| 4 | Both versions at 5 pages plus references; verification; evidence map, records index, memory | Done: the body ends on page 5 in both builds (A has 5 pages, B 6) |
| 4b | The fixed-order recording added (2026-11-21): designs in `stimulus.json`, the protocol, both record plans, the tool's `--fixed-order`, the `\fix…` stand-ins, Table I's fourth column, Fig. 3b's fourth line, Table II's row, P9, P15 and P21 | Done: the body ends on page 5 in the A, B and N builds (each 6 pages with the references) |
| 5 | After the recording: the checklist below | Done through step 10 on 2026-11-24 (outcome B, fixed order R; predictable order in a text-only Appendix); steps 11–12 open |

## Finishing after the recording

Run from the repository root unless a step says otherwise.

1. **After the recording** (`data/` is outside git): once the app has written the rows for
   sub-02 and sub-03, add a note to `participants.tsv`: they are one person, a second team
   member, not sub-01; sub-04 holds demo runs and stays out of the records. (The
   four 18-November sub-02 test logs were deleted on 2026-11-21, with the user's OK.)
2. **Record** as [the protocol](own-recording-protocol-fixed.md) says: five runs of design
   `balanced`, seed 187996, subject 02; then four runs of design `fixed order`, subject
   03. A failed run is recorded again with the same run number.
3. **Checks after the recording**, as the protocol lists them: one stimulus log per run, each
   sub-02 `events.tsv` holding its column's 30 cues in order, each sub-03 one its 15 taps and 16
   rests, trigger counts matching the capture.
4. **Run both records from a clean worktree.** Their plans
   ([balanced](experiments/own-recording-balanced.md), [fixed order](experiments/own-recording-fixed-order.md))
   are already committed.
   - `git worktree add ..\fnirs-record HEAD`, then in it `mklink /J data <repo>\data` (cmd).
   - In the worktree, `git status --porcelain` must print nothing.
   - `PYTHONUTF8=1 uv run python -m tools.experiments.own_recording_schemes --subject 02 --prefix bal --stills 12 --out reports/experiments/data/own-recording-balanced`
     and `PYTHONUTF8=1 uv run python -m tools.experiments.own_recording_schemes --subject 03 --prefix fix --fixed-order --runs 1 2 3 4 --out reports/experiments/data/own-recording-fixed-order`
     (the tool's default in the fixed order is runs 1–3; four were recorded on purpose).
   - Check each `settings.json`: `"dirty": false`, the subject, prefix and runs, the bad-pair
     counts. Run them one at a time, moving the first output folder out of the worktree before
     the second, or the second writes `"dirty": true`. Copy the data folders into the main tree and commit them; remove the junction
     (`rmdir data`) and then the worktree.
5. **Write both records' Results** from their tables: the balanced outcome (A or B), whether
   the fixed order's pattern reproduces, and the bad-pair counts.
6. **Regenerate** with `PYTHONUTF8=1 uv run python -m tools.figures.make_figures --verbose`. Every
   check passes; `figures/numbers.tex` now holds `\balIsStandIn` = 0, `\balOutcome`,
   `\fixIsStandIn` = 0 and `\fixOutcome`, and no aliases; Fig. 3's legend has no "stand-in".
7. **Switch the paper to the records**: in `report.tex`, set `\sessionpendingfalse`. P9 and Table I
   already say four runs and 60 / 60.
8. **Build** from `reports/`: `latexmk -pdf report`. The log prints `*** Outcome A` or `B`, `fixed
   order R` or `N`. Check `body-end` on page 5, no red text, no `??`
   (`pdftotext report.pdf - | grep "??"`).
9. **Read once**: the abstract, P15, P16, P19 and P22 for the outcomes' versions; Table II block 3;
   Fig. 3b.
10. **Bookkeeping**: evidence map rows R16, R19, T1, F2 and T2; the records index; commit "Own
    records of 24 November and the final paper".
11. **Before submission**: the repository (github.com/Idsdejong/NIRSight) is public, with a tagged
    release.
12. Submit.

## Future work (named in the paper, not done)

- More subjects in a balanced order, with randomised timing.
