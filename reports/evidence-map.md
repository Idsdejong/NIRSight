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
| C1 | A causal pipeline whose offline replay equals live processing | — | [M10.4 validation](../docs/development/experiments/preset-comparison.md), [reference run](../docs/development/experiments/reference-run.md), [sanity run](../docs/development/experiments/sanity-run.md); a captured run played through LSL into the live path (step 6) | Offline: verification. Live path: planned | Saved-model predictions equal batch exactly across five chunking patterns, and every replayed session of the sanity run matched. Not yet tested on a live stream. The app doesn't save live predictions, so the own recording's sessions can't be compared with their live output; step 6 uses an LSL loopback instead. |
| C2 | Accuracy against time since onset (−5 to 10 s) for four label granularities (L1, L2b, L3b, L3), each read as its rise above its level before onset; on finger-tapping-2025 (22 subjects; finger schemes as a fixed-order upper bound) and the own recording (varied order, leave one run out) | RQ1, RQ2 | Steps 0, 2, 3, 5 | Rest vs tap on finger-tapping-2025: data ready. The rest planned | |
| C3 | What four evaluation shortcuts add to a score: zero-phase filtering, random k-fold, scoring the chosen configuration on the data that chose it, and trial order | RQ3 | Steps 2b, 3, 4, 5; [offline regimes](experiments/offline-regimes-rest-vs-tap.md); [RQ4 sweep](experiments/rq4-sweep-finger-tapping.md); [order confound](experiments/order-confound-own-recording.md) | Zero-phase and k-fold: confirmed. Selection: pre-specified, on data already seen. Trial order: exploratory; finger schemes planned (step 3) | **Random k-fold dominates:** +22.2 pp over causal replay for the 22 (0.673 → 0.895, Holm p < 0.001, every subject gains); with zero-phase filtering as well +23.0 pp (→ 0.903). Zero-phase alone +0.7 pp, not significant, but it moves the curve about 1 s earlier (R7). Selection: +2.5 pp on the 16, CI across 0 (R11). Trial order: rest vs tap is below chance before onset on finger-tapping-2025 and 0.61–0.66 on the own recording (R9). |
| C4 | Which preprocessing, feature and model choices matter, for accuracy and for delay | RQ4 | [RQ4 sweep](experiments/rq4-sweep-finger-tapping.md) (steps 1, 2); step 5; [M10.4](../docs/development/experiments/preset-comparison.md) | Confirmed on finger-tapping-2025; step 5 planned | On the test, the sweep's choice ties the program's default for the 22: the gain seen on development didn't carry over, and the default already sits near the top of the specification curve. The choice reaches that accuracy with a shorter total delay, but its curve doesn't rise sooner (R10). On development the label delay moved the score most, then the high-pass, the features, spatial PCA and the filter family. The model family matters only at the low end: the linear models and XGBoost are enough (R1). REFERENCE and TS_INSPIRED differ by less than their paired spread. |

## Figures and tables

