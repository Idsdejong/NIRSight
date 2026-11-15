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


## Contributions

| ID | Claim | RQ | Evidence | Status | Finding |
|---|---|---|---|---|---|
| C1 | A causal pipeline whose offline replay equals live processing, with the evaluation harness | — | [M10.4 validation](../docs/development/experiments/preset-comparison.md), [reference run](../docs/development/experiments/reference-run.md), own-recording online runs | Offline: verification. Online: planned | Saved-model predictions equal batch exactly across five chunking patterns. Not yet tested on a live stream. |
| C2 | Accuracy-vs-time curves across label granularities, on finger-tapping-2025 (fixed order, shortcut measured) and the own recording (balanced order) | RQ1, RQ2 | — | Planned | |
| C3 | How much zero-phase filtering and random k-fold inflate accuracy | RQ3 | — | Planned | |
| C4 | Which preprocessing choices matter, for accuracy and for latency | RQ4 | [M10.4](../docs/development/experiments/preset-comparison.md) | Verification | For rest vs tap, REFERENCE and TS_INSPIRED differ by less than their paired spread. |

## Figures and tables

| ID | Element | Section | Evidence | Status | Finding |
|---|---|---|---|---|---|
| T1 | Datasets: subjects, device, rate, channels, runs, finger order | II.A | Dataset docs; order checked in every `events.tsv` | Done | finger-tapping-2025 uses one fixed order for every subject (40/40 runs). Sport2 is on hold (marker timing). |
| F1 | Pipeline strip with each stage's group delay | II.B | `processing/frequency_response.py` | Planned | |
| F2 | Label-scheme tree (L1–L4) | II.C | [Paper plan, RQ1](paper-structure.md) | Planned | |
| F3 | Balanced accuracy against time since onset, one panel per label scheme | IV.1 | — | Planned | |
| T2 | Causal vs zero-phase vs random k-fold, at t = 3, 6, 10 s | IV.2 | — | Planned | |
| F4 | Accuracy against group delay over the preprocessing sweep | IV.3 | — | Planned | |
| F5 | Per-subject scores per model (joined dots) | IV.4 | [Run to run](../docs/development/experiments/run-to-run.md), [M9](../docs/development/experiments/classifier-comparison.md) | Verification | Subjects differ far more than models do. |

## Result claims

| ID | Claim | RQ | Evidence | Status | Finding |
|---|---|---|---|---|---|
| R1 | Under honest evaluation, models can't be told apart for rest vs tap | Models | [Run to run](../docs/development/experiments/run-to-run.md), [M9](../docs/development/experiments/classifier-comparison.md) | Verification | ⚠ Holds for the linear models only: LDA and the SVM can't be told apart, but XGBoost scores lower in both records (uncorrected). |
| R2 | Baseline signal quality predicts held-out accuracy | Quality | [Run to run](../docs/development/experiments/run-to-run.md) | Exploratory | Subjects with few bad pairs score higher on the mean over t = 1–10 s and at 6 s, not at 3 or 10 s. It isn't shown to be causal: some subjects with many bad pairs score high, and the lowest-scoring subject has fewer than most. Confirm on another dataset with the predictor fixed first. |
| R3 | Rest vs tap is decodable well above chance under causal processing | RQ1 | [Run to run](../docs/development/experiments/run-to-run.md) | Verification | ⚠ Holds on the mean over t = 1–10 s, for the six included subjects and for all 22, but every block lasts 10 s, so the score can't separate the response from the blocks' fixed timing ([limitations](../docs/development/experiments/limitations.md)). At t = 10 s it is at chance, since that is the next onset. |
| R4 | Rest decay inflates rest-vs-tap scores | Discussion | [Limitations](../docs/development/experiments/limitations.md) | Verification | Mean rest HbO is negative: the previous tap decaying. Removed by design in the own recording (cued rest). |
| R5 | Scout's finger-level scores are an order-confounded upper bound | Methods, limits | T1 | Done | Same order in every run, so a held-out run rewards the predecessor shortcut. M9's which-finger score isn't evidence of finger information. Every scheme still runs on Scout, labelled "fixed order", with its pre-onset null, apart from the own recording; a main limitation of RQ1. Khan 2021 used this same dataset. |
| R6 | Thumb vs other carries information; finer groups carry less | RQ1 | — | Planned | Prediction from Ejaz 2015 (L11). |
| R7 | Zero-phase filtering inflates early-t accuracy most | RQ3 | — | Planned | Expected: zero-phase filters move the response peak earlier in time. |

## Method choices

