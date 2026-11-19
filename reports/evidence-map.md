# Evidence map

The bridge between the [paper plan](paper-structure.md), the
[experiment records](experiments/README.md) and the [references](references.bib). Each row is one
element of the paper: a contribution, a figure or table, a result claim, a method choice, or a
literature claim it cites. Each row names its evidence and how far that evidence has come.

**After every experiment:** update the rows it feeds, then re-read the contributions (C rows).
A finding states the claim in words; its numbers live in the linked record. A finding that
contradicts or no longer supports a planned claim is marked ⚠ here, and the outline changes
before the writing does.

**Status:** *planned* (no evidence yet) → *verification* (program checks, not paper input) →
*exploratory* (ran, but not as a committed plan) → *confirmed* (a confirmatory record).
For literature rows: ✓ checked against the paper itself; *excerpt* from search results, the
modeling report or the feature analysis, so check before citing.

Steps are those of the plan's [order of work](paper-structure.md#order-of-work).

## Contributions

| ID | Claim | RQ | Evidence | Status | Finding |
|---|---|---|---|---|---|
| C1 | A causal pipeline whose offline replay equals live processing | — | [M10.4 validation](../docs/development/experiments/preset-comparison.md), [reference run](../docs/development/experiments/reference-run.md), [sanity run](../docs/development/experiments/sanity-run.md); the own recording's live runs (step 6) | Offline: verification. Live: planned | Saved-model predictions equal batch exactly across five chunking patterns, and every replayed session of the sanity run matched. Not yet tested on a live stream. |
| C2 | Accuracy against time since onset for three label granularities, on finger-tapping-2025 (22 subjects; finger schemes as a fixed-order upper bound) and the own recording (random order) | RQ1, RQ2 | Steps 2, 3, 5 | Planned | |
| C3 | How much zero-phase filtering and random k-fold add to a score | RQ3 | Step 4 | Planned | |
| C4 | Which preprocessing, feature and model choices matter, for accuracy and for delay | RQ4 | [RQ4 sweep](experiments/rq4-sweep-finger-tapping.md) (steps 1, 2); step 5; [M10.4](../docs/development/experiments/preset-comparison.md) | Confirmed on finger-tapping-2025; step 5 planned | On the test, the sweep's choice ties the program's default for the 22: the gain seen on development didn't carry over, and the default already sits near the top of the specification curve. The choice reaches that accuracy with a shorter total delay. On development the label delay moved the score most, then the high-pass, the features, spatial PCA and the filter family. The model family matters only at the low end (R1). REFERENCE and TS_INSPIRED differ by less than their paired spread. |

## Figures and tables

| ID | Element | Section | Evidence | Status | Finding |
|---|---|---|---|---|---|
| T1 | Datasets (subjects, device, rate, pairs, runs, order, timing) and the three label schemes | II.A | Dataset notes; order checked in every `events.tsv` | Done for finger-tapping-2025; the own recording planned | finger-tapping-2025 uses one finger order in all 67 runs. |
| F1 | Pipeline strip with each stage's delay | II.B | `processing/frequency_response.py` | Planned | |
| F2 | Balanced accuracy against time since onset (−5 to 10 s), one panel per label scheme: rest vs tap, thumb vs other, index–middle vs ring–little | IV | [RQ4 sweep](experiments/rq4-sweep-finger-tapping.md) (rest vs tap, `curve.csv`); steps 3, 5 | Rest vs tap on finger-tapping-2025: data ready. The rest planned | The chosen configuration's shorter window doesn't make its curve rise sooner than the default's; it is higher from t = 7 s on. |
| T2 | Rest vs tap under causal replay, zero-phase filtering and random k-fold: mean over 1–10 s, 3 s, 6 s | IV | Step 4 | Planned | |
| F3 | The sweep: (a) accuracy against total delay over every configuration; (b) the models, paired against the chosen one | IV | [RQ4 sweep](experiments/rq4-sweep-finger-tapping.md): `specification.csv`, `comparisons.csv` | Data ready; figure not made | (a) Development and test rank the configurations alike, and the default sits near the top. (b) See R1. |
| F4 | System overview: NIRSport2 → Aurora → LSL → the app → classifier output and the BCI (robotic hand); the app's triggers over LSL to Aurora's trigger input and the app; replay into the same session | II.B (P8a) | The program's architecture and lab record | Placeholder; diagram made later | Shows C1 in use: how the program sits between Aurora and a BCI. |

## Result claims