| ID | Element | Section | Evidence | Status | Finding |
|---|---|---|---|---|---|
| T1 | Datasets (subjects, device, rate, pairs, runs, order, what comes before each class, timing) and the four label schemes | II.A | Dataset notes; order checked in every `events.tsv` | Done for finger-tapping-2025; the own recording planned | finger-tapping-2025 uses one finger order in all 67 runs and alternates rest and tapping. On the own recording every still follows a tap, and no finger follows itself. |
| F1 | Pipeline strip with each stage's delay | II.B | `processing/frequency_response.py` | Merged into F4 | Each stage's delay is written on the system diagram. |
| F2 | Balanced accuracy against time since onset (−5 to 10 s), one panel per label scheme, each with its own chance line: rest vs tap; thumb vs other; thumb vs index–middle vs ring–little; the same plus rest. Read as the rise above each curve's level before onset. On the own recording's L1 and L3 panels, the matched control as a dashed line | IV | [RQ4 sweep](experiments/rq4-sweep-finger-tapping.md) (rest vs tap, `curve.csv`); steps 3, 5 | Rest vs tap on finger-tapping-2025: data ready. The rest planned | The chosen configuration's shorter window doesn't make its curve rise sooner than the default's; it is higher from t = 7 s on. Rest vs tap on finger-tapping-2025 is below chance before onset (0.25 for the 22 at −5 s, 0.11 for the six) and peaks at 0.76 and 0.90 at 5–7 s. |
| T2 | Rest vs tap under each evaluation shortcut: causal replay, zero-phase filtering, random k-fold (22 subjects), and the chosen configuration scored on the data that chose it (16 development subjects, as a difference from the default): mean over 1–10 s, 3 s, 6 s | IV | Steps 2b, 4; [offline regimes](experiments/offline-regimes-rest-vs-tap.md) | Data ready (`offline-regimes-rest-vs-tap/numbers.tex`, `\regimes…`; the sweep's `numbers.tex`, `\sweepSelection…`); table not made | Mean over 1–10 s for the 22: causal 0.673, zero-phase 0.680 (+0.7 pp, Holm p = 0.26), k-fold 0.895 (+22.2 pp), both 0.903 (+23.0 pp, Holm p < 0.001). Selection: optimism +2.5 pp (−0.4 to +5.3). A footnote: k-fold scores both runs' trials (58–60 per subject, against 29–30). |
| F3 | The sweep: (a) accuracy against total delay over every configuration; (b) the models, paired against the chosen one | IV | [RQ4 sweep](experiments/rq4-sweep-finger-tapping.md): `specification.csv`, `comparisons.csv` | Data ready; figure not made | (a) Development and test rank the configurations alike, and the default sits near the top. (b) See R1. |
| F4 | System overview: NIRSport2 → Aurora → LSL → the app → classifier output and the BCI (robotic hand); the app's triggers over LSL to Aurora's trigger input and the app; replay into the same session; each pipeline stage with its delay and the total (the former F1) | II.B (P8a) | The program's architecture and lab record; `processing/frequency_response.py` | Placeholder; diagram made later | Shows C1 in use: how the program sits between Aurora and a BCI. |

## Result claims

| ID | Claim | RQ | Evidence | Status | Finding |
|---|---|---|---|---|---|
| R1 | Under honest evaluation, the linear models and XGBoost can't be told apart for rest vs tap; the Riemannian model and MiniRocket score lower | RQ4 | [Run to run](../docs/development/experiments/run-to-run.md), [M9](../docs/development/experiments/classifier-comparison.md); [RQ4 sweep](experiments/rq4-sweep-finger-tapping.md) | Confirmed | On the sweep's test, LDA, the linear SVM and XGBoost can't be told apart from the chosen logistic regression. The Riemannian model and MiniRocket score lower after Holm; the RBF SVM and kNN score lower too, but not after Holm. Subjects differ far more than models do. |
| R2 | Subjects with good baseline signal score higher | Subgroup | [Run to run](../docs/development/experiments/run-to-run.md), [RQ4 sweep](experiments/rq4-sweep-finger-tapping.md#post-hoc-selection-optimism-and-signal-quality) (step 7) | Exploratory | Subjects with few bad pairs score higher on the mean over t = 1–10 s and at 6 s, not at 3 or 10 s. On the sweep's test the six, fixed in advance, score above the other 16 under both configurations: 0.777 against 0.634 under the choice (+14.3 pp, Mann–Whitney two-sided p = 0.021) and 0.748 against 0.644 under the default (+10.4 pp, p = 0.020), generated by `sweep_report` into `numbers.tex`. The choice helps the six (+2.9 pp over the default) but not the other 16 (−1.0 pp), descriptively. The subgroup rule was fixed in advance, so the six's own scores are confirmatory; the comparison with the other 16 is exploratory, because the idea came from the run-to-run record on the same split (run 1 → 2), and the default row is that same data. It isn't shown to be causal: some subjects with many bad pairs score high, and the lowest-scoring subject has fewer than most. There is no second multi-subject dataset to confirm it on, so the paper calls it exploratory. Compare datasets by the fraction of bad pairs, not the count (48 pairs against 20). |
| R3 | Rest vs tap is decodable well above chance under causal processing | RQ1 | [Run to run](../docs/development/experiments/run-to-run.md); [RQ4 sweep](experiments/rq4-sweep-finger-tapping.md) | Confirmed | ⚠ Holds on the mean over t = 1–10 s, for the six with good signal and for all 22, under the default and the sweep's choice alike, but every block lasts 10 s, so the score can't separate the response from the blocks' fixed timing ([limitations](../docs/development/experiments/limitations.md)). At t = 10 s it is at chance, since that is the next onset. |
| R4 | Rest decay inflates rest-vs-tap scores on finger-tapping-2025 | Limits | [Limitations](../docs/development/experiments/limitations.md) | Verification | Mean rest HbO is negative: the previous tap decaying. On the own recording the cued rest removes the decay from the rest class, but the order brings it back: every still follows a tap (R9). |
| R5 | finger-tapping-2025's finger scores (L2b, L3b, L3) are an order-confounded upper bound | RQ1, RQ3 | T1; [sanity run](../docs/development/experiments/sanity-run.md); step 3 | Done for the order; its size planned | Same order in every run, so a held-out run rewards the predecessor shortcut. M9's which-finger score isn't evidence of finger information. On Sport2's fixed order, L4 was above chance before onset and didn't rise after it: the shape to expect here. Khan 2021 used this same dataset. |
| R6 | Thumb vs other carries information; splitting the other fingers (L3b) adds less; L3's margin over L3b comes from rest | RQ1 | Step 5 | Planned | Prediction from Ejaz 2015 (L11). Rests on one subject. Leaving one run out, one time point must reach about 0.56 (L1), 0.59 (L2b), 0.42 (L3b) and 0.31 (L3) to differ from chance (binomial approximation, one-sided 5 %; step 5's permutation test replaces it). Rest vs tap is already weak there (R9), so a null for the finger schemes is likely; the paper then states these thresholds. |
| R7 | Zero-phase filtering adds little accuracy, but makes the curve about 1 s earlier: it flatters latency, not accuracy | RQ3, RQ2 | [Offline regimes](experiments/offline-regimes-rest-vs-tap.md) (step 4) | Confirmed (the rule fixed in the plan) | Over t = 1–4 s +3.2 pp, over 5–10 s −1.0 pp (six: +3.5 and −2.7 pp); the peak moves from 5 to 4 s. Within 1–10 s its 95 % CI excludes 0 only at t = 10 s, where it is lower. The causal filter's group delay at 0.1 Hz is 1.91 s; the zero-phase filter's is 0. |
| R13 | Random k-fold reads each window's own block, not the response | RQ3 | [Offline regimes](experiments/offline-regimes-rest-vs-tap.md) (step 4) | Confirmed | Under k-fold the curve is a step: 0.94–0.98 from t = 2 to 9 s, before the response could have risen (it peaks 5–7 s after onset), and 0.02–0.05 before onset, where the window belongs to the previous block. Overlapping neighbouring windows are in the training folds. All 22 gain. The paper's sentence: a decoder faster than the haemodynamic response is the signature of leakage. |
| R8 | The sweep's choice holds on timing a model can't predict | RQ4 | Step 5 | Planned | The chosen configuration against the default on the own recording, whose rests are jittered. Its rest vs tap is order-confounded (R9), so this is read on the matched control as well. |
| R9 | Rest vs tap on the own recording is order-confounded: every still follows a tap | RQ1, RQ3 | [Order confound](experiments/order-confound-own-recording.md) | Exploratory | On eps-finger-tapping-2026, rest vs tap scores 0.61–0.66 before onset. A tap after a still is predicted right before its onset (0.59–0.68), a tap after a tap is at chance. Still against tap after a tap (same previous trial) is 0.57–0.62 before onset and 0.54–0.64 after: under the matched comparison the curve is flat, and only the tap groups rise. A tap after a long rest (≥ 30 s without tapping) reaches 0.91–0.98 at 7–9 s, against 0.66–0.70 after a tap. A GLM puts that tap's HbR response at only about 1.2× a tap after a tap; the rest of the gap is overlap with the previous response (scratch, not yet a tool). A still evokes about half a tap's HbR response, so the cued rest isn't a null condition (GLM, scratch). In the paper: one sentence in P7 and P16, the matched line in F2, back-to-back commands in P20 (the realistic BCI case), the cued rest in P21; the group table stays in the record. Step 5 reruns it with the paper's rest class (still + late rest). |
| R10 | A shorter pipeline delay doesn't make decoding earlier: the response sets the floor | RQ2, RQ4 | [RQ4 sweep](experiments/rq4-sweep-finger-tapping.md); the own recording's diagnosis (scratch, 2026-11-19) | Confirmed on finger-tapping-2025 (descriptive); own recording exploratory | The sweep's choice has a total delay of 3.9 s against the default's 6.6 s, but its curve doesn't rise sooner (0.673 against 0.714 at t = 2 s). On the own recording, t = 1–4 s is at chance under every configuration tried. |
| R11 | Scoring a sweep's best configuration on the data that chose it inflates the score, here by a few points | RQ3 | [RQ4 sweep](experiments/rq4-sweep-finger-tapping.md#post-hoc-selection-optimism-and-signal-quality) (step 2b) | Pre-specified (step 2b of the plan, before it ran), on data already seen | On the 16 development subjects, against the program's default on the same split: the choice gains +3.4 pp on development and +1.0 pp on the test, an optimism of +2.5 pp (t 95 % CI −0.4 to +5.3, Wilcoxon p = 0.13, positive in 9 of 16). At 3 and 6 s: +5.1 and +3.6 pp, CIs across 0. Per model 0 to +3.7 pp (only the linear SVM's CI excludes 0). It points the expected way but can't be told apart from 0 with 16 subjects: the paper reports it as a small, uncertain shortcut, not as a measured inflation. (The 3.9 pp of the record's development section is against logistic regression's own default.) Development and test still rank configurations alike (r = 0.94). |
| R12 | On finger-tapping-2025, rest vs tap's rise at t = 1 s isn't the response: it is the previous block's phase in the fixed cycle | RQ2, RQ3 | [Early rise](experiments/early-rise-rest-vs-tap.md) (step 0) | Exploratory | 0.49 at t = 0 and 0.61 at 1 s, for both configurations. The sweep scores every window, so there is no scoring switch. Rest and tap recall rise alike. The model's tap-minus-rest output climbs steadily and crosses zero 0.4–0.65 s **before** onset, with no kink at t = 0. Within 3 s of onset neither HbO nor HbR leaves its pre-onset trend (HbO in tap trials −0.0001 µM at 1.5 s, against a +0.080 µM response). Before onset, rest trials hold the previous tap's peak, at about 6.4 s after that tap began, the same latency as the current tap's. So the first t above the level before onset can't be used there (it gives −2 s); RQ2 is read as the time to peak: 5 s for the 22, 5–7 s for the six. The trend model (quadratic over −3 to 0 s) was chosen after a first look. |

## Method choices

| ID | Choice | Justification | Status |
|---|---|---|---|
| M1 | Reported subjects: all 22 with two runs as the primary result; next to them the six with good signal, at most 2 pairs flagged bad (SCI < 0.6 or CV > 15 % over the baseline) in each run used | The rule was fixed in advance and is replicable from the program's quality flags. With n = 6 a Wilcoxon test can't survive Holm, so the tests run on the 22. | Fixed |
| M2 | Features: a sweep axis (mean, slope, peak, minimum, variance, skewness and kurtosis, segment means; HbO, HbR, both, HbT) | L1–L3, L13, L14; N1, N2; [sweep plan](sweep-plan.md#input) | Fixed |
| M3 | Models: eight, compared in the sweep only | L5, L13, L19; [sweep plan](sweep-plan.md#models) | Fixed |
| M4 | Selection: one configuration for all subjects, chosen on rest vs tap on development splits that share nothing with the reported test, then the test scored once; used unchanged for every scheme, regime and dataset | L5, L7; [sweep plan](sweep-plan.md#data-policy-choices-never-see-the-reported-test) | Fixed |
| M5 | All processing causal; everything learned is fitted on training data only | L4 | Fixed |
| M6 | Feature selection inside the estimator (`select_best`), fitted on training windows | L4 | Fixed |
| M7 | RQ3 regimes use the chosen configuration, not retuned; the selection row uses the sweep's own development and test objectives | One change at a time; the result is a lower bound | Fixed |
| M8 | Reported label schemes: L1, L2b, L3b and L3 (chance 50, 50, 33 and 25 %); curves from −5 to 10 s, each read as its rise above its level before onset, computed offline on every window (the app predicts only during trials) | They step from rest vs tap to a four-command set; L2b and L3b keep rest out, so their score can't come from rest, and L3 read next to L3b shows what rest adds; before onset no response to the current trial exists | Fixed |
| M9 | Own recording: leave one run out over its 5 runs, so every trial is tested once (90 taps, 90 rests); bootstrap over trials, permutation of labels | The last run alone holds 6 trials per finger group; each run is a separate recording | Fixed |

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
| L17 | Collinear designs and autocorrelation with structured trial order produce false positives in pattern analysis. | Intro (P4), Limits | `mumford2014design` | Excerpt |
| L18 | Task-locked systemic physiology can mimic or mask brain responses. finger-tapping-2025 has no short channels. | Limits | `tachtsidis2016false` | Excerpt |
| L19 | A block-diagonal HbO/HbR covariance gave the largest reported gain (65 % vs 42 % on 8 tasks; 96 % vs 78 % on 2; 7 participants; repeated k-fold). | M3 | `naher2025riemannian` | Excerpt; window length and classifier unknown |
| L20 | GLM betas tied with slope in simulation; their 7.4-point gain came from short-channel regression. | M2 | `vonluhmann2020glm` | Excerpt |
| L21 | catch22 is insensitive to a series' mean and spread by design. | M2 | `lubba2019catch22` | Excerpt |
| L22 | Thumb vs little finger reached 74.9 % at 2.5 s (the library README says 4 s: check), offline and on few subjects. The initial dip is promising but unresolved. | Intro, Discussion | `hong2018initialdip` | Excerpt |
| L23 | Dynamic stopping trades accuracy against decision time in EEG BCIs; utility metrics combine both. | Future work | `ahmadi2024stopping`, `ma2023utility` | Excerpt |
| L24 | A Kalman-filter regression of physiology enables real-time fNIRS classification. | Intro | `ortegamartinez2022kalman`, `barker2016realtime` | Title only |
| L25 | Filters were compared within the GLM, not for decoding. | Intro | `pinti2019filtering` | Excerpt |

### Gap claims

G1–G5 were searched on 2026-11-04 without finding an fNIRS study; G6 isn't searched yet.
Re-search all before submitting.

| ID | No fNIRS study found that … | Used in |
|---|---|---|
| G1 | measures how much zero-phase filtering inflates decoding accuracy | Intro, C3 |
| G2 | compares pseudo-online and offline evaluation systematically | Intro, C3 |
| G3 | isolates the effect of preprocessing choices on decoding accuracy and latency | Intro, C4 |
| G4 | applies dynamic stopping or evidence accumulation | Future work |
| G5 | reports accuracy against time since onset across label granularities under causal processing | Intro, C2 |
| G6 | reports decoding accuracy before onset as a control for what the trial order gives (not yet searched) | Intro, C2, C3 |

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
