# Paper structure: a real-time, data-science fNIRS paper on existing data

Built from the [library README](library/README.md), the six downloaded papers,
the [modeling report](library/fNIRS%20finger%20tapping%20modeling.md), the research notes, the project's
recorded experiments and a targeted literature search (sources at the end).

| Kept in | What |
|---|---|
| This file | The plan: research questions, decisions, structure, order of work |
| [report.tex](report.tex) | The paper itself: every paragraph with a plan box (why, contents, evidence, flow, length). Prose goes under each box; `\planfalse` hides the boxes. |
| [evidence-map.md](evidence-map.md) | Every paper element, the evidence behind it and its status. Update after every experiment. |
| [sweep-plan.md](sweep-plan.md) | The sweep (RQ4): what it searches, the data it chooses on, and the sources behind each choice |
| [experiments/](experiments/README.md) | One record per paper experiment, with its committed plan and data |
| [references.bib](references.bib) | The bibliography the paper cites |

## The short answer

Write an **evaluation paper**, not a "new classifier" paper. The standard template in the
library README is organised around one model and its accuracy. Your contribution is different:
a causal pipeline whose offline replay equals live processing, run on an existing dataset and a
designed recording, used as an instrument to measure **what can be decoded, how early, and how much of it is real**.

So organise the paper around research questions, not around a model:

1. **What is decodable, and when?** Accuracy against time since onset, for a ladder of label
   schemes (rest vs tap → rest / thumb / other → …).
2. **What does real-time cost, and what does offline processing inflate?** The same models under
   causal processing, zero-phase processing and random k-fold evaluation.
3. **Which preprocessing choices matter?** A sweep over the pipeline's stages and parameters,
   scored on accuracy *and* latency.
4. **How much of the score is the protocol, not the brain?** Rest-decay, predecessor and
   systemic-physiology controls.