| ID | Choice | Justification | Status |
|---|---|---|---|
| M1 | Subject inclusion: at most 2 pairs flagged bad (SCI < 0.6 or CV > 15 % over the baseline) in each run used (3 or more excludes the subject) | Fixed in advance; replicable from the program's quality flags. Reported with the number excluded. | Fixed |
| M2 | Features: mean, slope, peak, minimum, means of the window's thirds; HbO and HbR | L13, L14, L1–L3; own reasoning N1, N2 | Fixed |
| M3 | Models: shrinkage LDA, linear SVM, XGBoost (others from literature as added) | L5, L13 | Fixed |
| M4 | Selection: one configuration for all subjects, chosen on development splits that share nothing with the reported test (finger-tapping-2025: run 1 → 3 and 3 → 1 of the 16 with three runs), then the test scored once (run 1 → 2, all 22); the same budget per model; objective the mean balanced accuracy over t = 1–10 s | L5, L7; [sweep plan](sweep-plan.md#data-policy-choices-never-see-the-reported-test) | Fixed |
| M5 | All processing causal; everything learned is fitted on training data only | L4 | Fixed |
| M6 | Feature selection inside the estimator (`select_best`), fitted on training windows | L4 | Fixed |

## Literature claims

| ID | Claim | Used in | Key | Checked |
|---|---|---|---|---|
| L1 | Signal history, HbO + HbR and more channels together cut onset delay from 4.8 to 2.4 s and added 7.7 points (rest vs finger tapping, 6 subjects, linear SVM). The gain stops at about 1 s of history; derivatives add nothing. | Intro, M2 | `cui2010speeded` | ✓ |
| L2 | HbO + HbR together added 2.4 points over either alone, helping in 2 of 6. HbT was worst; CBSI only matched HbO. | M2 | `cui2010speeded` | ✓ |
| L3 | Adding channels by CNR peaked at 9 channels for one participant, then declined. | M6 | `cui2010speeded` | ✓ |
| L4 | Everything learned, including filters, the GLM and channel selection, must stay inside the training set. | M5, M6 | `yucel2021best` (§3.6.10) | ✓ |
| L5 | Strict evaluation lowers published numbers: 70.4 % reported on Bak 2019 against 44.4 % within-subject under BenchNIRS. LDA wins or ties. | Intro, M3 | `benerradi2023benchnirs`, `bak2019dataset` | ✓ |
| L6 | Window length matters: on Bak 2019 (chance 33.3 %), unseen-subject accuracy reached 51.8 % at best on full epochs and 42.7 % with 2 s sliding windows. | RQ2 | `benerradi2023benchnirs` | ✓ |
| L7 | Randomised k-fold inflates accuracy by up to 30.4 pp over pseudo-online (74 participants); leave-one-block-out matches pseudo-online. | Intro, RQ3 | `schroeder2025evaluation` | Excerpt |
| L8 | Offline and pseudo-online evaluation rank algorithms differently. | RQ3 | `carrara2024pseudoonline` | Excerpt |
| L9 | Khan 2021 filtered with `filtfilt` and Savitzky–Golay, reported no train/test split, used HbO only and plain accuracy. SVM and ANN sit at 0.57–0.60, close to always predicting rest. | Intro, Discussion | `khan2021fingers` | ✓ |
| L10 | A subject-independent model trained on 4 participants classified executed movement at 80 % online in new participants, with 12 features chosen by mutual information. | Intro, M6 | `robinson2016realtime` | ✓ |
| L11 | Finger representations overlap; the thumb is most distinct, ring and little most similar. | RQ1, Discussion | `ejaz2015hand` | Excerpt |
| L12 | Window placement swung 3-class accuracy from 50 % (0–5 s) to 83.3 % (2–7 s). | RQ2 | `hong2015threeclass` | Excerpt |
| L13 | For LDA, mean + peak was best for mental arithmetic (about 93 %); skewness and kurtosis ranked lowest. | M2 | `naseer2016features` | Excerpt |
| L14 | For executed movements, mean + slope reached 92.4 % for rest vs task; regularised CSP 80.4 % for arm vs hand. | M2 | `buccino2016hybrid` | Excerpt |
| L15 | Turbo-Satori: a real-time GLM by recursive least squares plus SVM classification. | Intro | `luhrs2017turbosatori` | Excerpt |
| L16 | 38 teams on the same data: about 80 % agree at group level; bad-data handling, response modelling and statistics drive the variability. | RQ4, M1 | `yucel2025fresh` | Excerpt; a correction exists |
| L17 | Collinear designs and autocorrelation with structured trial order produce false positives in pattern analysis. | Limits | `mumford2014design` | Excerpt |
| L18 | Task-locked systemic physiology can mimic or mask brain responses. | Limits | `tachtsidis2016false` | Excerpt |
| L19 | A block-diagonal HbO/HbR covariance gave the largest reported gain (65 % vs 42 % on 8 tasks; 96 % vs 78 % on 2; 7 participants; repeated k-fold). | Future work | `naher2025riemannian` | Excerpt; window length and classifier unknown |
| L20 | GLM betas tied with slope in simulation; their 7.4-point gain came from short-channel regression. | M2 | `vonluhmann2020glm` | Excerpt |
| L21 | catch22 is insensitive to a series' mean and spread by design. | M2 | `lubba2019catch22` | Excerpt |
| L22 | The initial dip is promising but unresolved; dip results are offline and from small samples. | RQ2, Discussion | `hong2018initialdip` | Excerpt |
| L23 | Dynamic stopping trades accuracy against decision time in EEG BCIs; utility metrics combine both. | Future work | `ahmadi2024stopping`, `ma2023utility` | Excerpt |
| L24 | A Kalman-filter regression of physiology enables real-time fNIRS classification. | Intro | `ortegamartinez2022kalman`, `barker2016realtime` | Title only |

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