| ID | Claim | RQ | Evidence | Status | Finding |
|---|---|---|---|---|---|
| R1 | Under honest evaluation, models can't be told apart for rest vs tap | RQ4 | [Run to run](../docs/development/experiments/run-to-run.md), [M9](../docs/development/experiments/classifier-comparison.md); [RQ4 sweep](experiments/rq4-sweep-finger-tapping.md) | Confirmed | ⚠ Holds for the linear models and the tuned XGBoost only: on the sweep's test, LDA, the linear SVM and XGBoost can't be told apart from the chosen logistic regression. The Riemannian model and MiniRocket score lower after Holm; the RBF SVM and kNN score lower too, but not after Holm. The claim should read "the linear models and XGBoost can't be told apart". Subjects differ far more than models do. |
| R2 | Subjects with good baseline signal score higher | Subgroup | [Run to run](../docs/development/experiments/run-to-run.md), [RQ4 sweep](experiments/rq4-sweep-finger-tapping.md) | Exploratory | Subjects with few bad pairs score higher on the mean over t = 1–10 s and at 6 s, not at 3 or 10 s. On the sweep's test the six, fixed in advance, score well above the 22 under both the chosen configuration and the default. Against the other 16 under the overall choice: 0.777 against 0.634 on the mean over t = 1–10 s, Mann–Whitney two-sided p = 0.021. This was computed from the committed `selected.csv` on 2026-11-19 with a scratch script, not yet a tool. The test was chosen after the data, so it is exploratory. The paper wants this as a finding: before it goes in, make the test a tool or a line of `paper_numbers`. It isn't shown to be causal: some subjects with many bad pairs score high, and the lowest-scoring subject has fewer than most. There is no second multi-subject dataset to confirm it on, so the paper calls it exploratory. Compare datasets by the fraction of bad pairs, not the count (48 pairs against 20). |
| R3 | Rest vs tap is decodable well above chance under causal processing | RQ1 | [Run to run](../docs/development/experiments/run-to-run.md); [RQ4 sweep](experiments/rq4-sweep-finger-tapping.md) | Confirmed | ⚠ Holds on the mean over t = 1–10 s, for the six with good signal and for all 22, under the default and the sweep's choice alike, but every block lasts 10 s, so the score can't separate the response from the blocks' fixed timing ([limitations](../docs/development/experiments/limitations.md)). At t = 10 s it is at chance, since that is the next onset. |
| R4 | Rest decay inflates rest-vs-tap scores on finger-tapping-2025 | Limits | [Limitations](../docs/development/experiments/limitations.md) | Verification | Mean rest HbO is negative: the previous tap decaying. On the own recording the cued rest removes the decay from the rest class, but the order brings it back: every still follows a tap (R9). |
| R5 | finger-tapping-2025's finger scores are an order-confounded upper bound | RQ1 | T1; [sanity run](../docs/development/experiments/sanity-run.md); step 3 | Done for the order; its size planned | Same order in every run, so a held-out run rewards the predecessor shortcut. M9's which-finger score isn't evidence of finger information. On Sport2's fixed order, L4 was above chance before onset and didn't rise after it: the shape to expect here. Khan 2021 used this same dataset. |
| R6 | Thumb vs other carries information; the finer split carries less | RQ1 | Step 5 | Planned | Prediction from Ejaz 2015 (L11). Rests on one subject. |
| R7 | Zero-phase filtering adds most at early t | RQ3 | Step 4 | Planned | Expected: a zero-phase filter moves the response peak earlier in time. |
| R8 | The sweep's choice holds on timing a model can't predict | RQ4 | Step 5 | Planned | The chosen configuration against the default on the own recording, whose rests are jittered. |
| R9 | Rest vs tap on the own recording is order-confounded: every still follows a tap | RQ1 | [Order confound](experiments/order-confound-own-recording.md) | Exploratory | On eps-finger-tapping-2026, rest vs tap scores 0.61–0.66 before onset. A tap after a still is predicted right before its onset (0.59–0.68), a tap after a tap is at chance. Still against tap after a tap (same previous trial) is 0.57–0.62 before onset and 0.54–0.64 after. A tap after a long rest (≥ 30 s without tapping) reaches 0.91–0.98 at 7–9 s, against 0.66–0.70 after a tap. A GLM puts that tap's HbR response at only about 1.2× a tap after a tap; the rest of the gap is overlap with the previous response (scratch, not yet a tool). Candidate for F2's own-recording panel (pre-onset part, matched control) and the discussion, beside R5: back-to-back commands are the realistic BCI case. Rerun with the paper's rest class (still + late rest). |

## Method choices