The model comparison becomes a side result. Your own data already suggest that models differ less
than subjects do (see [the M9 results](#what-your-own-results-already-show)).

## Decisions

| Question | Decision |
|---|---|
| Research questions in scope | RQ1–RQ4. |
| RQ5, confound controls | Deferred as an analysis. Handled by design in the [own recording](own-recording-protocol.md) (random order, cued rest), plus the pre-onset null on finger-tapping-2025, which costs nothing. |
| RQ6, models | In scope. Every model runs in every experiment, since training takes about a second. Comparisons stay paired per subject. |
| Timestral, MtReNIRS | Side experiments. Mentioned in the paper only if they give good results. |
| New data | One subject on NIRSport2: [protocol](own-recording-protocol.md). |
| Datasets | finger-tapping-2025, plus the own recording once it is made; until then the experiments keep a placeholder for it. **Sport2 is on hold** and out of the plan until its marker timing is resolved ([on hold: Sport2](#on-hold-sport2)). |
| Label schemes per dataset | Every scheme (L1–L4) runs on every dataset. On finger-tapping-2025 the finger-level schemes (L2–L4) are reported as an **order-confounded upper bound**, not as evidence of finger information: its fixed finger order lets the predecessor shortcut score on the held-out run ([why](#what-the-order-means)). Each such number is paired with its pre-onset null, and the paper states this as a main limitation. The finger-level answer on a varied order comes from the own recording. |
| Reported numbers | Tuned, from the sweep: one configuration for all subjects, chosen on development data that shares nothing with the reported test ([selection without test leakage](#selection-without-test-leakage)). On finger-tapping-2025, every choice is made on run 3 and the reported numbers train on run 1 and test on run 2. All subjects inform the choice; inclusion decides only what is reported. The sweep runs before RQ1 and RQ2. |
| Subject inclusion | A rule fixed in advance: a subject is included when at most 2 pairs are flagged bad (SCI < 0.6 or CV > 15 % over the baseline) in each run used. The paper states the rule and how many subjects it excludes. A run with 3 or more bad pairs excludes the subject; 2 is still allowed. |
| Sweep space | Defined per experiment from the literature, when the experiment needs it. Each search adds its findings to the code, the [evidence map](evidence-map.md) and this file before the experiment's plan is committed. RQ4's: the [sweep plan](sweep-plan.md), with every addition that adds no delay. |

## What you build on: the existing research, mapped

Each row is an area you can explore, what is established, and the gap a paper on your data can
fill. A "gap" marked *(searched)* is one where the targeted search found no fNIRS study.

| Area | Established (key sources) | Gap you can fill |
|---|---|---|
| **Real-time fNIRS systems** | Turbo-Satori: a real-time GLM (recursive least squares) plus SVM, demonstrated on left vs right finger tapping (Lührs & Goebel 2017). Robinson 2016: real-time SVM on per-second HbO means, mutual-information channel selection, retraining after each run, left vs right hand. Cui 2010: per-sample linear SVM with a causal EMA filter. Kalman-filter regression of physiology for real-time classification (Ortega-Martinez et al. 2022). Kalman AR-IRLS (Barker 2016). | These papers report one accuracy number per system. None reports accuracy as a function of time since onset under a fully causal chain, or shows that its offline numbers equal a live replay. Your pipeline guarantees both: it is chunk-invariant, and the batch output equals the session output. |
| **Honest evaluation** | BenchNIRS: nested CV, five open datasets. 3-class motor execution (Bak 2019) reaches only 44–51% within-subject against 70.4% originally reported; LDA wins or ties. Schroeder 2025 (EEG): randomised k-fold inflates accuracy by up to 30 pp, and leave-one-block-out matches pseudo-online. MOABB pseudo-online (EEG): offline and pseudo-online rankings flip. Yücel 2021 §3.6.10: everything learned (filters, GLM, channel selection) must stay inside the training fold. | No fNIRS study measures the gap between pseudo-online and offline evaluation *(searched)*. No fNIRS study measures how much zero-phase `filtfilt` inflates decoding accuracy; the mechanism is known only from EEG/ERP work *(searched)*. Your pipeline can run the same model both ways. |
| **Preprocessing variability** | FRESH (Yücel et al. 2025, *Commun. Biol.*): 38 teams analysed the same two datasets. About 80% agreed at group level and less at individual level. The variability came from bad-data handling, response modelling and statistics. Pinti 2019 compared filters within the GLM. Your M10.4 run: REFERENCE and TS_INSPIRED presets differ by about 1 pp for rest vs tap. | FRESH is about group-level GLM inference, not single-trial decoding. No controlled study isolates how filter type, order, cutoff or detrending changes decoding accuracy *(searched)*, let alone the latency each choice costs. That suits a data-science sweep. |
| **Motor and finger classification** | Khan 2021 (*Sensors*, on the same finger-tapping-2025 data, with its fixed finger order): XGBoost 77%, 6 classes, HbO only, 10 s windows. Hong & Zafar 2018: thumb vs little, 74.9% at 2.5 s (offline, small n). BenchNIRS: the Bak numbers above. | No study reports **coarse-to-fine label schemes** (rest/tap → thumb/other → groups) under one honest protocol. Ejaz 2015 (thumb most distinct, ring and little most similar) predicts how information should decay with granularity. Your data can test that prediction. |
| **Early decision and latency** | Cui 2010: signal history plus HbO and HbR halves onset delay, 4.8 → 2.4 s. Rest-vs-tap only, 6 subjects, first-half/second-half split. Window placement swings 3-class accuracy from 50% (0–5 s) to 83% (2–7 s) (Hong, Naseer & Kim 2015). BenchNIRS: accuracy correlates with window length at r ≈ 0.8 for motor execution. EEG has dynamic stopping and utility metrics that combine accuracy with time (Ahmadi 2024; Ma 2023). | No fNIRS study applies dynamic stopping or evidence accumulation *(searched)*. Nobody has repeated Cui's latency analysis on 20+ subjects, or for anything beyond rest vs tap. |
| **Confounds** | Tachtsidis & Scholkmann 2016: task-locked systemic physiology mimics brain signal; finger-tapping-2025 has no short channels. BenchNIRS recommends not using "return to baseline" as the control class. Mumford 2014 (fMRI MVPA): structured trial order plus autocorrelation produce false positives. | Your datasets carry three confounds you can *measure*, not just mention: rest decay, the finger-predecessor effect (the pre-onset null measures it; the own recording's balanced order removes it) and position in the session. |

### What the downloaded papers add beyond the README

- **Khan 2021, read closely.** The data were processed with a 4th-order Butterworth band-pass
  0.01–0.15 Hz through `filtfilt`, then a Savitzky–Golay filter. Both are zero-phase, so neither
  is real-time. The paper never describes a train/test split. It reports plain accuracy, and every
  subject's accuracy equals their recall exactly. SVM and ANN sit at 0.57–0.60 for every subject.
  That is roughly what you get by always predicting "rest", the majority class (16 rests against
  3 trials per finger in each run). The 77% has to be read against that floor, not against
  16.7%. The paper is a useful *contrast* reference. Phrase it carefully: it comes from the same
  OsloMet group whose data you use.
- **Cui 2010.** The file in the library is *Speeded NIRS Response Detection*, PLoS ONE
  5(11):e15474. The README's title ("NIRS signal improvement based on negative correlation…") is
  a different Cui, Bray & Reiss 2010 paper (the CBSI method, NeuroImage 49). Fix that citation.
  Cui also ranked channels by CNR, apparently over the whole recording. Under Yücel's rule, that
  channel selection would have to be redone inside the training fold.
- **Robinson 2016.** Its "real-time" claim rests on online feature extraction, but its offline
  detrending used wavelet-MDL, which is retrospective. It also retrained the classifier after each
  run. That is an adaptation protocol you could test cheaply (calibrate on run 1, update after run 3,
  test on run 2).
- **Yücel 2021 §3.6.10** is the paragraph to cite for the causal and in-fold rules. It explicitly
  names learned filters and the GLM, not only the classifier.
- **BenchNIRS** frames its own evaluation as "personalised" vs "generalised". Use the same terms
  for within- vs cross-subject results so reviewers can map your numbers onto theirs.

## Your assets

**The pipeline.** Raw → OD → MBLL → causal filters, one sample at a time. Training features
equal the live session's features at the same window end. Turbo-Satori's methods are
reimplemented and checked against its exports. Scoring is trial-locked, on held-out time, in the app and
the experiment tools alike.
This replay-equals-live guarantee is the methodological contribution. State it in one sentence
and show it in one figure.

**The data.** One existing dataset and one designed recording:

| | finger-tapping-2025 ("Scout") | Own recording ([protocol](own-recording-protocol.md)) |
|---|---|---|
| Subjects | 24 usable (S25 excluded) | 1 |
| Device, rate | NIRScout, 3.91 Hz | NIRSport2, 10.17 Hz |
| Channels | 48 pairs | 20 pairs over both motor cortices |
| Runs | 1–3 per subject | 3 sessions on different days, 3 randomised runs each |
| Finger order | T I M R L, ×3, **identical in every run and every subject** (40/40 runs checked) | Pseudo-random, carry-over balanced |
| What it can test | Rest vs tap, run-to-run transfer; finger schemes only as an order-confounded upper bound | All label schemes without the predecessor shortcut, within one subject; online runs |

#### What the order means

- **Scout's finger-level scores are an upper bound, not a finger result.** Every run uses the
  same order, so the previous finger predicts the current one, and a held-out run rewards that
  predecessor shortcut as much as a training run does. M9's "which finger" result may be partly
  or entirely the shortcut. Scout still runs every label scheme, for three reasons: it has 24
  subjects; Khan 2021 used this same dataset, so measuring the shortcut here bears directly on
  its finger accuracy; and its score against the own recording shows how much the shortcut adds.
  The rules that keep it honest:
  - Report Scout's L2–L4 apart from the own recording's, labelled "fixed order", never pooled
    with it and never as the RQ1 answer.
  - Pair every Scout finger number with its **pre-onset null** (the same model on −5…0 s, before
    the current finger starts). A null above chance is the shortcut, measured.
  - Name it as a main limitation, in Methods (the dataset paragraph) and in Limitations.
  - Until the own recording is in, Scout's finger numbers stay a placeholder result: the
    granularity answer waits for a varied order. Even then it rests on one subject, so the paper
    states it as a within-subject result.

### On hold: Sport2

Sport2 (20 subjects, NIRSport2, 5 rotated rounds in one run) is out of the plan until its marker
timing is resolved. Its authors have not replied.

- **The problem.** All 20 subjects have the same whole-second onsets, the first trigger is on
  sample 0, and the tapping HbO peaks early ([sanity run](../docs/development/experiments/sanity-run.md)).
- **What a timing check found (2026-11, not a record).** The markers look about 2.3 s late, by the
  same amount in every subject: the files start about 2.3 s into the 560 s protocol. Three signs
  agree. In the 7 subjects whose gyroscope follows the tapping, motion stops 7.7–8.4 s after the
  labelled onset, not at 10 s. 14 of 20 files are 555–559 s long (median 2.35 s short). The group
  HbO peak is 3.4 s against 5.1 s on finger-tapping-2025 with recorded triggers. The fix would be
  to shift every onset by about −2.3 s, not to trim the runs.
- **Still open.** The gyroscope can't tell a 2.3 s shift from 22.3 s (the design repeats every
  20 s), and a 20 s error would label every tap as the previous finger. The lengths rule that out
  for 14 subjects only; Sub4, Sub12 and Sub18 have neither a usable gyroscope nor a normal length.
  The 0.3–0.5 s reaction time is assumed.
- **What brings it back.** The authors confirm the offset (for instance a lead-in in their
  stimulus program before the start trigger), or the shift is applied and checked: the gyroscope's
  motion end lands near 10 s and the group HbO peak near 5 s.
- **What it would add.** Finger schemes on 20 subjects with a rotated order; round 4 against
  round 5 as a predecessor test (round 5 breaks the order); rest-vs-tap transfer across devices; a
  confirmatory test of the quality result. Splits: develop on rounds 1–2 → round 3, test on
  rounds 1–3 → rounds 4–5. The inclusion rule keeps 13 of 20. Its test rounds always come last,
  so fatigue and drift are confounded with "test".

### What your own results already show

The numbers are in the records; this section only states what they show.

- **Subjects differ far more than models do** for rest vs tap on Scout
  ([M9](../docs/development/experiments/classifier-comparison.md), [run to run](../docs/development/experiments/run-to-run.md)).
- **The TS_INSPIRED preset differs from REFERENCE by less than the paired spread**
  ([M10.4](../docs/development/experiments/preset-comparison.md)).
- **Rest decay**: mean rest HbO is negative (the previous tap decaying), so rest vs tap partly
  learns "rising vs falling" ([limitations](../docs/development/experiments/limitations.md)).
- **The label delay sets the lag.** Models trained to name the class D s before a window's end
  switch about D s after each onset, which the trial-locked mean penalises. The records use
  D = 0 as the baseline.

The first finding is a result in itself: under honest evaluation, the choice of classifier hardly
matters. The paper should measure that properly (paired per-subject tests), not hide it.

## Research questions and experiments

All of these use the current pipeline and the experiment tools in `tools/experiments/` (documented in `docs/development/tools.md`): label schemes, subjects and inclusion,
splits, batch scoring with session replays, the sweep and its selection, statistics, and the
records and the paper's numbers.

### RQ1: Label granularity, the main axis

The label schemes run from coarse to fine:

| Scheme | Classes (chance) | Dataset |
|---|---|---|
| L1 | rest vs tap (50%) | Both |
| L2 | rest / thumb / other finger (33%) | Both; Scout as an upper bound |
| L2b | thumb vs other, tap trials only (50%) | Both; Scout as an upper bound |
| L3 | rest / thumb / index–middle / ring–little (25%) | Both; Scout as an upper bound |
| L4 | index–middle vs ring–little, tap trials only (50%) | Both; Scout as an upper bound |

- **Every scheme runs on both datasets.** On Scout, L2–L4 are labelled "fixed order", reported
  with their pre-onset null and kept apart from the own recording
  ([what the order means](#what-the-order-means)). The granularity answer rests on the own
  recording; Scout's gap above it estimates what the shortcut adds.
- For each scheme, compare a **flat** classifier with a **hierarchical** one (P(tap), then
  P(thumb | tap), and so on).
- Always report the *finger-only* part on tap trials. The rest class can carry the whole margin
  above chance in L2 and L3.
- Class balance matters for L2 and L2b: thumb has 3 calibration trials against 12 for "other".
  Use balanced accuracy and class weights, and say how many trials each class has.
- The question the paper answers: **at which granularity does information above chance stop?**
  Ejaz 2015 predicts thumb vs other survives and ring vs little does not.

### RQ2: Time, the real-time axis

- **Trial-locked curves**: balanced accuracy at t = 1…15 s after onset, one line per scheme or
  model, with chance and a confidence band. This is the signature figure.
- **Latency metrics**: time to first sustained correct decision, the app's switch delay (Cui's
  onset delay, now on 24 subjects).
- Optional: a simple threshold-based dynamic stopping rule, tuned on the calibration data. No
  fNIRS precedent was found, so this is a genuine extension.

### RQ3: The cost of being causal

Run the same features and model under three regimes:

1. Fully causal, chronological, replayed. This is your number.
2. Zero-phase filtering (`sosfiltfilt` on the whole run), otherwise identical.
3. Randomised k-fold over windows.

The differences quantify the inflation in literature such as Khan 2021. They are the fNIRS
analogue of Schroeder 2025. Expect regime 2 to look best at *early* t, because zero-phase filters
leak the peak backwards in time. This is a high-value, low-effort experiment: no fNIRS
quantification was found.

### RQ4: Preprocessing sweep

The axes, their values and their sources are in the [sweep plan](sweep-plan.md#what-is-tuned).

- **Axes**: filter family (Butterworth, moving average, EMA), order, low-pass cutoff (0.1–1 Hz),
  high-pass versus linear detrend, HbO / HbR / both, and the REFERENCE vs TS methods.
- **Bad-channel handling** is an axis too: the SCI and CV thresholds, and what a bad pair becomes
  (mean-imputed, as now; dropped from the model; or the subject excluded above some fraction).
  FRESH found bad-data handling to be one of the largest sources of variability between teams.
- **Feature axes**: window length, feature set, the number of features kept (`select_best`'s
  `count`), and the temporal resolution of the window. The new third-means are a 3-segment version
  of Cui's signal history. Treat the number of segments as one parameter (1 = mean, 3 = thirds,
  10 = about one value per second) rather than adding more named features. For a linear model,
  mean and slope are nearly linear combinations of the segment means, so the sweep can show
  whether they still add anything.
- **Outputs**: balanced accuracy at a pre-registered t (e.g. 6 s), plus the filter's **group delay**,
  computed from the frequency-response code you already have.
- **The figure**: accuracy against group delay, one point per pipeline. It shows whether accuracy
  and latency trade off, and where the good settings sit.
- **The sweep is also the tuning step.** It runs *before* RQ1 and RQ2, and their reported
  numbers come from the configuration it selects. See
  [selection without test leakage](#selection-without-test-leakage).
- **As a result in its own right**, report the spread of held-out scores over every
  configuration, labelled post hoc. It shows how much preprocessing matters. The headline numbers
  are only the selected configuration's.

### RQ5: Confound controls

These are what make the numbers believable.

- **Rest decay**: compare rest windows starting at 0 s with later starts (e.g. 4 s). Also use
  clean rest from the initial and final rests.
- **Predecessor shortcut**: a *pre-onset null* (the same model on −5…0 s) for every finger-level
  number on Scout; above chance means the decoder is reading carry-over. A predecessor-only null
  is trivially perfect on Scout (the order is fixed), so it applies only to the own recording,
  where it should sit at chance.
- **Systemic physiology**: check whether the decoder weights favour contralateral (C3) channels,
  and compare with and without a global or PCA component fitted on calibration rest.

### RQ6: Models and transfer (secondary)

- **Models**: shrinkage LDA, logistic regression, linear SVM, XGBoost, Riemannian tangent space
  and MiniRocket. Compare them by **paired per-subject differences**, with corrections for multiple
  comparisons.
- **Transfer**: rest vs tap trained on Scout and tested on the own recording (NIRSport2: 20
  matched channels, a common rate), and cross-subject versus within-subject (BenchNIRS's "generalised" vs "personalised").
- **Out of scope**: foundation models (MtReNIRS, Timestral). They belong in a follow-up paper. In
  this one, a single sentence in Future work is enough.

### Selection without test leakage

The goal is numbers that are both optimal and fair. "Optimal" means the best configuration
(preprocessing, features, hyperparameters, model) is the one reported. "Fair" means the reported
test data played no part in choosing it. The full rule, with its reasons and sources, is in the
[sweep plan](sweep-plan.md#data-policy-choices-never-see-the-reported-test).

- **What is selected**: one configuration for all subjects per label scheme and model, and one
  across models, scored over the whole time curve by the **mean balanced accuracy over
  t = 1–10 s** (the area under the F3 curve divided by its length). It rewards pipelines that are
  right early, which is what real-time use needs. Selecting a separate configuration for every t
  multiplies the comparisons; do it only as an ablation.
- **The label delay D is part of the configuration** and is swept with the rest (0–4 s).
- **Develop on separate data, test once.** Every choice is made on development splits that share
  nothing with the reported test. The test is scored once, after the choice is committed, so
  development scores can be looked at and the grid rerun as often as needed. On
  finger-tapping-2025, development is run 1 → 3 and run 3 → 1 of the 16 subjects with three runs;
  the test is run 1 → 2 of all 22, the run-to-run split. A subject's objective is averaged over
  its two splits, then over subjects.
- **Select across subjects, not within one.** Within a single subject, a few trials per fold would
  mostly fit noise; the choice rests on all 16 subjects' splits instead.
- **All subjects inform the choice**, whatever their signal quality. Inclusion decides only what is
  reported: the six included subjects as the headline, all 22 as secondary.
- **Within-subject hyperparameters** that a model fits itself (shrinkage, regularisation) are
  tuned inside the calibration data, leaving out one group of trials at a time, as the model's own
  fitting.
- **Same budget for every model.** Each model gets a search grid of comparable size. Otherwise
  the model with the biggest grid wins by searching more, not by being better (BenchNIRS).
- **The same procedure for the RQ3 regimes.** The zero-phase and random k-fold regimes are tuned
  the same way, so the inflation they show isn't a tuning difference.
- **The own recording**: develop on session 1 → 2, test on sessions 1–2 → session 3. The
  configuration chosen on finger-tapping-2025, unchanged, is its confirmatory test.
- **Not allowed**: picking the best configuration by its test score and reporting that score.
  With about ±6 pp of uncertainty per comparison, the best of many configurations is inflated by
  chance alone (the winner's curse).
- **Replaced: nested leave-one-subject-out**, the earlier rule. It gives each subject its own
  configuration and is fair only when the sweep runs once without looking at the results.

### Signal quality: a cheap, real-time result

In the [run-to-run check](../docs/development/experiments/run-to-run.md), subjects with few bad
pairs score higher on the mean over t = 1–10 s and at 6 s, but not at 3 or 10 s. The quality flags
are known at the end of the baseline, before any classification. So a real-time system can tell, before it starts, whether
to expect it to work for this person.

- **Question**: does baseline quality (bad pairs, mean SCI, quality of the contralateral C3 pairs)
  predict a subject's held-out accuracy?
- **Exploratory on finger-tapping-2025**, where it was found. A confirmatory test needs a second
  multi-subject dataset; the own recording has one subject, so with Sport2
  [on hold](#on-hold-sport2) the result stays exploratory and the paper says so.
- **Use fractions, not counts.** finger-tapping-2025 has 48 pairs and the NIRSport2 montage 20,
  so "2 bad pairs" means a different thing on each.
- **One figure or one sentence**: accuracy against bad-pair fraction.

**Statistical power.** Two different limits apply:

- **Paired model differences across subjects are well resolved.** The paired LDA–SVM
  difference varies little across subjects ([run to run](../docs/development/experiments/run-to-run.md)), so differences of a few
  points are detectable for rest vs tap.
- **Single scores per subject are not.** A subject's score rests on one test run of about 30
  trials. For finger-level tasks Scout's held-out run has 15 tap trials (3 per finger), so a
  single subject's score is uncertain by about ±15 pp or more. A subject below chance is within that
  noise, so it doesn't necessarily point to an error.

Models differ less than subjects in every comparison so far. That is why RQ1–RQ4 are better
headline material than "model X beats model Y".

## Recommended paper structure

The page budget is the same (5 pages, IEEE two-column). Compared with the README's template,
Methods splits into *pipeline* and *evaluation design*, and Results is organised by research
question.

**Working title:** *What and when can a causal fNIRS pipeline decode? A real-time evaluation of
motor classification on existing finger-tapping data.*

### I. Introduction (~0.6 page)

- **Motivation**: fNIRS BCIs need decisions within seconds. Published accuracies come from
  offline, zero-phase and often unsplit analyses.
- **Prior work, woven in**: the real-time systems row (Turbo-Satori, Robinson, Cui), the honest
  evaluation row (BenchNIRS, Schroeder, Yücel) and the finger row (Khan 2021, Hong & Zafar),
  using the contrast with Khan's always-rest floor.
- **Gap**: nobody measures accuracy against time since onset, across label granularities, under a
  pipeline that is provably causal.
- **Contributions** (3–4 bullets):
  1. A causal pipeline whose offline replay equals live processing, with the evaluation harness.
  2. Accuracy-vs-time curves for rest/tap through rest/thumb/other and finer schemes, on 24
     subjects (fixed order, with the shortcut measured) and one designed recording (balanced
     order).
  3. A measurement of how much zero-phase filtering and random k-fold inflate accuracy.
  4. Confound controls: rest decay, predecessor and pre-onset nulls.

### II. Data and real-time pipeline (~0.9 page)

- **A. Datasets.** One table, the dataset table above in compressed form. Two or three sentences
  on the finger order: Scout's is fixed, so its finger-level scores are an upper bound that may be
  the predecessor shortcut; the own recording's balanced order removes it.
- **B. Pipeline.** One figure, a strip diagram: raw → OD → MBLL → causal filter → window → features
  → classifier, with each stage's group delay written on it. State that all processing is causal
  and that offline replay equals live processing, and cite the processing latency per sample (a
  BCI reporting convention). Quality flags are frozen at baseline end. Name the software.
- **C. Label schemes.** One small figure: the L1–L4 tree.

### III. Evaluation design (~0.6 page)

This is the methods core of a data-science paper.

- **Split**: Scout train on run 1, test on run 2; own recording train on sessions 1–2, test on
  session 3.
- **Selection**: one configuration for all subjects, chosen on development splits (run 1 → 3 and
  3 → 1) and tested once on run 1 → 2, with the same search budget for every model.
  Model-internal regularisation is tuned inside calibration, leaving out one group of trials at a
  time.
- **Decision time**: trial-locked, t since onset.
- **Metrics**: balanced accuracy, finger-only accuracy, time to first sustained correct
  decision, κ or ITR for one headline number.
- **Nulls and statistics**: pre-onset and predecessor-only nulls; permutation tests; Wilcoxon
  for paired model comparisons; Holm correction within each family; bootstrap confidence intervals; analytic chance.
- **Comparison regimes for RQ3**: zero-phase and random k-fold.

### IV. Results (~1.6 pages)

1. **What and when** (signature figure): balanced accuracy against t, one panel per label scheme,
   chance dashed; in the finger panels, the own recording as a solid line and Scout as a dashed
   "fixed order" line with its pre-onset null. Answers RQ1, RQ2 and the predecessor
   control at once.
2. **The cost of causality**: one table or a grouped bar chart. Causal chronological against
   zero-phase against random k-fold, at t = 3, 6 and 10 s.
3. **Preprocessing**: one scatter of accuracy against group delay over the sweep, with the
   presets highlighted.
4. **Subjects vs models**: a per-subject strip plot (models in columns, subjects as joined
   dots). It shows that subject spread dwarfs model differences. One sentence of paired
   statistics.
5. **Rest-decay control**: one sentence plus a number, or folded into figure 1.
6. **Confusion matrix**: only if space allows, for L2 at the chosen t.

### V. Discussion and conclusion (~0.6 page)

- Compare your numbers with Khan 2021 (and why they differ), BenchNIRS's Bak numbers and Cui's
  latencies. **Khan 2021 used this same dataset**, with its fixed finger order. So Scout's
  pre-onset null and its gap above the own recording bear directly on Khan's 77%: they show how
  much of a finger score on this data the order alone can give. Phrase it as a fact about the
  data, not as blame (same lab).
- What the granularity curve says about somatotopy at 3 cm spacing (Ejaz).
- **Limitations**: no short channels; template positions; a fixed sequence shared by all
  subjects; small test sets. **The main one for RQ1**: Scout's fixed finger order, so its
  finger-level scores can be the predecessor shortcut. State how far its pre-onset null sits
  above chance, and that the granularity conclusion rests on one subject with a balanced order.
- **Future work**, one sentence: pretrained fNIRS encoders and dynamic stopping.

### References (~0.5 page)

About 20. Add to the README's list: Lührs & Goebel 2017, Ortega-Martinez 2022, the FRESH paper
(Yücel 2025), Mumford 2014, Hong, Naseer & Kim 2015, the MOABB pseudo-online paper and one
dynamic-stopping reference.

### What to cut if 5 pages is too tight

Keep RQ1+RQ2 (figure 1), RQ3 (the cost of causality) and the controls. Shrink the preprocessing
sweep to one sentence and one number, and move it to a second paper or an appendix. A montage
figure and a topographic map earn less space here than in a neuroscience paper. Put the montage
into the dataset table ("20 pairs, C3/C4, 3 cm, template positions").

## Order of work

1. *Done.* Restore a batch runner on the dataset-owned layout.
2. *Done.* Build the evaluation harness: trial-locked t-curves, round 4/5 split,
   statistics, and the nested leave-one-subject-out selection.
3. *Done ([sanity run](../docs/development/experiments/sanity-run.md)): the harness holds; Sport2's
   markers are in doubt, so it is left out for now.* **Sanity run, not reported**: shrinkage LDA on the current features, all label schemes. It
   checks the harness, the onset alignment (an HbO peak at about 5–7 s) and the session equality
   check before a sweep multiplies any bug. Pre-onset accuracy is not expected at chance: before
   onset the signal shows the previous trial, so L1 (rest and tap alternate) should fall *below*
   chance, and Sport2's fixed order can push finger schemes *above* it. Report that as the
   predecessor confound, not as a bug.
4. **Sweep and selection** (RQ4, RQ6): preprocessing × features × hyperparameters × models,
   chosen on run 3 and tested once on run 1 → 2 ([sweep plan](sweep-plan.md)). The tools refuse
   two kinds of grid: delays that aren't whole steps apart (at a 1 s step, D = 4.5 and 5 s
   together), and steps over 1 s.
5. **RQ1+RQ2** with the selected configurations: figure 1 as reported.
6. RQ3 regimes, each tuned the same way: zero-phase, random k-fold, and the online runs.
7. Timestral and MtReNIRS side experiments, as time allows.

In parallel, in the lab: the LSL pilot, the stimulus script and the
[own recording](own-recording-protocol.md) sessions.

**Experiments don't wait for the other datasets.** RQ1–RQ4 run now on finger-tapping-2025 alone,
so the analysis and the recording proceed in parallel. Sport2 is [on hold](#on-hold-sport2).
Each experiment is built so that the own recording (and Sport2, if it comes back) is one more
dataset entry, not new code: a launcher lists its datasets, and each says how its splits are cut
and which label schemes it can test. Records, the evidence map and the paper fill in
finger-tapping-2025's numbers and keep a placeholder for the own recording, filled in for the
final paper. The exception is an experiment that mainly validates on the own recording, such as the
confound controls its design handles (RQ5); it waits for the data.

## Corrections for the library README

- The README's structure assumes 5-finger early decision ("blocks 4 and 5", "fingers for
  prosthetics"). Re-aim it at label granularity. The round 4/5 analysis applies to Sport2 only, which is
  [on hold](#on-hold-sport2).
- When citing Khan 2021's 77%, add its majority-class floor (≈0.57–0.59, from its own SVM row)
  and its zero-phase filtering.

## Sources

The citable versions are in [references.bib](references.bib); what each one supports is in the
[evidence map](evidence-map.md#literature-claims). The links below are where they were found.

- Library PDFs: Yücel et al. 2021; Naseer & Hong 2015; Benerradi et al. 2023 (BenchNIRS); Cui,
  Bray & Reiss 2010 (PLoS ONE); Robinson et al. 2016; Khan et al. 2021 (*Sensors* 21:7943).
- [FRESH: fNIRS reproducibility varies with data quality, analysis pipelines, and researcher experience (2025)](https://researchonline.ljmu.ac.uk/id/eprint/27017/)
- [Turbo-Satori (Lührs & Goebel 2017)](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC5629919/)
- [Multivariate Kalman filter regression for real-time fNIRS classification (2022)](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC9174890/)
- [Mumford, Davis & Poldrack 2014, study design and single-trial MVPA](https://dblp.uni-trier.de/rec/journals/neuroimage/MumfordDP14.html)
- [Pseudo-online framework for BCI evaluation: a MOABB perspective](https://arxiv.org/pdf/2308.11656)
- [Bayesian dynamic stopping for evoked-response BCI (Ahmadi et al. 2024)](https://frontiersin.org/journals/human-neuroscience/articles/10.3389/fnhum.2024.1437965/full)
- [BCI-Utility metric for asynchronous P300 BCIs (Ma et al. 2023)](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10681042/)
- Everything else (Schroeder 2025, Ejaz 2015, Hong & Zafar 2018, Hong, Naseer & Kim 2015,
  Tachtsidis & Scholkmann 2016, Barker 2016, Näher 2025) is cited with links in the
  [modeling report](library/fNIRS%20finger%20tapping%20modeling.md).