| ID | Choice | Justification | Status |
|---|---|---|---|
| M1 | Reported subjects: all 22 with two runs as the primary result; next to them the six with good signal, at most 2 pairs flagged bad (SCI < 0.6 or CV > 15 % over the baseline) in each run used | The rule was fixed in advance and is replicable from the program's quality flags. With n = 6 a Wilcoxon test can't survive Holm, so the tests run on the 22. | Fixed |
| M2 | Features: a sweep axis (mean, slope, peak, minimum, variance, skewness and kurtosis, segment means; HbO, HbR, both, HbT) | L1–L3, L13, L14; N1, N2; [sweep plan](sweep-plan.md#input) | Fixed |
| M3 | Models: eight, compared in the sweep only | L5, L13, L19; [sweep plan](sweep-plan.md#models) | Fixed |
| M4 | Selection: one configuration for all subjects, chosen on rest vs tap on development splits that share nothing with the reported test, then the test scored once; used unchanged for every scheme, regime and dataset | L5, L7; [sweep plan](sweep-plan.md#data-policy-choices-never-see-the-reported-test) | Fixed |
| M5 | All processing causal; everything learned is fitted on training data only | L4 | Fixed |
| M6 | Feature selection inside the estimator (`select_best`), fitted on training windows | L4 | Fixed |
| M7 | RQ3 regimes use the chosen configuration, not retuned | One change at a time; the result is a lower bound | Fixed |
| M8 | Reported label schemes: L1, L2b and L4, each with a chance level of 50 %; curves from −5 to 10 s, the part before onset as the control, computed offline on every window (the app predicts only during trials) | In L2 and L3 the rest class can carry the margin; before onset no response to the current trial exists | Fixed |

## Literature claims

| ID | Claim | Used in | Key | Checked |
|---|---|---|---|---|
| L1 | Signal history, HbO + HbR and more channels together cut onset delay from 4.8 to 2.4 s and added 7.7 points (rest vs finger tapping, 6 subjects, linear SVM with a causal EMA filter, first half against second half). The gain stops at about 1 s of history; derivatives add nothing. | Intro, M2 | `cui2010speeded` | ✓ |
| L2 | HbO + HbR together added 2.4 points over either alone, helping in 2 of 6. HbT was worst; CBSI only matched HbO. | M2 | `cui2010speeded` | ✓ |
| L3 | Adding channels by CNR peaked at 9 channels for one participant, then declined. The ranking appears to use the whole recording, which L4 would put inside training. | M6 | `cui2010speeded` | ✓ |
| L4 | Everything learned, including filters, the GLM and channel selection, must stay inside the training set. | M5, M6 | `yucel2021best` (§3.6.10) | ✓ |
| L5 | Strict evaluation lowers published numbers: 70.4 % reported on Bak 2019 against 44.4 % within-subject under BenchNIRS. LDA wins or ties. BenchNIRS calls within-subject results "personalised" and cross-subject ones "generalised". | Intro, M3 | `benerradi2023benchnirs`, `bak2019dataset` | ✓ |
| L6 | Window length matters: on Bak 2019 (chance 33.3 %), unseen-subject accuracy reached 51.8 % at best on full epochs and 42.7 % with 2 s sliding windows. Accuracy correlates with window length at r ≈ 0.8 for motor execution. | RQ2 | `benerradi2023benchnirs` | ✓ |
| L7 | Randomised k-fold inflates accuracy by up to 30.4 pp over pseudo-online (74 participants); leave-one-block-out matches pseudo-online. | Intro, RQ3 | `schroeder2025evaluation` | Excerpt |
| L8 | Offline and pseudo-online evaluation rank algorithms differently. | RQ3 | `carrara2024pseudoonline` | Excerpt |
| L9 | Khan 2021, on finger-tapping-2025: XGBoost 77 % for 6 classes, HbO only, 10 s windows. It filtered with a 4th-order Butterworth band-pass (0.01–0.15 Hz) through `filtfilt` and a Savitzky–Golay filter, both zero-phase, reported no train/test split and used plain accuracy. SVM and ANN sit at 0.57–0.60, close to always predicting rest (16 rests against 3 trials per finger in a run), so the 77 % reads against that floor, not 16.7 %. The same OsloMet group recorded the data: phrase it as a fact about method. | Intro, Discussion | `khan2021fingers` | ✓ |
| L10 | A subject-independent model trained on 4 participants classified executed movement (left vs right hand) at 80 % online in new participants, with 12 features chosen by mutual information. It retrained after each run, and its offline detrending (wavelet-MDL) is retrospective. | Intro, M6 | `robinson2016realtime` | ✓ |
| L11 | Finger representations overlap; the thumb is most distinct, ring and little most similar. | RQ1, Discussion | `ejaz2015hand` | Excerpt |
| L12 | Window placement swung 3-class accuracy from 50 % (0–5 s) to 83.3 % (2–7 s). | RQ2 | `hong2015threeclass` | Excerpt |
| L13 | For LDA, mean + peak was best for mental arithmetic (about 93 %); skewness and kurtosis ranked lowest. | M2 | `naseer2016features` | Excerpt |
| L14 | For executed movements, mean + slope reached 92.4 % for rest vs task; regularised CSP 80.4 % for arm vs hand. | M2 | `buccino2016hybrid` | Excerpt |
| L15 | Turbo-Satori: a real-time GLM by recursive least squares plus SVM classification, shown on left vs right finger tapping. | Intro | `luhrs2017turbosatori` | Excerpt |
| L16 | 38 teams on the same data: about 80 % agree at group level and fewer at individual level; bad-data handling, response modelling and statistics drive the variability. It concerns group-level GLM inference, not decoding. | Intro, RQ4, M1 | `yucel2025fresh` | Excerpt; a correction exists |
| L17 | Collinear designs and autocorrelation with structured trial order produce false positives in pattern analysis. | Limits | `mumford2014design` | Excerpt |
| L18 | Task-locked systemic physiology can mimic or mask brain responses. finger-tapping-2025 has no short channels. | Limits | `tachtsidis2016false` | Excerpt |
| L19 | A block-diagonal HbO/HbR covariance gave the largest reported gain (65 % vs 42 % on 8 tasks; 96 % vs 78 % on 2; 7 participants; repeated k-fold). | M3 | `naher2025riemannian` | Excerpt; window length and classifier unknown |
| L20 | GLM betas tied with slope in simulation; their 7.4-point gain came from short-channel regression. | M2 | `vonluhmann2020glm` | Excerpt |
| L21 | catch22 is insensitive to a series' mean and spread by design. | M2 | `lubba2019catch22` | Excerpt |
| L22 | Thumb vs little finger reached 74.9 % at 2.5 s (the library README says 4 s: check), offline and on few subjects. The initial dip is promising but unresolved. | Intro, Discussion | `hong2018initialdip` | Excerpt |
| L23 | Dynamic stopping trades accuracy against decision time in EEG BCIs; utility metrics combine both. | Future work | `ahmadi2024stopping`, `ma2023utility` | Excerpt |
| L24 | A Kalman-filter regression of physiology enables real-time fNIRS classification. | Intro | `ortegamartinez2022kalman`, `barker2016realtime` | Title only |
| L25 | Filters were compared within the GLM, not for decoding. | Intro | `pinti2019filtering` | Excerpt |

### Gap claims

Each was searched on 2026-11-04 without finding an fNIRS study. Re-search before submitting.

| ID | No fNIRS study found that … | Used in |
|---|---|---|
| G1 | measures how much zero-phase filtering inflates decoding accuracy | Intro, C3 |
| G2 | compares pseudo-online and offline evaluation systematically | Intro, C3 |
| G3 | isolates the effect of preprocessing choices on decoding accuracy and latency | Intro, C4 |
| G4 | applies dynamic stopping or evidence accumulation | Future work |
| G5 | reports accuracy against time since onset across label granularities under causal processing | Intro, C2 |

### Weaker evidence (don't cite without reading)

- A 2021 preprint: HbO alone was as informative as HbO + HbR.
- A preprint: ten statistics per channel reached about 97 % for active vs rest (about 96 % with
  subjects held out); slope, maximum and RMS ranked highest.
- A Queen's University thesis: skewness and kurtosis ranked lowest.
- A wrist motor-imagery study: slope beat mean, with LDA.
- A hybrid EEG–fNIRS paper: an HbO−HbR difference signal added 1–4 points.
- Ghalavand et al. 2025, an fNIRS benchmark in interactive gaming.

### Own reasoning (for Methods; not a citation)

| ID | Reasoning |
|---|---|
| N1 | Peak takes the maximum, but HbR falls during activation, so its response extreme is the minimum. |
| N2 | A 0.2 Hz low-pass barely changes the signal within 1 s, so Cui's 1 s history carries little extra. The means of the window's thirds capture the response's shape at the time scale the filter leaves. |
| N3 | 10 s of a 0.2 Hz signal holds about 4 independent samples against 96 channels, so covariance features need longer windows, far fewer channels and strong shrinkage. |
| N4 | 192 features per window against 15 tap and 16 rest blocks per run, and neighbouring windows share 9 of 10 s. More features pay off only with shrinkage, in-fold selection, or pooled subjects. |
