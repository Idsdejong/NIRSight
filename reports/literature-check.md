# Literature check

Date: 2026-11-19. Checks the literature claims L1–L25 and the gap claims G1–G6 in
[evidence-map.md](evidence-map.md), and every entry in [references.bib](references.bib).
Nothing else was changed; another session applies these findings.

How it was checked. Local PDFs in [library/](library/) were read with `pdftotext`. The other papers
were read in full text from PMC, Europe PMC, publisher pages or arXiv, except where a row says
"abstract only". Bib metadata was checked against Crossref and PubMed. Quotes are verbatim; page
numbers are PDF pages unless a journal page is given. Where a paper's text couldn't be reached, the
row says so.

## Summary

| Verdict | Rows |
|---|---|
| Holds | L4, L5, L6, L8, L15, L18, L21, L23, L25 (9) |
| Holds with a correction | L1, L2, L3, L7, L9, L10, L11, L13, L14, L16, L17, L19, L20, L22, L24 (15) |
| Doesn't hold | none (but L24's Barker half, L9's "plain accuracy" and L13's "skewness and kurtosis ranked lowest" are wrong as written) |
| Couldn't be checked | L12 (full text paywalled; the abstract gives different numbers) |

Bib: 27 entries, none wrong, none missing, none unused. Gaps: G1 and G3 (accuracy alone) aren't
open; G2, G5 and G6 are partly open and need narrower wording; G4 is still open.

---

## 1. Rows not marked ✓

### L7 — `schroeder2025evaluation`: holds with a correction

Source: Schroeder et al. 2025, Front. Neuroergon. 6:1582724, https://doi.org/10.3389/fnrgo.2025.1582724
(PMC12259573).

- It is EEG, not fNIRS. Abstract: "Across three independent electroencephalography (EEG) n-back
  datasets and 74 participants, we show how metrics and conclusions based on the same data can
  diverge with different cross-validation choices."
- 30.4 is the upper bound of a 95 % CI, for one classifier. Abstract: "those of a Filter Bank Common
  Spatial Pattern (FBCSP) based linear discriminant analysis (LDA) may differ by up to 30.4%."
  Table 2 (§3.1), FBCSP row: "65.9% (–) | 69.8% (−0.1%, 7.9%) | 81.8% (13.3%, 26%) | 85.2% (17.5%,
  30.4%)" (columns: pseudo-online, leave-one-block-out, sequential k-fold, randomised k-fold).
  Footnote: "bootstrapped 95% confidence intervals of the differences between each
  cross-validation scheme and the pseudo-online results." The mean gap is 85.2 − 65.9 = 19.3 pp.
- Leave-one-block-out vs pseudo-online, §4: "none of the four tested classification approaches
  showed significantly higher accuracy comparing the leave-one-block-out evaluation to the
  pseudo-online evaluation (all bootstrapped 95% CIs in Table 2 included 0)". The rankings did
  differ, though (§3.2): under pseudo-online, "the Narrow-RMDM classifier outperformed all other
  classification approaches", while leave-one-block-out "did not show significant differences
  between classifiers".

**Corrected wording:** "In three EEG n-back datasets (74 participants), randomised k-fold raised
accuracy over pseudo-online by 19 pp on average for FBCSP-LDA (95 % CI up to 30.4 pp);
leave-one-block-out was not significantly more accurate than pseudo-online."

### L8 — `carrara2024pseudoonline`: holds

Source: Carrara & Papadopoulo 2024, J. Neural Eng. 21:016003, https://doi.org/10.1088/1741-2552/ad171a.
The journal text was paywalled (IOP 403); quotes are from the preprint, arXiv:2308.11656v1
(motor-imagery datasets).

- §4.1.1 Within-Session Evaluation (p. 11): "The ranking of certain algorithms is completely
  opposite: the red box in Figure 4(b) representing the pipelines "CSP+LDA" and "MDM" are an
  example of such a ranking change. ... The results demonstrate the superiority of the "CSP+LDA"
  pipeline in the offline evaluation that is completely reversed in the pseudo-online approach."
- §4.1.2 Cross-Session Evaluation (pp. 11–12): "In this case also, we noticed a complete reversal
  in the ranking of certain algorithms".

Note: EEG (MI and SSVEP). Not confirmed that the published version keeps this wording.

### L11 — `ejaz2015hand`: holds with a correction

Source: Ejaz, Hamada & Diedrichsen 2015, Nat. Neurosci. 18:1034–1040, https://doi.org/10.1038/nn.4038
(author PDF, Western University repository). Journal pages.

- Overlap, p. 1034: "individual voxels were activated to varying degrees by all fingers".
- p. 1035, "Representational structure is invariant across subjects": "The distances between the
  thumb and the remaining fingers were large, indicating a distinct activity pattern for this
  digit. In contrast, distances between middle and ring fingers were generally small, reflecting
  large overlaps of activity patterns." And: "in all participants, the patterns for ring and little
  fingers were more similar to each other than to the thumb pattern."
- p. 1036 (7T): "similar patterns for the ring and little finger movements, with the thumb patterns
  being clearly distinct".

The paper never calls ring–little "most similar"; at 3T it singles out middle–ring.

**Corrected wording:** "Finger representations overlap; the thumb is most distinct, and neighbouring
fingers (middle–ring, ring–little) overlap most."

### L12 — `hong2015threeclass`: couldn't be checked

Source: Hong, Naseer & Kim 2015, Neurosci. Lett. 587:87–92, https://doi.org/10.1016/j.neulet.2014.12.029.
The full text is paywalled (ScienceDirect 403, no open copy found); abstract only (PubMed 25529197).

Abstract: "we concurrently measure and discriminate fNIRS signals evoked by three different mental
activities, that is, mental arithmetic (MA), right-hand motor imagery (RI), and left-hand motor
imagery (LI). Ten healthy subjects were asked to perform the MA, RI, and LI during a 10s task
period. … Multiclass linear discriminant analysis was utilized to classify MA vs. RI vs. LI with an
average classification accuracy of 75.6% across the ten subjects, for a 2-7s time window during the
a 10s task period."

The 50 % (0–5 s) and 83.3 % (2–7 s) figures were not found; the abstract's 2–7 s number is 75.6 %
(mean of 10). 83.3 % may be one subject or a best case in the full text. Either check the full text
or use the abstract.

**Safe wording (abstract only):** "Three-class LDA (mental arithmetic vs right- vs left-hand motor
imagery) reached 75.6 % on average over ten subjects with a 2–7 s window of a 10 s task."

### L13 — `naseer2016features`: holds with a correction

Source: Naseer et al. 2016, Front. Hum. Neurosci. 10:237, https://doi.org/10.3389/fnhum.2016.00237
(PMC4879140).

- Task, Introduction: "the best "mental arithmetic task vs. rest" classification accuracies for a
  two-class fNIRS-BCI using linear discriminant analysis (LDA)".
- Results: "The classification accuracies acquired using the 2-feature combination of peak and mean
  values were 93.0 and 89.9% using △cHbO(t) and △cHbR(t) signals, respectively."
- Abstract: "the combinations containing mean and peak values yielded significantly higher
  (p < 0.05) classification accuracies for both HbO and HbR than did all of the other
  combinations, across all of the subjects."
- Skewness and kurtosis: the text doesn't rank them lowest. From Tables 1–4 (means computed from
  the table): kurtosis + skewness is near chance (50.5 % HbO, 51.6 % HbR), but peak + skewness
  reaches about 84–85 %, and the best 3-feature set is mean + peak + skewness (about 93.6 % HbO).
  What stays near chance is any combination without peak or variance, including mean + slope
  (55.6 % HbO).

**Corrected wording:** "For LDA on mental arithmetic vs rest, mean + peak was best (93.0 % HbO,
89.9 % HbR); combinations without peak or variance, such as skewness + kurtosis or mean + slope,
stayed near chance."

### L14 — `buccino2016hybrid`: holds with a correction (modality)

Source: Buccino, Keles & Omurtag 2016, PLoS ONE 11:e0146610, https://doi.org/10.1371/journal.pone.0146610
(PMC4701662).

- Executed movements, Discussion: "In this study we presented results only about executed movements".
- 92.4 % is fNIRS alone, Results (Rest vs Task): "fNIRS performs better when average and slope
  features are extracted from the signals and it outperforms EEG both when HbO and HbR are used
  separately, and when the extracted features are concatenated (92.4±5.3%). The highest accuracy is
  reached when EEG and fNIRS features are used together (HYB) to train the LDA (94.2±3.4%)."
- 80.4 % is regularised CSP on fNIRS, not EEG. Results, "Right-Left and Arm-Hand": "In case of
  Arm-Hand classifiers, differently than Rest-Task and Right-Left ones, RCSP yields the best
  performances for fNIRS." Table 3, RCSP row: EEG 71±11.9, fNIRS 80.4±9.1, hybrid 83.6±9.6.

**Corrected wording:** "For executed movements, fNIRS mean + slope (HbO + HbR) reached 92.4 % for
rest vs task; fNIRS with regularised CSP reached 80.4 % for arm vs hand."

### L15 — `luhrs2017turbosatori`: holds

Source: Lührs & Goebel 2017, Neurophotonics 4:041504, https://doi.org/10.1117/1.NPh.4.4.041504
(PMC5629919).

- Abstract: "Turbo-Satori uses an incremental recursive least-squares procedure for real-time
  general linear model calculation and support vector machine classifiers for advanced BCI
  applications."
- Results, "Finger Tapping Example": "The rlsGLM analysis revealed different patterns for left and
  right finger tapping". "Support Vector Machine Analysis of Finger Tapping Experiment": "using two
  training runs (12 trials per condition) and one test run, an accuracy of 100% was reached".

Precision, if needed: the SVM's single-trial inputs come from a standard GLM, not the recursive one
(Methods, "Real-Time Multivariate Pattern Classification"): "response values are estimated for each
individual trial using a standard OLS-GLM."

### L16 — `yucel2025fresh`: holds with a correction

Source: Yücel et al. 2025, Commun. Biol. 8:1149, https://doi.org/10.1038/s42003-025-08412-1
(PMC12322209).

- Abstract: "we asked 38 research teams worldwide to independently analyze the same two fNIRS
  datasets. Despite using different pipelines, nearly 80% of teams agreed on group-level results,
  particularly when hypotheses were strongly supported by literature." Results: "at least 80% of
  the groups agreed on five out of seven hypotheses."
- Abstract: "At the individual level, agreement was lower but improved with better data quality."
- Abstract: "The main sources of variability were related to how poor-quality data were handled,
  how responses were modeled, and how statistical analyses were conducted."
- "Group-level GLM inference" is too narrow: Dataset II's hypotheses "focused on individual-level
  analysis", and "about 79% of analyses were performed using a general linear model (GLM) ... 20% of
  all analyses were performed using block-averaging." The paper doesn't mention decoding.

**Corrected last sentence:** "It concerns hypothesis tests on evoked responses (mostly GLM, at group
and individual level), not decoding."

The correction is covered in section 3.

### L17 — `mumford2014design`: holds with a correction (abstract only)

Source: Mumford, Davis & Poldrack 2014, NeuroImage 103:130–138,
https://doi.org/10.1016/j.neuroimage.2014.09.026. Full text paywalled; abstract via Europe PMC.

- "Primarily focusing on the Least Squares Single and Least Square All pattern estimators, we show
  that collinearities in the models, along with temporal autocorrelation, can cause false positive
  correlations between activation pattern estimates that adversely impact the false positive rates
  of pattern similarity and classification analyses."
- "Pattern similarity analyses using only activation patterns estimated from the same functional
  run of data are susceptible to inflated false positives unless trials are randomly ordered, with
  a different randomization for each subject. In other cases, where there is any structure to trial
  order, valid pattern similarity analysis results can only be obtained if similarity computations
  are restricted to pairs of activation patterns from independent runs. Likewise, for pattern
  classification, false positives are minimized when the testing and training sets in cross
  validation do not contain patterns estimated from the same run."

The row leaves out that it is fMRI, single-trial estimates within one run, and that the trial-order
point is made for similarity analysis.

**Corrected wording:** "In fMRI, collinear single-trial models and temporal autocorrelation inflate
false positives in within-run pattern similarity and classification; with structured trial order,
only patterns from separate runs are safe to compare."

### L18 — `tachtsidis2016false`: holds

Source: Tachtsidis & Scholkmann 2016, Neurophotonics 3:031405, https://doi.org/10.1117/1.NPh.3.3.031405
(PMC4791590).

§2: "...might not be due to the effect of neurovascular coupling, but could also be due to changes
in (i) intracerebral hemodynamics caused by task-related systemic activity and/or (ii)
extracerebral hemodynamics. These task-related systemic changes may mimic the presence of a
neuronally induced hemodynamic response (false positives), or can attenuate (mask) the neuronally
induced hemodynamic response (false negatives)."

For the short-channel half (§4): "Another possibility is to record with extra short channels. The
signal from these short channels can then be used to regress out influences from the extracerebral
layer."

### L19 — `naher2025riemannian`: holds with a correction

Source: Näher et al. 2025, Neurophotonics 12:045002, https://doi.org/10.1117/1.NPh.12.4.045002
(PMC12523035).

- The two sides are different kinds of number. Abstract: "This approach achieved a mean
  eight-choice classification accuracy of 65%, significantly surpassing the mean accuracy of 42%
  obtained with traditional methods. In addition, the best-performing model achieved an average
  accuracy of 96% for two-choice classification across all task combinations, compared with 78%
  with traditional models." §3.3: "the traditional models (LDA, LR, RF, and SVC) yielded a mean
  classification accuracy of 42%"; "The "super-kernel SVC" model performed best in both the
  eight-choice and two-choice comparisons (65% ... and 96% ...)". So 65 / 96 % is the best model,
  42 / 78 % the mean of four traditional classifiers.
- The blocks are not only covariances, §3.1: "In this approach, the HbO and HbR blocks could
  represent either covariance or kernel matrices."
- Participants, §2.1: "Seven healthy participants". CV, §2.9: "we employed repeated (n=5) five-fold
  stratified cross-validation". §4.3: "Another limitation is the absence of a dedicated train-test
  split, which might lead to an overestimation of classification accuracy."
- Window (was "unknown"), §2.5: "To keep trials at the same length, we only utilized the first 10 s
  post-cue for classification analysis."
- Classifier (was "unknown"), §4.1: "The best-performing model in our study was a super kernel
  Riemannian SVC (SK-SVC, see Fig. 4)."
- "Largest reported gain" compares across papers and can't be checked from this paper.

**Corrected wording:** "A block-diagonal HbO/HbR kernel matrix with a Riemannian SVC gave the largest
reported gain: best model 65 % against 42 % for the mean of four standard-feature classifiers on 8
tasks, 96 % against 78 % on 2 (7 participants, 0–10 s after the cue, 5 × repeated 5-fold CV, no
held-out test set)."

### L20 — `vonluhmann2020glm`: holds with a correction

Source: von Lühmann et al. 2020, Front. Hum. Neurosci. 14:30, https://doi.org/10.3389/fnhum.2020.00030
(PMC7040364).

- Simulation, §3.3.1: "We generated ground truth data by augmenting fNIRS resting state data from 48
  long-separation channels from 14 participants (see Appendix) with synthetic ground truth HRFs at
  randomized stimulus intervals."
- Betas tied with slope, §5: "The new feature type, the HRF weight β, yielded the highest
  performance, identical to that achieved with the slope feature."
- The 7.4 % gain is the whole GLM-with-short-channels pipeline against conventional preprocessing;
  there is no GLM-without-short-channels arm. §5: "Across all feature types and subjects,
  preprocessing the fNIRS data with the GLM with SS improved classification accuracy on average by
  7.4% compared to the performance achieved with conventional preprocessing without GLM but
  otherwise identical classification pipeline and processing parameters."
- Caveat, §6.1: "our simulated data did not involve any task-evoked systemic changes in the short
  and long-separation measurements."

**Corrected wording:** "In simulation, GLM betas tied with slope; the 7.4-point average gain came from
GLM preprocessing with short-channel regression, whose two parts weren't separated."

### L21 — `lubba2019catch22`: holds

Source: Lubba et al. 2019, Data Min. Knowl. Discov. 33:1821–1852,
https://doi.org/10.1007/s10618-019-00647-x (Springer OA).

§2.2 (p. 1825): "Because the vast majority of time series in the UEA/UCR repository are z-score
normalized, we first removed the 766 features that are sensitive to the mean and variance of the
distribution of values in a time series based on keywords assigned through previous work (Fulcher
et al. 2013), resulting in a set of 6892 features."

The paper gets this by selecting features, not by z-scoring. The z-scoring and catch24 are in the
project README (https://github.com/DynamicsAndNeuralSystems/catch22), not the paper: "Each time
series is _z_-scored before the 22 features are computed, so they measure its dynamics and are
insensitive to its mean and variance. If the mean and spread matter for your application, compute
_catch24_". Strict wording from the paper alone: "catch22 was selected from features insensitive to
a series' mean and spread."

### L22 — `hong2018initialdip`: holds with a correction

See section 3 for 2.5 s vs 4 s. Sources: Hong & Zafar 2018, Front. Neurorobot. 12:69,
https://doi.org/10.3389/fnbot.2018.00069 (PMC6212489); the primary study, Zafar & Hong 2018, Int. J.
Neural Syst. 28:1850031, https://doi.org/10.1142/S0129065718500314.

- 74.9 % appears in the review only in Table 5: "Zafar and Hong, 2018 | Right-hand thumb and little
  finger tapping | Left motor cortex | Signal mean and minimum value of ΔHbO | 2.5 s | LDA | 2 |
  74.9%".
- The primary study had 11 subjects (§2.3, p. 1850031-6: "Eleven male subjects ... participated in
  the experiment") with six trials per finger (§2.5: "Each session is composed of six 30 s trials"),
  evaluated offline ("six runs of six-fold cross-validation were used", p. 9).
- 74.9 % is the gain from dual-threshold-circle channel selection, §3 (p. 12): "the classification
  accuracy of dual circles was significantly increased from 59.0% to 74.9%".
- Real-time caveat, §4 (p. 14): "we have to wait till the trajectory enters the HR region (i.e.
  approximately 6 s to 7 s), which is too slow for the online applications."
- Unresolved, review abstract: "the existence/occurrence of an initial dip in HR is still under
  debate." Discussion: "significant research is still needed to improve the method of analysis and
  signal-to-noise ratio of fNIRS signals to achieve a better initial dip detection." The authors do
  think it real (Conclusion): "the detected initial dip using the abovementioned modalities is not
  likely to be an artifact."

**Corrected wording:** "Thumb vs little finger reached 74.9 % from a 0–2.5 s window (offline, 11
subjects, 6 trials per finger), but the channel selection behind it needs about 6–7 s of signal.
The initial dip is promising but unresolved." Cite the primary study (entry `zafar2018vector` in
section 6) next to the review.

### L23 — `ahmadi2024stopping`, `ma2023utility`: holds

- Ahmadi, Desain & Thielen 2024, Front. Hum. Neurosci. 18:1437965,
  https://doi.org/10.3389/fnhum.2024.1437965 (PMC11703970), EEG c-VEP. Abstract: "Dynamic stopping
  methods enhance BCI system speed by deciding at any moment whether to output a result or wait for
  more information." and "our approach offers a broad range of accuracy-speed trade-offs." §1: "this
  remedy does introduce a critical trade-off between achieving a high classification accuracy and
  maintaining a desirable level of speed when using a BCI."
- Ma et al. 2023, IEEE TNSRE 31:3968–3977, https://doi.org/10.1109/TNSRE.2023.3322125
  (PMC10681042). Abstract: "it considers the average time required for a selection when using
  dynamic stopping" and "Generally, the BCI-Utility metric increases as any of the accuracy values
  increase and decreases as the expected time for an intended selection increases." (It's for P300
  spellers.)

### L24 — `ortegamartinez2022kalman`, `barker2016realtime`: holds with a correction

The two papers do different things, and Barker's half of the row doesn't hold.

- Ortega-Martinez et al. 2022, Neurophotonics 9:025003, https://doi.org/10.1117/1.NPh.9.2.025003
  (PMC9174890). Abstract: "an implementation of the Kalman filter with time-embedded canonical
  correlation analysis for the real-time regression of fNIRS signals with multivariate nuisance
  regressors", "with the purpose of classifying the neural responses as left or right." The
  classification was offline (Methods, Real-Time Prerecorded Pipeline): "After completing the
  reacquisition and regression for the subject, the file with the HRF time series is read (offline)
  by another script to train and evaluate the classification performance using cross-validation."
  The gain wasn't significant (Results): "A paired sample student t-test did not find a
  statistically significant difference between the accuracy curves for the Kalman-tCCA regression
  versus the no-regression case at their peak difference (p=0.056 and p=0.17 for the overt and
  covert cases, respectively, at 16 s)."
- Barker et al. 2016, Neurophotonics 3:031410, https://doi.org/10.1117/1.NPh.3.3.031410
  (PMC4876834): no classification and no regression of physiology. §5: "we have developed methods
  for adaptive estimation of the GLM based on using two Kalman filters: one to estimate the model
  and one to estimate an AR model of the residual error." §6: "robust to serial correlations from
  physiology and outliers from motion". Abstract: "we applied the method post hoc to data from a
  standing balance task."

**Corrected wording:** "Kalman filters make fNIRS processing real-time: an online GLM robust to
physiological serial correlation and motion [Barker], and online regression of physiology before
left/right classification, which was evaluated offline [Ortega-Martinez]."

### L25 — `pinti2019filtering`: holds

Source: Pinti et al. 2019, Front. Hum. Neurosci. 12:505, https://doi.org/10.3389/fnhum.2018.00505
(PMC6336925). Abstract: "performed a simulation analysis with synthetic fNIRS data to optimize the
signal filtering step before applying the GLM method for statistical inference." Methods: "Filtered
concentration data were used to carry out statistical analyses and to establish the best filtering
approach. ... Statistical analyses were performed using the GLM approach." The words
classification, decoding, BCI, real-time and online don't appear in the text.

---

## 2. Rows marked ✓ (spot check)

### Which Cui 2010 paper L1–L3 come from

The PDF [library/Cui et al. - 2010 - Functional Near Infrared Spectroscopy Signal Improvement Based on
Negative Correlation.pdf](library/) **is the Speeded paper**; only its filename is wrong. Page 1
reads "Speeded Near Infrared Spectroscopy (NIRS) Response Detection … Citation: Cui X, Bray S, Reiss
AL (2010) Speeded Near Infrared Spectroscopy (NIRS) Response Detection. PLoS ONE 5(11): e15474.
doi:10.1371/journal.pone.0015474". All L1–L3 numbers come from it, and `cui2010speeded` points to it
(DOI and metadata verified, section 4). The library README already says so ("Not the CBSI paper by
the same authors (NeuroImage 49:3039)"). Renaming the file would remove the confusion.

One thing the rows miss: Cui ran the feature comparisons (history, gradients, HbO/HbR, channels) on
**participant 1 only**, and only the final full-versus-baseline comparison on all six. Results
(p. 3): "1) we show the result of a baseline classifier on a single participant … 2) we test the
effect of including amplitude history … 3) … history gradient or second order gradient … 4) we
show that including both oxy- and deoxy-Hb improves accuracy; and 5) we find that including
signals from additional channels improves accuracy and reduces delay. Finally we present the
classification results using the different feature spaces for all six participants".

### L1 — `cui2010speeded`: holds with a correction

- Abstract (p. 1): "the latency to decode a change in behavioral state can be reduced by 50% (from
  4.8 s to 2.4 s)".
- Fig. 6 caption (p. 6): "Comparing the classifier with the full feature space (history of oxy-Hb
  and deoxy-Hb, and other channels) to the baseline classifier, the average increase in accuracy is
  7.7% (p = 0.004, one sample T test, degree of freedom = 5), the average reduction in onset delay is
  2.4s (p = 0.02)".
- Split (p. 2): "we trained the SVM with the first half of trials and tested on the second half";
  "we therefore used linear SVM in this study".
- EMA (p. 2): "EMA is an efficient real-time method to remove high frequency instrument noise and low
  frequency drift from the signal. It can be viewed as an online version of a frequency pass
  filtering method." Its formula uses only current and past samples (the paper doesn't say
  "causal"). p. 3: "aL = 100 and aS = 20."
- Full feature space (p. 2): "1s of signal amplitude history, and both oxy- and deoxy-Hb, in multiple
  channels (the number of channels is determined for each individual to maximize the accuracy)."
  The paper doesn't say whether that choice used the test half.
- 1 s plateau (p. 3, participant 1): "this improvement plateaus after 1s". Derivatives (p. 3):
  "slope and second order gradient doesn't improve classification performance in this participant."

**Corrected wording:** "Signal history, HbO + HbR and more channels together cut onset delay from 4.8
to 2.4 s and added 7.7 points (rest vs finger tapping, 6 subjects, linear SVM on an online EMA
filter, first half of trials against second half; channel count tuned per subject). In the one
participant tested, the gain stopped at about 1 s of history and derivatives added nothing."

### L2 — `cui2010speeded`: holds with a correction

- p. 3: "Using both oxy-Hb and deoxy-Hb reduces the onset delay and improves the accuracy by 2.4%
  compared to using oxy-Hb (or deoxy-Hb) alone." This is participant 1 (see above).
- p. 5, Discussion: "In two out of six participants, including both oxy- and deoxy-Hb helped to
  increase classification accuracy."
- p. 3: "Total-Hb gave the worst classification results"; "The CBSI corrected signal performs
  similarly to oxy-Hb".

**Corrected wording:** "HbO + HbR together added 2.4 points over either alone in one participant and
helped in 2 of 6 overall. HbT was worst; CBSI only matched HbO."

### L3 — `cui2010speeded`: holds with a correction

- Fig. 5 caption (p. 5): "We ordered all 48 channels by decreasing CNR, and then included one
  additional channel in each round in that order. For this participant the accuracy peaked at 9
  channels and then declined due to overfitting."
- CNR (p. 3): "we chose a time window between 6-12s after the beginning of tapping as 'task' and
  0-5s before finger tapping as 'rest'." The paper doesn't say whether CNR used all trials or the
  training half. "Appears to use the whole recording" is an inference from that silence.

**Corrected wording:** "Adding channels by CNR peaked at 9 of 48 channels for one participant, then
declined. The paper doesn't say whether the ranking used only the training half, which L4 would
require."

### L4 — `yucel2021best`: holds

§3.6.10 "Single trial analysis and machine learning" (p. 19): "It is important to ensure that any
statistical inference from the data during learning must be limited to the training set. This does
not only include model selection/training of classifiers, but also data-based channel or feature
selection or the training of regressors or filters for processing. … Applying a learned filter or
the GLM on the entire dataset before single trial analysis invalidates the integrity of the
approach."

### L5 — `benerradi2023benchnirs`: holds

p. 13, Discussion: "Bak et al. (2019) with linear SVC using the average for each channel on 5 s
moving time windows reached an average accuracy of 70.4% on their motor execution dataset, compared
to 44.4% in our results." The 44.4 % is BenchNIRS's within-subject SVC (Table 5, p. 12: Bak "0.444
[14/30]"); its within-subject LDA was 51.3 %. LDA: "the LDA model with feature extraction preforms
quite well on most of the datasets" (p. 12) and "the LDA accuracy was found significantly greater
than all the other models with sliding window" on word generation (p. 11). Terms (abstract): "with a
personalised approach (within subject data classification) as opposed to a generalised approach
(unseen subject data classification)."

### L6 — `benerradi2023benchnirs`: holds

- p. 8: "The accuracies range from 40.7 to 51.8%" (Bak, generalised, 10 s epochs; LDA 0.518 in
  Table 2).
- p. 11 (2 s sliding window): "The accuracies range from 37.6% with the kNN to 42.7% with the LLDA."
- p. 9: "For the Bak et al. (2019) dataset of motor execution tasks, significant positive
  correlations were found for the LDA, SVC, kNN, and ANN with all p-values inferior to 0.001. The
  correlation coefficients are 0.803, 0.788, 0.618, and 0.836, respectively."

Optional precision: "r = 0.79–0.84 for LDA, SVC and ANN (kNN 0.62)".

### L9 — `khan2021fingers`: holds with a correction

Source: [library/sensors-21-07943.pdf](library/sensors-21-07943.pdf) (Sensors 21:7943).

- 77 %: Abstract (p. 1) "0.75 ± 0.04, 0.75 ± 0.05, and 0.77 ± 0.06"; Table 4 (p. 10) XGBoost
  accuracy 0.77 ± 0.06 over 24 subjects.
- Classes, inconsistent within the paper: "individual finger movements (six classes)" (p. 13) and the
  Fig. 5 labels "'Rest', 'Thumb', 'Index','Middle', 'Ring', and 'Little'" (p. 11), but "five
  class-classification ... far above the chance level (i.e., 0.2)" (p. 12).
- HbO only: "we considered only HbO data" (p. 12). Window: "The window length was set to 10 s, which
  is equal to the task period." (p. 7).
- Filters (p. 7, §2.8): "The stable 4th order band-pass Butter-worth filter with a low and high
  cut-off frequency of 0.01 Hz and 0.15 Hz, respectively [33], was applied to remove the noises."
  "To avoid phase delay in filtering, the built-in MATLAB command 'filtfilt' was used." "smoothing of
  the fNIRS signal was done by applying the Savitzky-Golay filter … the recommended filter order and
  frame size is three and nineteen". The paper doesn't say whether the Savitzky–Golay filter is
  zero-phase (standard implementations are symmetric).
- Split: no train/test split, folds or cross-validation are described anywhere.
- **Metrics: wrong in the row.** §2.11 (p. 8): "In this study, we have reported accuracy, precision,
  recall and F1 score." XGBoost F1 is 0.75. The paper itself warns: "in the case of highly imbalanced
  data sets, the model that deterministically classifies all the data as the majority class will
  yield higher classification accuracy, which makes this measure unreliable."
- SVM and ANN (Table 4, p. 10): accuracy 0.59 ± 0.02 and 0.60 ± 0.02 (per-subject range 0.56–0.67).
  p. 11: "Overall, it was noted that most of the classes were misclassified as a rest class".
- 16 rests against 3 trials per finger isn't stated; it's derived from "three sessions of each finger
  tapping trial" and "The single trial includes 10 s rest followed by 10 s of the task" (p. 5).

**Corrected wording:** "Khan 2021, on finger-tapping-2025: XGBoost 0.77 ± 0.06 (24 subjects) on rest
and five fingers (the paper also calls it five-class), HbO only, 10 s windows. It filtered with a
4th-order Butterworth band-pass (0.01–0.15 Hz) through `filtfilt` and smoothed with a Savitzky–Golay
filter, and described no train/test split. It reports accuracy, precision, recall and F1, but no
majority-class baseline: SVM and ANN sit at 0.59–0.60 and most classes were misclassified as rest,
so the 77 % reads against that floor (by our count 16 rests against 3 trials per finger in a run),
not 16.7 %."

### L10 — `robinson2016realtime`: holds with a correction

Source: [library/Robinson et al. - 2016 ….pdf](library/) (PLoS ONE 11:e0159959).

- Abstract (p. 1): "Application of this method in new participants showed mean classification
  accuracy of 63% for movement imagery tasks and 80% for movement execution tasks."
- p. 2: "We trained the generalized, subject-independent classifier on movement execution data of
  four participants and tested it on both movement imagery and execution in new, untrained
  participants."
- p. 5: "The value of N is set to 12 in this work, and it is ensured that equal number of features
  are selected from both left and right hemispheres."
- Wavelet-MDL is under "Offline Data Analysis" (p. 7): "the global trends were removed using
  Wavelet-Minimum Description Length technique."
- Retraining after each run is described for the subject-specific system (p. 6): "The real-time
  system thus adopts a between-runs adaptive strategy of retraining classifiers after each run and
  within-run adaptive bias correction of SVM outputs." For the subject-independent classifier the
  paper describes one model (p. 13): "the entire data were used to construct a subject-independent
  classifier model with a training accuracy of 68%". The 80 % is run 5 (ME) only: "The mean
  classification accuracies for runs 2 to 5 were 64% (MI), 67% (MI), 57% (MI) and 80% (ME)".
- Its published correction (https://doi.org/10.1371/journal.pone.0162567) only fixes an author's
  affiliation.

**Corrected wording:** "A subject-independent model trained on executed movement of 4 participants
classified executed movement (left vs right hand) at 80 % online in 4 new participants (one run),
with 12 features chosen by mutual information and within-run bias correction. Its offline
detrending (wavelet-MDL) is retrospective."

---

## 3. Known issues

### L22: 2.5 s or 4 s?

**2.5 s is right.** The primary study's abstract (Zafar & Hong 2018, p. 1850031-1): "In classifying
two tapping tasks, the signal mean and signal minimum values during 0–2.5 s, as features of initial
dip, are used. … the active brain locations of the two tasks were quite distinctive (p < 0.05), and
moreover, spatially specific if using the initial dip map at 4 s in comparison to the map of HRs at
14 s. Also, the average classification accuracy was improved from 59% to 74.9% when using the phase
diagram of dual threshold circles." The 4 s is the time of the activation map, not the
classification window. The review's Table 5 also lists "2.5 s". The library README ("74.9% at 4 s")
should be corrected; the research note ("from a 2.5 s window") is right.

### L16: the correction to `yucel2025fresh`

Publisher Correction, Commun. Biol. 8:1256 (2025), https://doi.org/10.1038/s42003-025-08714-4
(PMC12370888). Full text: "In this article, Meryem A. Yücel should have been denoted as a
co-corresponding author. The original article has been corrected." **It changes nothing in the
row's claim.** The bib's `note` can stay or go; citing the original is enough.

---

## 4. Bib entries

All 27 entries were checked against Crossref (authors, title, journal, year, volume, issue, pages
or article number, DOI), and article numbers against PubMed's elocation IDs.

- **Wrong: 0.** No corrected entries are needed.
- **Missing (cited in report.tex, absent from the bib): 0.**
- **Unused (in neither a row nor a `\cite`): 0.** Seven are used by evidence-map rows but not yet
  cited in report.tex: `bak2019dataset`, `buccino2016hybrid`, `hong2015threeclass`,
  `lubba2019catch22`, `naher2025riemannian`, `naseer2016features`, `vonluhmann2020glm`.

Notes:
- `pinti2019filtering`: Crossref gives issued 2019-01-11; the volume (12) and PubMed date it 2018.
  Both years are defensible; the DOI says 2018. Keep 2019 or change to 2018, but be consistent.
- `yucel2025fresh`: 109 authors on Crossref; the first six are right and in order, and "and others"
  is fine.
- `schroeder2025evaluation`: the DOI resolves to the bib's title. The library README's label for it
  ("Evaluation strategies in EEG BCI") is wrong; it's a pBCI cross-validation paper.
- `robinson2016realtime` has a correction (affiliation only), not needed in the bib.
- `PLoS ONE` vs Crossref's `PLOS ONE`: either is fine.

New entries for close work are in section 6.

---

## 5. Gap claims

All searches ran on 2026-11-19. The previous search (2026-11-04) missed Waldert 2012 for G1 and
Fischer 2026 for G3.

| Gap | Verdict | Study that weakens it |
|---|---|---|
| G1 | **Not open** as worded | Waldert et al. 2012 (in passing) |
| G2 | Partly open, narrow it | Shin 2018, Ahmad 2026 (side by side); BenchNIRS (windows vs epochs) |
| G3 | **Not open** for accuracy; still open for accuracy and latency together | Fischer 2026, Khan 2020, Durantin 2016, Harrivel 2016, von Lühmann 2020 |
| G4 | Still open | none |
| G5 | Partly open, narrow it | Cui 2010, Waldert 2012 (one binary task each); Bak 2019 (fixed windows) |
| G6 | Partly open, narrow it | Waldert 2012, Bogler 2014, Zeng 2025 (plot pre-onset, don't use it as a control) |

### G1 — zero-phase filtering's effect on decoding accuracy: not open

Waldert, Tüshaus, Kaller, Aertsen & Mehring 2012, PLoS ONE 7:e49266,
https://doi.org/10.1371/journal.pone.0049266 (12 subjects, hand-movement direction, time-resolved
RLDA). Methods, "Data Analysis – fNIRS": "In most analyses, acausal filtering (zero phase shift)
with 0.15 Hz cutoff was applied. As acausal filtering requires knowledge about the signal's future,
it cannot be applied in a real-time BMI. Therefore, we applied causal filtering using a corrected
cutoff [22] of 0.12 Hz in the decoding analysis." Results: "Averaging decoding curves across all
subjects revealed a maximum DA of 64% … around 12 s after MO (Figure 6B; values for acausal filter:
max 66% around 8.7 s, 2% s.e.m.; hence ∼65% as reported in the abstract). DA started to
continuously increase from chance level around 7 s after MO, exceeding the significance level …
around 9.3 s and reaching a plateau around 11.3 s after MO (acausal filter: 2.4, 4.5 and 8.3 s,
respectively)." (Quotes checked against the PLoS full text.)

So zero-phase filtering moved the curve 3–5 s earlier with a similar peak: the same direction as
our result, in another task. It is a side result, with no test of the difference, and the cutoffs
differ (0.15 vs 0.12 Hz).

Close work: Tripathy et al. 2021, NeuroImage 226:117516, https://doi.org/10.1016/j.neuroimage.2020.117516
(HD-DOT), names the issue as future work: "including steps that use the full run of data such as
zero-phase high-pass filtering… Future studies could reassess the performance of single-trial and
single-time-point decoding using a modified processing pipeline that changes these steps to respect
causal relations". EEG analogues: Memmott et al. 2025, Front. Hum. Neurosci. 19:1551214,
https://doi.org/10.3389/fnhum.2025.1551214 ("compares classification performance between frequently
used offline digital filtering, using the whole dataset, and an online digital filtering approach");
van Driel, Olivers & Fahrenfort 2021, J. Neurosci. Methods 352:109080,
https://doi.org/10.1016/j.jneumeth.2021.109080 ("both high-pass filtering and standard robust
detrending create artifacts that result in the displacement of multivariate patterns into activity
silent periods"). Optional: Klein 2024, Front. Neuroergon. 5:1286586,
https://doi.org/10.3389/fnrgo.2024.1286586, a review that distinguishes causal from acausal filters
for real-time fNIRS (quotes taken from the web page; check them against the PDF before quoting).

**Suggested wording:** "Waldert et al. reported in passing that zero-phase filtering moved their
fNIRS decoding curve seconds earlier at a similar peak [Waldert 2012]; we measure the effect with a
test, against a causal pipeline with the same cutoffs."

### G2 — pseudo-online vs offline evaluation: partly open

- Shin, Kim, Müller & Hwang 2018, Sensors 18:1827, https://doi.org/10.3390/s18061827 (hybrid
  EEG–NIRS): "By using hBCI in the offline/pseudo-online analyses, average classification accuracies
  of 90.0 ± 7.1/85.5 ± 8.1% and 85.8 ± 8.6/79.5 ± 13.4% … were achieved."
- Ahmad et al. 2026, Front. Neuroergon. 7:1726286, https://doi.org/10.3389/fnrgo.2026.1726286:
  "Simulated-online implementation used SVM with a sliding window approach with step sizes of 0.5, 1,
  and 1.5 s under participant-specific leave-one-trial-out validation." Offline used
  leave-one-subject-out, so the two aren't matched, and the filter was zero-phase.
- BenchNIRS (`benerradi2023benchnirs`) compares 2 s windows cut from epochs with whole epochs, not a
  continuous causal stream: "with a 2 s sliding window on the 10 s epochs instead of the 10 s at
  once".
- Kothe et al. 2024, Front. Neuroergon. 5:1355534, https://doi.org/10.3389/fnrgo.2024.1355534, uses
  "a 4-fold blockwise cross-validation within-session, adhering to the block structure of each
  session" but doesn't compare it with random CV.
- EEG, where the comparison exists: White & Power 2023, Sensors 23:6077,
  https://doi.org/10.3390/s23136077: "k-fold CV inflated the GT classification accuracy by up to 25%,
  but block-wise CV underestimated the GT accuracy by as much as 11%." Schroeder 2025 (L7), whose
  discussion says: "slower physiological signals, such as fNIRS or ECG, may exhibit even stronger
  biases in block-structure independent cross-validation due to their slowly evolving nature".

**Suggested wording:** "fNIRS studies report offline and pseudo-online accuracy side by side [Shin
2018; Ahmad 2026], but we found none that compares random k-fold, block-wise and pseudo-online
evaluation of the same causal pipeline on the same data, as EEG studies have [White 2023; Schroeder
2025]."

### G3 — preprocessing effects on decoding accuracy and latency: not open for accuracy

- Fischer, Middell, Moradi & von Lühmann 2026, J. Neural Eng. 23:036042,
  https://doi.org/10.1088/1741-2552/ae782f: "we systematically evaluate how probe density, physiology
  removal via short-separation (SS) regression within a general linear model (GLM), and image-space
  feature representations… shape single-trial decoding accuracy." "SS correction yields systematic
  gains of approximately 4% in within-subject decoding and more than 10 percentage points in
  cross-dataset transfer." No latency, no causal processing.
- Khan et al. 2020, J. Healthc. Eng. 2020:9152369, https://doi.org/10.1155/2020/9152369: "we compare
  and analyze the effect of six most commonly used filtering techniques (i.e., Gaussian, Butterworth,
  Kalman, hemodynamic response filter (hrf), Wiener, and finite impulse response) on classification
  accuracies of fNIRS-BCI."
- Durantin et al. 2016, Front. Hum. Neurosci. 9:707, https://doi.org/10.3389/fnhum.2015.00707:
  "Kalman filter led to statistically better results than IIR and MACD filters".
- Harrivel et al. 2016, Biomed. Opt. Express 7:979, https://doi.org/10.1364/boe.7.000979: "higher state
  prediction accuracy when noise … was filtered with a non-stationary (adaptive) model as compared to
  static regression (84% ± 6% versus 72% ± 15%)."
- von Lühmann 2020 (L20): "+7.4% across subjects and feature types".
- Nearest to latency: Cui 2010 reports accuracy and onset delay, but for input features, not
  preprocessing. Kothe 2024 mentions it without numbers: "We found this to yield lower filter delay
  than the more common IIR-based high-pass filters … with minimal impact on performance." EEG
  analogue: Kessler, Enge & Skeide 2025, Commun. Biol. 8:1039,
  https://doi.org/10.1038/s42003-025-08464-3: "preprocessing choices influenced decoding performance
  considerably."

**Suggested wording:** "Filter and physiology-regression choices change fNIRS decoding accuracy
[Khan 2020; Durantin 2016; von Lühmann 2020; Fischer 2026]; we found no fNIRS study that measures
their effect on accuracy and decision latency together under causal processing."

### G4 — dynamic stopping or evidence accumulation: still open

No fNIRS study stops on accumulated classifier evidence (SPRT, Bayesian accumulation or a confidence
threshold). Closest:

- Threshold-based early detection on the HbO–HbR phase trajectory: Zafar & Hong 2018 (L22,
  `zafar2018vector`), "dual threshold circles … are incorporated into the phase diagram for making
  decisions"; Khan, Ghafoor & Hong 2018, Front. Hum. Neurosci. 12:479,
  https://doi.org/10.3389/fnhum.2018.00479 (hybrid EEG–fNIRS): "an fNIRS-based BCI command can be
  generated in 1.5 s."
- A fixed number of repetitions: Vorreuther et al. 2023, Neurophotonics 10:045005,
  https://doi.org/10.1117/1.NPh.10.4.045005: "the best information-transfer rate could be obtained by
  combining four encoding trials."
- Other modalities: Carr et al. 2021, Front. Neurosci. 15:643740,
  https://doi.org/10.3389/fnins.2021.643740 (fMRI), whose modified SPRT "invokes early stopping when
  sufficient statistical evidence for assessing the task-related activation is observed"
  (activation detection, not classification); Ahmadi 2024 (EEG, L23).

**Suggested wording (optional):** "…applies dynamic stopping to classifier output; fNIRS
early-decision work uses fixed thresholds on the HbO–HbR trajectory [Zafar 2018] or a fixed number of
repetitions [Vorreuther 2023]."

### G5 — accuracy against time since onset across label granularities, causal: partly open

The combination is unreported, but its parts aren't new:

- Causal accuracy-against-time curves for one binary task: Cui 2010 (rest vs tap) and Waldert 2012
  (two directions, see G1).
- Binary and ternary on the same trials, but in fixed windows with zero-phase filtering: Bak 2019
  (`bak2019dataset`): "three time windows in the ranges of 0–5 s, 5–10 s, and 10–15 s within epochs
  were employed"; "band-pass filtered through a zero-order filter implemented by the third-order
  Butterworth filter".
- Window duration varied: Afzal Khan & Hong 2021, Biomed. Opt. Express 12:5939,
  https://doi.org/10.1364/boe.434936: "six different stimulation durations (i.e., 1, 3, 5, 7, 10, and
  15 s) were tested".

**Suggested wording:** "Causal accuracy-against-time curves exist for single binary tasks [Cui 2010;
Waldert 2012], and binary and ternary schemes have been compared in fixed windows [Bak 2019]; we found
no study that reports such curves for several label granularities on the same data."

### Searches for G1–G5 (2026-11-19)

Europe PMC REST search (`/search?query=…&format=json`). `F` stands for
`(TITLE_ABS:fNIRS OR TITLE_ABS:"near-infrared spectroscopy" OR TITLE_ABS:NIRS)`; terms without
`TITLE_ABS:` search the full text.

| # | Gap | Query | Hits | Relevant |
|---|---|---|---|---|
| E1 | G1 | `(fNIRS OR "near-infrared spectroscopy") AND (filtfilt OR "zero-phase" OR "zero phase" OR "forward-backward" OR "non-causal" OR noncausal) AND (classification OR decoding OR BCI OR "brain-computer")` | timed out | – |
| E2 | G1 | `(fNIRS OR "near-infrared spectroscopy") AND ("causal filter" OR "causal filtering") AND (classification OR BCI OR decoding)` | 5 | Waldert 2012 |
| E3 | G1 | `(fNIRS OR "near-infrared spectroscopy") AND ("zero-phase" OR "zero phase" OR "non-causal" OR noncausal OR "forward-backward") AND (classification OR decoding OR "brain-computer")` | 298 (~45 screened) | 0 new |
| E4 | G1 | `(fNIRS OR "near-infrared spectroscopy") AND filtfilt AND (classification OR decoding OR "brain-computer")` | 18 | 0 |
| E5 | G1 | `F AND (TITLE_ABS:"zero-phase" OR TITLE_ABS:"non-causal" OR TITLE_ABS:noncausal OR TITLE_ABS:acausal OR TITLE_ABS:"causal filter" OR TITLE_ABS:"causal filtering" OR TITLE_ABS:"causal filters" OR TITLE_ABS:"phase distortion")` | 1 | 0 |
| E6 | G2 | `F AND (TITLE_ABS:"pseudo-online" OR TITLE_ABS:"pseudo online" OR TITLE_ABS:"simulated online" OR TITLE_ABS:"offline and online" OR TITLE_ABS:"online and offline")` | 24 | Ahmad 2026, Shin 2018 |
| E7 | G2 | `F AND (TITLE_ABS:"cross-validation" OR TITLE_ABS:"cross validation") AND (TITLE_ABS:block* OR TITLE_ABS:chronological OR TITLE_ABS:leakage OR TITLE_ABS:inflat* OR TITLE_ABS:"temporal dependenc*" OR TITLE_ABS:overestimat*) AND (TITLE_ABS:classif* OR TITLE_ABS:decod* OR TITLE_ABS:BCI)` | 9 | 0 |
| E8 | G4 | `F AND (TITLE_ABS:"dynamic stopping" OR TITLE_ABS:"early stopping" OR TITLE_ABS:"sequential probability ratio" OR TITLE_ABS:SPRT OR TITLE_ABS:"evidence accumulation" OR TITLE_ABS:"adaptive decision" OR TITLE_ABS:"early decision" OR TITLE_ABS:"early detection" OR TITLE_ABS:"decision time" OR TITLE_ABS:"variable trial length" OR TITLE_ABS:"adaptive trial") AND (TITLE_ABS:classif* OR TITLE_ABS:BCI OR TITLE_ABS:"brain-computer" OR TITLE_ABS:decod*)` | 35 | Khan 2018 (close) |
| E9 | G5 | `F AND (TITLE_ABS:finger*) AND (TITLE_ABS:classif* OR TITLE_ABS:decod* OR TITLE_ABS:BCI)` | 80 | 0 |
| E10 | G2 | `(TITLE_ABS:fNIRS OR TITLE_ABS:"functional near-infrared") AND (TITLE_ABS:"data leakage" OR TITLE_ABS:leakage OR TITLE_ABS:"overlapping windows" OR TITLE_ABS:"evaluation protocol*" OR TITLE_ABS:"evaluation scheme*" OR TITLE_ABS:"validation scheme*" OR TITLE_ABS:"validation strateg*" OR TITLE_ABS:"splitting strateg*") AND (TITLE_ABS:classif* OR TITLE_ABS:decod* OR TITLE_ABS:BCI)` | 4 | 0 |
| E11 | G1 | `(fNIRS OR "functional near-infrared") AND ("zero-phase" OR filtfilt OR "non-causal" OR noncausal OR acausal) AND ("causal filter" OR "causal filtering" OR "causal filters" OR "online filtering" OR "real-time filtering") AND ("classification accuracy" OR decoding OR "brain-computer interface")` | 11 | Waldert 2012, Klein 2024 |
| E12 | G1 | `(fNIRS OR "near-infrared spectroscopy" OR NIRS) AND (acausal OR "acausally") AND (decoding OR "classification accuracy" OR "brain-machine interface" OR "brain-computer interface")` | 9 | Waldert 2012, Klein 2024 |
| E13 | G1 | `(TITLE_ABS:fNIRS OR TITLE_ABS:"functional near-infrared") AND ("zero-phase" OR "zero phase" OR filtfilt OR "forward-backward" OR "forward and backward") AND ("causal") AND (TITLE_ABS:classif* OR TITLE_ABS:decod* OR TITLE_ABS:BCI OR TITLE_ABS:"brain-computer" OR TITLE_ABS:"real-time")` | 9 | Waldert 2012, Kothe 2024, Tripathy 2021, Klein 2024 |
| E14 | G4 | `F AND ("dynamic stopping" OR "sequential probability ratio" OR "evidence accumulation" OR "accumulated evidence" OR "accumulate evidence" OR "early stopping" OR "optimal stopping" OR "adaptive stopping") AND (BCI OR "brain-computer" OR classif* OR decod*)` | 32 | 0 (hits mean early stopping in network training) |

PubMed (E-utilities). `P` stands for `(fNIRS[tiab] OR "functional near-infrared"[tiab] OR
"near-infrared spectroscopy"[tiab])`; P1–P3 add `OR NIRS[tiab]`.

| # | Gap | Query | Hits | Relevant |
|---|---|---|---|---|
| P1 | G1 | `P AND ("zero-phase" OR "non-causal" OR noncausal OR acausal OR "causal filter" OR "causal filtering" OR "filter delay" OR "phase delay" OR "group delay")[tiab]` | 5 | 0 |
| P2 | G2 | `P AND ("pseudo-online" OR "pseudo online" OR "simulated online" OR "simulated real-time")[tiab]` | 9 | Ahmad 2026, Shin 2018, Li 2020 |
| P3 | G4 | `P AND ("dynamic stopping" OR "sequential probability ratio" OR "evidence accumulation" OR "early stopping" OR "optimal stopping" OR "adaptive time window" OR "decision time")[tiab] AND (classif* OR BCI OR brain-computer)[tiab]` | 2 | 0 |
| P4 | G3 | `P AND (preprocessing OR pre-processing OR "motion correction" OR "motion artifact" OR filter* OR "short-separation" OR "short channel")[tiab] AND ("classification accuracy" OR decoding OR BCI OR "brain-computer")[tiab] AND (compar* OR impact OR effect* OR influence)[tiab]` | 81 | Fischer 2026, Durantin 2016, Durantin 2014, von Lühmann 2020, Ortega-Martinez 2022, Klein 2023 |
| P5 | G5 | `P AND ("time-resolved decoding" OR "time-resolved classification" OR "time-resolved MVPA" OR "accuracy over time" OR "as a function of time" OR "time course of classification" OR "time course of decoding" OR "temporal generalization" OR "sliding window" OR "time window" OR "time windows" OR onset)[tiab] AND (classif* OR decod*)[tiab] AND (finger* OR motor OR tapping)[tiab]` | 21 | Afzal Khan 2021, Hong 2015, Vorreuther 2023, Nagels-Coune 2020 |
| P6 | G5 | `P AND (hierarchical OR granularity OR "multi-level" OR "coarse-to-fine" OR "label scheme*")[tiab] AND (classif* OR decod*)[tiab] AND (finger* OR motor OR movement*)[tiab]` | 8 | 0 |
| P7 | G3 | `P AND (multiverse OR "analytical flexibility" OR "pipeline choices" OR "preprocessing pipeline*" OR "processing pipeline*")[tiab] AND (classif* OR decod* OR "machine learning" OR BCI)[tiab]` | 11 | 0 new |
| P8 | G3 | `P AND (latency OR delay OR "detection time" OR "onset detection")[tiab] AND (filter* OR preprocessing)[tiab] AND (classif* OR decod* OR BCI OR "brain-computer" OR "real-time")[tiab]` | 6 | Durantin 2014, Ortega-Martinez 2022 |
| P9 | G4 | `(fNIRS[tiab] OR "near-infrared spectroscopy"[tiab]) AND ("vector phase analysis" OR "vector-based phase analysis" OR "threshold circle" OR "reduction of delay" OR "detection delay" OR "command generation time")[tiab]` | 15 | Zafar & Hong 2018, 2020; Khan 2018; Hong & Naseer 2016 |

Web search (mode in brackets):

| # | Gap | Query | Relevant |
|---|---|---|---|
| W1 | G1 | [extended] `fNIRS zero-phase filtering inflates classification accuracy causal filter comparison` | Khan 2020, Harrivel 2016, Klein 2024, Ortega-Martinez 2022 |
| W2 | G2 | [extended] `fNIRS classification cross-validation block-wise vs random k-fold inflated accuracy temporal dependency` | White & Power 2023 (EEG), Schroeder 2025 (EEG), arXiv:2606.16160 |
| W3 | G2 | [extended] `fNIRS data leakage cross-validation overestimates classification accuracy hemodynamic autocorrelation study` | 0 new fNIRS |
| W4 | G4 | [extended] `fNIRS brain-computer interface dynamic stopping sequential probability ratio test adaptive decision time classification` | Carr 2021 (fMRI), Ahmadi 2024 (EEG) |
| W5 | G4 | [standard] `"fNIRS" "evidence accumulation" OR "Bayesian accumulation" OR "early stopping of trial" single-trial classification BCI hemodynamic` | 0 |
| W6 | G4 | [extended] `fNIRS BCI confidence threshold early decision variable trial length reduce decision time classifier output accumulate over time` | Khan 2018 |
| W7 | G1 | [extended] `non-causal filtering offline accuracy real-time BCI mismatch fNIRS "filtfilt" classification online performance drop` | Memmott 2025 (EEG), Carrara 2024 |
| W8 | G1 | [standard] `van Driel Olivers Fahrenfort high-pass filtering artifacts multivariate classification neural time series` | van Driel 2021, Kessler 2025 |
| W9 | G2 | [extended] `fNIRS pseudo-online versus offline evaluation sliding window accuracy comparison brain-computer interface 2025 2026` | Ahmad 2026, Minhas 2024 |
| W10 | G5 | [extended] `fNIRS individual finger movement classification accuracy versus time window after onset multiple class granularity rest vs movement vs finger` | 0 |
| W11 | G5 | [extended] `fNIRS time-resolved decoding accuracy curve binary versus multi-class same dataset finger tapping causal real-time "time course" classification accuracy hierarchical labels` | Bak 2019, Waldert 2012 |

Semantic Scholar was tried for G4 but rate-limited (HTTP 429), so it isn't covered. Seen but not
recommended: Li et al. 2020 (IEEE TNSRE 28:531, a two-stage onset-then-class decoder, pseudo-online),
Shabbir Minhas 2024 (IEEE Access), Khan et al. 2026 (arXiv:2606.16160, subject vs random split).

### G6 — pre-onset decoding accuracy as a trial-order control: partly open

No fNIRS study was found that uses decoding accuracy before onset to measure what the trial order,
slow drift or autocorrelation give on their own. Three fNIRS studies decode over windows that start
before onset, but none frames the pre-onset accuracy as that control:

- Waldert et al. 2012, PLoS ONE 7:e49266, https://doi.org/10.1371/journal.pone.0049266: "the signal
  was cut into trials ranging from six seconds before movement onset (MO) to 25 seconds after
  movement end (ME)"; "DA started to continuously increase from chance level around 7 s after MO".
  The pre-onset part is plotted (Fig. 6), not discussed.
- Bogler et al. 2014, PLoS ONE 9:e101729, https://doi.org/10.1371/journal.pone.0101729: "The range
  covered by the sliding window analysis started at −5 s (−31 samples) and ended at 14.7 s (92
  samples) relative to the stimulus onsets." "There were no significant effects before stimulus
  onset which could have predicted single trial reaction times." They read the pre-onset window as a
  possible neural effect, not a control.
- Zeng et al. 2025, Neurophotonics 12:045009, https://doi.org/10.1117/1.NPh.12.4.045009: "Steps 1 to
  4 were performed for all time points within the time window ( − 5 s to 25 s relative to stimulus
  onset)". The text never reports the pre-onset accuracy.

Close work to cite next to the claim:

- **Pre-onset accuracy as a check (MEG/EEG):** Grootswagers, Wardle & Carlson 2017, J. Cogn.
  Neurosci. 29:677–697, https://doi.org/10.1162/jocn_a_01068 (quotes from arXiv:1606.02840v2):
  "Time-resolved decoding methods have a convenient built-in check for this: above chance decoding
  performance before stimulus onset suggests an error exists in either the preprocessing or cross
  validation stages."
- **Sequence structure produces pre-stimulus decoding, shown with a matched null (MEG). This is the
  closest analogue to the matched control:** Abdoun et al. 2026, Nat. Commun. 17:4639,
  https://doi.org/10.1038/s41467-026-73568-1, a re-analysis of Demarchi, Sanchez & Weisz 2019, Nat.
  Commun. 10:3440, https://doi.org/10.1038/s41467-019-11440-1: "we created a new control dataset by
  reordering data segments from random sequences (RD) according to the sequence order of lower
  entropy conditions … Any above-chance level decoding accuracy on this control dataset can only
  reflect spurious predictive brain activity." and "Pre-stimulus decoding is comparable in temporal
  pattern and magnitude to the original results". The reply (Demarchi et al. 2026, Nat. Commun.
  17:4638, https://doi.org/10.1038/s41467-026-73567-2) accepts the concern: "Abdoun et al. raise a
  valid concern that generally applies to cases where a trained classifier exhibits a bias that is
  systematically amplified by transitions to the next neighboring stimulus in more ordered
  sequences."
- **Block design and temporal autocorrelation inflate decoding (EEG):** Li et al. 2021, IEEE TPAMI
  43:316–333, https://doi.org/10.1109/TPAMI.2020.2973153: "The block design leads to classification
  of arbitrary brain states based on block-level temporal correlations that are known to exist in all
  EEG data, rather than stimulus-related activity." Xu et al. 2026, Biomed. Signal Process. Control
  113:108783, https://doi.org/10.1016/j.bspc.2025.108783 (quotes from the arXiv:2405.17024
  abstract): "EEG data were recorded from watermelons to remove stimulus-driven neural responses."
  "The results showed the label can be successfully decoded as long as continuous EEG data with the
  same label were split into training and test sets."
- **Trial order and timing in fMRI:** Mumford 2014 (already `mumford2014design`, see L17). Görgen et
  al. 2018, NeuroImage 180:19–30, https://doi.org/10.1016/j.neuroimage.2017.12.083: "we suggest to
  apply the analysis method used for experimental data also to aspects of the experimental design,
  simulated confounds, simulated null data, and control data." Optional: Cai et al. 2019, PLoS
  Comput. Biol. 15:e1006299, https://doi.org/10.1371/journal.pcbi.1006299 ("timing structure of the
  task and autocorrelation of noise together still cause bias in the RSA result"); Milne et al. 2026,
  Imaging Neurosci. 4:IMAG.a.1435, https://doi.org/10.1162/imag.a.1435 ("spurious correlations driven
  by the temporal proximity of stimuli created strong artefacts in multivariate data").
- Optional and unrefereed: Adeika & Osuagwu 2026, arXiv:2610.20954 (EEG): "Because rest always
  precedes the stimulus and imagery follows it, the contrast is entangled with elapsed time".

**Suggested wording:** "We found no fNIRS study that uses decoding accuracy before onset to estimate
what the trial order and slow drift alone give. fNIRS decoding windows that start before onset exist
[Waldert 2012; Bogler 2014; Zeng 2025], but their pre-onset accuracy is at most noted. In MEG/EEG,
above-chance accuracy before onset signals leakage [Grootswagers 2017] and has been traced to
sequence structure with a structure-matched null [Abdoun 2026]; block designs and temporal
autocorrelation inflate decoding [Li 2021; Xu 2026; Mumford 2014]."

Searches for G6, all on 2026-11-19 (EPMC = Europe PMC REST search, full text; WS = web search):

| # | Engine | Query | Hits | Relevant |
|---|---|---|---|---|
| 1 | WS extended | `fNIRS classification accuracy before stimulus onset pre-stimulus baseline control time-resolved decoding` | ~9 | 2 partial (Zeng 2025; a 2026 Sci Data Stroop dataset, no pre-onset report) |
| 2 | WS | `"The perils and pitfalls of block design for EEG classification experiments"` | 10 | Li 2021; Palazzo rebuttal arXiv:2012.03849 (not examined) |
| 3 | EPMC | `("pre-stimulus" OR prestimulus OR "pre-onset" OR "before stimulus onset" OR "before onset") AND (fNIRS OR "near-infrared spectroscopy") AND (decoding OR classification OR classifier) AND ("chance level" OR "above chance" OR "above-chance")` | 59 | Bogler 2014 (partial) |
| 4 | EPMC | `(fNIRS OR "near-infrared spectroscopy") AND ("time-resolved decoding" OR "time-resolved classification" OR "temporal generalization")` | 23 | Zeng 2025, Waldert 2012 (partial) |
| 5 | EPMC | `(fNIRS OR "near-infrared spectroscopy") AND classification AND ("baseline period" OR "rest period") AND "above chance" AND ("trial order" OR "autocorrelation" OR "temporal dependence")` | 6 | 0 |
| 6 | WS extended | `fNIRS classification cross-validation bias block design temporal autocorrelation data leakage inflated accuracy` | 9 | Xu (EEG); 0 fNIRS |
| 7 | WS extended | `EEG decoding "above chance" "before stimulus onset" block design temporal correlation confound sanity check baseline period` | 9 | Li 2021; TPAMI comment; Adeika 2026 |
| 8 | EPMC | `(fNIRS OR "near-infrared spectroscopy") AND (classification OR decoding) AND ("prior to stimulus onset" OR "before stimulus onset" OR "before task onset" OR "prior to task onset") AND (accuracy)` | 39 | Bogler 2014 (partial) |
| 9 | EPMC | `(fNIRS OR "near-infrared spectroscopy") AND ("anticipatory" OR "anticipation") AND (classification OR decoding) AND ("before onset" OR "pre-stimulus" OR "prestimulus" OR "before the task")` | count not recorded | 0 in first 30 |
| 10 | EPMC | `(fNIRS OR NIRS) AND ("permutation") AND ("chance level") AND (classification) AND ("autocorrelation" OR "temporal dependency" OR "non-independent" OR "block permutation")` | 13 | 0 |
| 11 | EPMC | `(fNIRS OR "near-infrared spectroscopy") AND ("trial order" OR "order effects" OR "sequence effects" OR "carry-over") AND (classification OR decoding OR "brain-computer interface")` | 219 | 0 in top 40 |
| 12 | EPMC | `ABSTRACT:(fNIRS AND ("time-resolved" OR "temporal generalization" OR "sliding window") AND (decoding OR MVPA OR classification))` | 13 | 0 |
| 13 | WS extended | `fNIRS time-resolved MVPA decoding accuracy at chance during baseline before stimulus onset sanity check` | 9 | Grootswagers 2017; Zeng 2025 |
| 14 | WS extended | `"pre-stimulus" decoding "above chance" fMRI MVPA block design temporal autocorrelation "before stimulus onset" control order confound` | 10 | Demarchi/Abdoun exchange; Milne 2026 |
| 15 | PubMed | `(fNIRS[tiab] OR "near-infrared spectroscopy"[tiab]) AND (decoding[tiab] OR classification[tiab] OR MVPA[tiab]) AND ("time-resolved"[tiab] OR "pre-stimulus"[tiab] OR prestimulus[tiab] OR "before onset"[tiab] OR "before stimulus onset"[tiab] OR "temporal generalization"[tiab])` | 4 | Zeng 2025 (partial) |
| 16 | PubMed | `(fNIRS[tiab] OR NIRS[tiab]) AND ("chance level"[tiab] OR "permutation test"[tiab]) AND ("brain-computer interface"[tiab] OR BCI[tiab]) AND (autocorrelation[tiab] OR "block design"[tiab] OR "temporal"[tiab])` | 0 | 0 |
| 17 | PubMed | `(decoding[tiab] OR classification[tiab] OR MVPA[tiab]) AND ("block design"[tiab]) AND ("temporal correlation"[tiab] OR autocorrelation[tiab] OR "temporal autocorrelation"[tiab]) AND (EEG[tiab] OR fMRI[tiab] OR MEG[tiab] OR fNIRS[tiab])` | 0 | 0 |
| 18 | PubMed | `("pre-stimulus"[tiab] OR prestimulus[tiab] OR "before stimulus onset"[tiab]) AND decoding[tiab] AND ("above chance"[tiab] OR "above-chance"[tiab]) AND (confound*[tiab] OR artifact*[tiab] OR artefact*[tiab] OR "sanity check"[tiab])` | 0 | 0 |
| 19 | PubMed | `(fNIRS[tiab] OR NIRS[tiab] OR "near-infrared spectroscopy"[tiab]) AND ("chance level"[tiab]) AND (classification[tiab] OR decoding[tiab])` | 9 | 0 |
| 20 | PubMed | `("pre-stimulus"[tiab] OR prestimulus[tiab] OR "before stimulus onset"[tiab] OR "baseline period"[tiab]) AND (decoding[tiab] OR MVPA[tiab]) AND (confound*[tiab] OR bias*[tiab] OR "trial order"[tiab] OR "sequence"[tiab]) AND (EEG[tiab] OR MEG[tiab] OR fMRI[tiab])` | 4 | 0 direct |
| 21 | PubMed | `(MVPA[tiab] OR decoding[tiab] OR "representational similarity"[tiab]) AND ("temporal autocorrelation"[tiab] OR "temporal proximity"[tiab] OR "trial order"[tiab]) AND (bias[tiab] OR confound*[tiab] OR inflat*[tiab])` | 2 | Mumford 2014 |
| 22 | WS extended | `fNIRS classification control analysis "sham" OR "pseudo-trials" OR "random onsets" rest period epochs accuracy chance trial structure confound brain-computer interface` | 9 | 0 |

Not checked: an MDPI Behav. Sci. 2026 hit (16(11):2155, returned 403); bioRxiv only via web search.
Checked and not needed: Hebart & Baker 2018, Combrisson & Jerbi 2015 (metadata only).

---

## 6. New BibTeX entries

Metadata from Crossref (`api.crossref.org/works/<doi>`, checked 2026-11-19), except where noted.
`mumford2014design` is already in the bib and isn't repeated.

```bibtex
% L22: primary study behind the 74.9 %

@article{zafar2018vector,
  author  = {Zafar, Amad and Hong, Keum-Shik},
  title   = {Neuronal activation detection using vector phase analysis with dual threshold circles: a functional near-infrared spectroscopy study},
  journal = {International Journal of Neural Systems},
  year    = {2018},
  volume  = {28},
  number  = {10},
  pages   = {1850031},
  doi     = {10.1142/S0129065718500314},
}

% G6: pre-onset decoding and temporal structure

@article{grootswagers2017decoding,
  author  = {Grootswagers, Tijl and Wardle, Susan G. and Carlson, Thomas A.},
  title   = {Decoding dynamic brain patterns from evoked responses: a tutorial on multivariate pattern analysis applied to time series neuroimaging data},
  journal = {Journal of Cognitive Neuroscience},
  year    = {2017},
  volume  = {29},
  number  = {4},
  pages   = {677--697},
  doi     = {10.1162/jocn_a_01068},
}

@article{abdoun2026noevidence,
  author  = {Abdoun, Oussama and Todorov, Dmitrii and Poublan-Couzardot, Arnaud and Tirou, Coumarane and Lutz, Antoine and Vernet, Marine and Quentin, Romain},
  title   = {No evidence of neural feature-specific pre-activation during the prediction of an upcoming stimulus},
  journal = {Nature Communications},
  year    = {2026},
  volume  = {17},
  number  = {1},
  pages   = {4639},
  doi     = {10.1038/s41467-026-73568-1},
}

@article{demarchi2026reply,
  author  = {Demarchi, Gianpaolo and Hartmann, Thomas and Hauswald, Anne and Schubert, Juliane and Reisinger, Lisa and Topalidis, Pavlos and Benz, Kaja and Schmidt, Fabian and Gehmacher, Quirin and Weisz, Nathan},
  title   = {Reply to: ``{No} evidence of neural feature-specific pre-activation during the prediction of an upcoming stimulus''},
  journal = {Nature Communications},
  year    = {2026},
  volume  = {17},
  number  = {1},
  pages   = {4638},
  doi     = {10.1038/s41467-026-73567-2},
}

@article{demarchi2019automatic,
  author  = {Demarchi, Gianpaolo and Sanchez, Ga{\"e}tan and Weisz, Nathan},
  title   = {Automatic and feature-specific prediction-related neural activity in the human auditory system},
  journal = {Nature Communications},
  year    = {2019},
  volume  = {10},
  number  = {1},
  pages   = {3440},
  doi     = {10.1038/s41467-019-11440-1},
}

% Crossref has only the 2020 early-access record (pp. 1-1); volume, issue and pages from the
% printed version.
@article{li2021perils,
  author  = {Li, Ren and Johansen, Jared S. and Ahmed, Hamad and Ilyevsky, Thomas V. and Wilbur, Ronnie B. and Bharadwaj, Hari M. and Siskind, Jeffrey Mark},
  title   = {The perils and pitfalls of block design for {EEG} classification experiments},
  journal = {IEEE Transactions on Pattern Analysis and Machine Intelligence},
  year    = {2021},
  volume  = {43},
  number  = {1},
  pages   = {316--333},
  doi     = {10.1109/TPAMI.2020.2973153},
}

@article{xu2026impacts,
  author  = {Xu, Xiran and Wang, Bo and Xiao, Boda and Niu, Yadong and Wang, Yiwen and Wu, Xihong and Cheng, Heping and Chen, Jing},
  title   = {The impacts of temporal autocorrelations on {EEG} decoding},
  journal = {Biomedical Signal Processing and Control},
  year    = {2026},
  volume  = {113},
  pages   = {108783},
  doi     = {10.1016/j.bspc.2025.108783},
}

@article{gorgen2018same,
  author  = {G{\"o}rgen, Kai and Hebart, Martin N. and Allefeld, Carsten and Haynes, John-Dylan},
  title   = {The same analysis approach: practical protection against the pitfalls of novel neuroimaging analysis methods},
  journal = {NeuroImage},
  year    = {2018},
  volume  = {180},
  pages   = {19--30},
  doi     = {10.1016/j.neuroimage.2017.12.083},
}

@article{cai2019representational,
  author  = {Cai, Ming Bo and Schuck, Nicolas W. and Pillow, Jonathan W. and Niv, Yael},
  title   = {Representational structure or task structure? {Bias} in neural representational similarity analysis and a {Bayesian} method for reducing bias},
  journal = {PLoS Computational Biology},
  year    = {2019},
  volume  = {15},
  number  = {5},
  pages   = {e1006299},
  doi     = {10.1371/journal.pcbi.1006299},
}

@article{milne2026temporal,
  author  = {Milne, Georgia A. and Staeubli, Kim and Chow-Wing-Bom, Hugo T. and Greenwood, John A. and Kok, Peter and Maimon-Mor, Roni O. and Dekker, Tessa M.},
  title   = {Temporal confounds emulate multivariate {fMRI} measures of perceptual learning},
  journal = {Imaging Neuroscience},
  year    = {2026},
  volume  = {4},
  pages   = {IMAG.a.1435},
  doi     = {10.1162/imag.a.1435},
}

@article{waldert2012fnirs,
  author  = {Waldert, Stephan and T{\"u}shaus, Laura and Kaller, Christoph P. and Aertsen, Ad and Mehring, Carsten},
  title   = {{fNIRS} exhibits weak tuning to hand movement direction},
  journal = {PLoS ONE},
  year    = {2012},
  volume  = {7},
  number  = {11},
  pages   = {e49266},
  doi     = {10.1371/journal.pone.0049266},
}

@article{bogler2014decoding,
  author  = {Bogler, Carsten and Mehnert, Jan and Steinbrink, Jens and Haynes, John-Dylan},
  title   = {Decoding vigilance with {NIRS}},
  journal = {PLoS ONE},
  year    = {2014},
  volume  = {9},
  number  = {7},
  pages   = {e101729},
  doi     = {10.1371/journal.pone.0101729},
}

% Crossref gives pages 1-15; the article number is from the DOI.
@article{zeng2025improving,
  author  = {Zeng, Lingwei and Xing, Wanying and Wu, Di and Dong, Minghao and Yuan, Yimeng and Wang, Xiuchao and Wen, Zhihong},
  title   = {Improving interference control without conflict exposure: prefrontal {fNIRS}-decoded neurofeedback training},
  journal = {Neurophotonics},
  year    = {2025},
  volume  = {12},
  number  = {4},
  pages   = {045009},
  doi     = {10.1117/1.NPh.12.4.045009},
}

% Unrefereed preprint; checked on arXiv (v1, 2026-10-14).
@misc{adeika2026crosssubject,
  author        = {Adeika, Blessing Isoyiza and Osuagwu, Onyema},
  title         = {Cross-subject decoding of imagined speech from scalp {EEG}: a leakage-controlled evaluation on three public corpora},
  year          = {2026},
  eprint        = {2610.20954},
  archivePrefix = {arXiv},
  doi           = {10.48550/arXiv.2610.20954},
}
```

For G1–G5 (Crossref metadata, checked 2026-11-19; `waldert2012fnirs`, `zafar2018vector` and the
existing bib entries aren't repeated):

```bibtex
@article{tripathy2021decoding,
  author  = {Tripathy, Kalyan and Markow, Zachary E. and Fishell, Andrew K. and Sherafati, Arefeh and Burns-Yocum, Tracy M. and Schroeder, Mariel L. and Svoboda, Alexandra M. and Eggebrecht, Adam T. and Anastasio, Mark A. and Schlaggar, Bradley L. and Culver, Joseph P.},
  title   = {Decoding visual information from high-density diffuse optical tomography neuroimaging data},
  journal = {NeuroImage},
  year    = {2021},
  volume  = {226},
  pages   = {117516},
  doi     = {10.1016/j.neuroimage.2020.117516},
}

@article{memmott2025parity,
  author  = {Memmott, Tab and Klee, Daniel and Smedemark-Margulies, Niklas and Oken, Barry},
  title   = {Artifact filtering application to increase online parity in a communication {BCI}: progress toward use in daily-life},
  journal = {Frontiers in Human Neuroscience},
  year    = {2025},
  volume  = {19},
  pages   = {1551214},
  doi     = {10.3389/fnhum.2025.1551214},
}

@article{vandriel2021highpass,
  author  = {van Driel, Joram and Olivers, Christian N. L. and Fahrenfort, Johannes J.},
  title   = {High-pass filtering artifacts in multivariate classification of neural time series data},
  journal = {Journal of Neuroscience Methods},
  year    = {2021},
  volume  = {352},
  pages   = {109080},
  doi     = {10.1016/j.jneumeth.2021.109080},
}

@article{klein2024realtime,
  author  = {Klein, Franziska},
  title   = {Optimizing spatial specificity and signal quality in {fNIRS}: an overview of potential challenges and possible options for improving the reliability of real-time applications},
  journal = {Frontiers in Neuroergonomics},
  year    = {2024},
  volume  = {5},
  pages   = {1286586},
  doi     = {10.3389/fnrgo.2024.1286586},
}

@article{shin2018pseudoonline,
  author  = {Shin, Jaeyoung and Kim, Do-Won and M{\"u}ller, Klaus-Robert and Hwang, Han-Jeong},
  title   = {Improvement of information transfer rates using a hybrid {EEG-NIRS} brain-computer interface with a short trial length: offline and pseudo-online analyses},
  journal = {Sensors},
  year    = {2018},
  volume  = {18},
  number  = {6},
  pages   = {1827},
  doi     = {10.3390/s18061827},
}

@article{ahmad2026ankle,
  author  = {Ahmad, Naqash and Nazeer, Hammad and Naseer, Noman and Obaid Baig, Mirza and Shakil, Sadia and Tong, Kai-yu},
  title   = {Offline and simulated-online {fNIRS} decoding of ankle movements for prospective exo-ankle control: a pilot study in healthy adults and ankle-impaired patients},
  journal = {Frontiers in Neuroergonomics},
  year    = {2026},
  volume  = {7},
  pages   = {1726286},
  doi     = {10.3389/fnrgo.2026.1726286},
}

@article{kothe2024rapid,
  author  = {Kothe, Christian and Hanada, Grant and Mullen, Sean and Mullen, Tim},
  title   = {On decoding of rapid motor imagery in a diverse population using a high-density {NIRS} device},
  journal = {Frontiers in Neuroergonomics},
  year    = {2024},
  volume  = {5},
  pages   = {1355534},
  doi     = {10.3389/fnrgo.2024.1355534},
}

@article{white2023kfold,
  author  = {White, Jacob and Power, Sarah D.},
  title   = {k-Fold cross-validation can significantly over-estimate true classification accuracy in common {EEG}-based passive {BCI} experimental designs: an empirical investigation},
  journal = {Sensors},
  year    = {2023},
  volume  = {23},
  number  = {13},
  pages   = {6077},
  doi     = {10.3390/s23136077},
}

@article{fischer2026density,
  author  = {Fischer, Thomas and Middell, Eike and Moradi, Shakiba and von L{\"u}hmann, Alexander},
  title   = {{fNIRS} single-trial decoding improves systematically with higher optode density, model-based noise regression, and image reconstruction},
  journal = {Journal of Neural Engineering},
  year    = {2026},
  volume  = {23},
  number  = {3},
  pages   = {036042},
  doi     = {10.1088/1741-2552/ae782f},
}

@article{khan2020filters,
  author  = {Khan, Rayyan Azam and Naseer, Noman and Saleem, Sajid and Qureshi, Nauman Khalid and Noori, Farzan Majeed and Khan, Muhammad Jawad},
  title   = {Cortical tasks-based optimal filter selection: an {fNIRS} study},
  journal = {Journal of Healthcare Engineering},
  year    = {2020},
  volume  = {2020},
  pages   = {9152369},
  doi     = {10.1155/2020/9152369},
}

@article{durantin2016kalman,
  author  = {Durantin, Gautier and Scannella, S{\'e}bastien and Gateau, Thibault and Delorme, Arnaud and Dehais, Fr{\'e}d{\'e}ric},
  title   = {Processing functional near infrared spectroscopy signal with a {Kalman} filter to assess working memory during simulated flight},
  journal = {Frontiers in Human Neuroscience},
  year    = {2016},
  volume  = {9},
  pages   = {707},
  doi     = {10.3389/fnhum.2015.00707},
}

@article{harrivel2016dynamic,
  author  = {Harrivel, Angela R. and Weissman, Daniel H. and Noll, Douglas C. and Huppert, Theodore and Peltier, Scott J.},
  title   = {Dynamic filtering improves attentional state prediction with {fNIRS}},
  journal = {Biomedical Optics Express},
  year    = {2016},
  volume  = {7},
  number  = {3},
  pages   = {979},
  doi     = {10.1364/BOE.7.000979},
}

@article{kessler2025preprocessing,
  author  = {Kessler, Roman and Enge, Alexander and Skeide, Michael A.},
  title   = {How {EEG} preprocessing shapes decoding performance},
  journal = {Communications Biology},
  year    = {2025},
  volume  = {8},
  number  = {1},
  pages   = {1039},
  doi     = {10.1038/s42003-025-08464-3},
}

@article{khan2018early,
  author  = {Khan, M. Jawad and Ghafoor, Usman and Hong, Keum-Shik},
  title   = {Early detection of hemodynamic responses using {EEG}: a hybrid {EEG-fNIRS} study},
  journal = {Frontiers in Human Neuroscience},
  year    = {2018},
  volume  = {12},
  pages   = {479},
  doi     = {10.3389/fnhum.2018.00479},
}

@article{vorreuther2023twoseconds,
  author  = {Vorreuther, Anna and Bastian, Lisa and Benitez Andonegui, Amaia and Evenblij, Danielle and Riecke, Lars and L{\"u}hrs, Michael and Sorger, Bettina},
  title   = {It takes two (seconds): decreasing encoding time for two-choice functional near-infrared spectroscopy brain--computer interface communication},
  journal = {Neurophotonics},
  year    = {2023},
  volume  = {10},
  number  = {4},
  pages   = {045005},
  doi     = {10.1117/1.NPh.10.4.045005},
}

@article{carr2021sprt,
  author  = {Carr, Sarah J. A. and Chen, Weicong and Fondran, Jeremy and Friel, Harry and Sanchez-Gonzalez, Javier and Zhang, Jing and Tatsuoka, Curtis},
  title   = {Early stopping in experimentation with real-time functional magnetic resonance imaging using a modified sequential probability ratio test},
  journal = {Frontiers in Neuroscience},
  year    = {2021},
  volume  = {15},
  pages   = {643740},
  doi     = {10.3389/fnins.2021.643740},
}

@article{afzalkhan2021duration,
  author  = {Afzal Khan, M. N. and Hong, Keum-Shik},
  title   = {Most favorable stimulation duration in the sensorimotor cortex for {fNIRS}-based {BCI}},
  journal = {Biomedical Optics Express},
  year    = {2021},
  volume  = {12},
  number  = {10},
  pages   = {5939},
  doi     = {10.1364/BOE.434936},
}
```

---

## 7. Checks for the rewritten paper (2026-11-21)

Date: 2026-11-21. Checks the claims the rewritten paper adds: trial order and timing as a
confound, and how published accuracies were evaluated. Nothing in sections 1–6 was redone; rows
L1–L32 and G1–G6 are referred to by number. Method as in the header: local PDFs read with
`pdftotext`, other papers in full text (Europe PMC XML, arXiv, the publisher's PDF through the
Semantic Scholar mirror), quotes verbatim, pages are PDF pages unless a journal page is given.

| # | Claim | Verdict |
|---|---|---|
| 7.1 | Yücel 2021 §3.2.1 recommends pseudo-randomising condition order and ISI | Holds |
| 7.2 | Cui 2010: response peaks about 6 s after onset; 10 s tapping alternating with 20 s rest | Holds; no jitter reported |
| 7.3 | BenchNIRS 44.4 % on Bak 2019 is nested within-subject stratified CV; Bak reported 70.4 % | Holds with a correction (the two numbers differ in more than the evaluation) |
| 7.4 | Buccino 2016's 92.4 % (rest vs task, fNIRS mean + slope): how evaluated | Holds: random 10-fold over trials, stated |
| 7.5 | Bak 2019's "zero-order filter" is zero-phase | Doesn't hold: no forward–backward filtering stated |
| 7.6a | No fNIRS decoding study balances the preceding trial or tests what the order contributes | Holds (narrowed wording below) |
| 7.6b | No fNIRS study uses pre-onset accuracy as a leakage or order check (beyond G6) | Holds; one new close case (Ning 2022, preprint) |
| 7.6c | Fixed alternation and fixed timing in open fNIRS motor datasets | Holds for the OsloMet datasets; Bak 2019 and Zhou 2026 randomise |
| 7.7 | fNIRS random k-fold against block-wise on the same pipeline | One new hit: fNIRSAtlas (arXiv 2026), about 1 point on average |

### 7.1 — `yucel2021best` §3.2.1: holds

§3.2.1 "Experimental design (or 'study design')", p. 6 (journal page 012101-6): "Physiological
confounds that are temporally correlated with the stimulus also need to be considered. For
instance, a participant's breathing pattern may align with the stimulation blocks if they are
presented at regular intervals. This may increase false-positive responses. These issues can be
minimized through thoughtful experimental design that reduces anticipatory effects, for example,
by pseudo-randomizing both the order of conditions and the length of the interstimulus interval.
These considerations may be informative to report when describing the experimental design of the
study."

The reason given is physiology locked to a regular design and anticipation, for response
estimation; it says nothing about decoding. Table 1's checklist (p. 23) asks block and event
designs to report "the order in which the blocks or trials are presented; the duration of each
block or trial; and the duration of interblock or intertrial intervals."

**Wording:** "Best practice recommends pseudo-randomising both the order of conditions and the
interstimulus interval [Yücel 2021, §3.2.1], so that physiology and anticipation can't lock to a
regular design."

### 7.2 — `cui2010speeded`: holds

- p. 1, Introduction: "The hemodynamic response typically peaks about 6s following stimulus
  onset. This delay presents an important challenge for BCI systems using hemodynamic signals: it
  would be prohibitively inconvenient to wait .6s following a mental command for a BCI to respond."
  (".6s" is the PDF text layer's rendering of ">6s".)
- p. 2, Methods, "Experimental procedure": "The task consisted of 10s of finger tapping alternating
  with 20s rest periods. The first participant completed 20 periods of tapping and the remaining
  five participants completed 10. … When the word ``Tap'' appeared on the screen, they began
  tapping the fingers on their right hand at a rate of 3–4 taps per second. When ``xxx'' appeared on
  the screen, they stopped tapping."

Fixed timing: the paper gives single values (10 s, 20 s) and mentions no jitter or randomisation.
With two classes in strict alternation the order is fixed by construction. "Fixed" is a reading of
the description, not the paper's word.

**Wording:** "Cui et al. alternated 10 s of tapping with 20 s of rest, with no jitter reported."

### 7.3 — `benerradi2023benchnirs`: holds with a correction

Evaluation, p. 7 (§2.6, generalised approach): "The outer cross-validation consisted in a group
five-fold cross-validation to leave the test set out … The inner cross-validation consisted in
another group three-fold cross-validation to separate training and validation set. This inner
cross-validation was used for hyperparameter optimisation". Personalised approach, p. 8: "The same
procedure as the generalised approach was used but with each participant of each dataset
individually. The only difference being that the outer and inner cross-validations consisted in
stratified five- and three-fold cross-validations, respectively instead of group k-fold, such that
the class distribution remained balanced in the training, validation, and test sets." Table 5
(p. 12, personalised): Bak 2019, SVC "0.444[14/30]". Comparison, p. 13: "Bak et al. (2019) with
linear SVC using the average for each channel on 5 s moving time windows reached an average
accuracy of 70.4% on their motor execution dataset, compared to 44.4% in our results."

Corrections:

- The two numbers differ in much more than the evaluation. BenchNIRS averaged channels into
  regions of interest (p. 5: "In the end, the shape of each example is 4 × 100, representing 2
  channels of HbO and 2 channels of HbR by 100 time points (10 s of 10 Hz signals)") and used mean,
  standard deviation and slope of whole 10 s epochs. Bak used 20 channels × 2 chromophores × three
  window means (120 features).
- Bak's 70.4 % is leave-one-out over trials within subject with three fixed windows (0–5, 5–10,
  10–15 s), not "5 s moving time windows" (see 7.5).
- BenchNIRS's within-subject split is stratified k-fold; the paper doesn't say whether the folds
  were shuffled or contiguous, so it can't be called block-wise. "Strict" in L5 means nested CV with
  in-fold tuning, not a temporal split.
- BenchNIRS filtered with "an infinite impulse response (IIR) Butterworth filter of order 4" in
  MNE-Python (p. 5); the phase isn't stated (MNE's IIR default is forward–backward, but that is an
  inference, not the paper's text).

**Wording:** "On the same data, a nested within-subject evaluation with region-averaged features
reached 44.4 %, against the 70.4 % the dataset paper reported with leave-one-trial-out [Benerradi
2023; Bak 2019]." Don't present the drop as caused by the evaluation alone.

### 7.4 — `buccino2016hybrid`: holds (evaluation stated)

Source: PLoS ONE 11:e0146610, full text from Europe PMC (PMC4701662).

- Paradigm: "The trials for each block were randomized, but the number of trials were evenly
  distributed, so that for each block 5 trials for each class were acquired." "Every trial started
  with 6 seconds of rest, and the subject was instructed for the following 6 seconds to move
  according to the screen direction (Right Arm, Left Arm, Right Hand, Left Hand) at a self-paced
  rhythm. Every trial lasted 12 seconds".
- Evaluation (Methods, classification): "The performance of each classifier was evaluated by means
  of a 10-fold cross validation. At each iteration, randomly, 90% of the trials served as training
  set, LDA were estimated and the accuracy, i.e. the ratio between correct predictions and the total
  number of predictions, was computed on the remaining 10% of the trials, the testing set.
  Accuracies were computed using features from the interval [+2, +6] s after the task visual cue.
  For the Rest-Task classifier, Rest features were computed from the interval [−4, 0] s before the
  task cue presentation."
- Results (Table 1): "Table 1 shows the performance, in terms of average accuracy among all subjects
  ± its standard deviation, obtained by predicting the label of each time segment using the
  corresponding features (1 s time window with 50% overlap)." 92.4 ± 5.3 % is fNIRS AV-SL, 15
  subjects.
- Preprocessing: "HbO and HbR signals were then filtered with a 4th order IIR Butterworth filter
  between 0.01 and 0.2 Hz." "After the filtering step, both EEG and fNIRS time series of each
  measurement channel were normalized by subtracting the mean and dividing by the standard deviation
  of the entire signals." The filter phase isn't stated; the z-scoring uses the whole recording,
  which can't run online.

So: random 10-fold over trials, offline. The rest window is the 4 s just before the cue of the same
trial, and every trial is 6 s rest then 6 s movement, so rest vs task has fixed timing and fixed
order (rest always precedes task) although the movement type is randomised. The Methods name a
[+2, +6] s window, the Results 1 s segments; the paper doesn't reconcile them.

**Wording:** "92.4 % for rest vs task (random 10-fold over trials, offline; rest taken from the 4 s
before each cue) [Buccino 2016]."

### 7.5 — `bak2019dataset` filter: doesn't hold as zero-phase

Source: Electronics 8:1486, publisher's PDF (MDPI refuses automated download; read from the
Semantic Scholar copy of the same PDF).

- §3.1, p. 4: "The concentration changes with respect to the oxygenated and reduced hemoglobin
  (HbO/R) were band-pass filtered through a zero-order filter implemented by the third-order
  Butterworth filter with a passband of 0.01–0.1 Hz to remove the physiological noises and DC offset.
  The HbO/R values were segmented into epochs ranging from -2 to 28 s relative to the task onset".
  "Phase", "forward", "backward" and `filtfilt` occur nowhere in the paper; the processing was done
  "using MATLAB 2019a" (p. 4).
- §3.2, pp. 4–5: "three time windows in the ranges of 0–5 s, 5–10 s, and 10–15 s within epochs were
  employed to compute the average HbO/R for each of the 20 channels"; "Leave-one-out
  cross-validation (LOOCV) was applied to validate the fNIRS dataset. LOOCV allocates a single trial
  data to a test set and the rest of the trial data to a training set"; "Feature vectors were
  standardized using the mean and standard deviation of the features included in the training set".
- §4.2, p. 5: "The grand average of the ternary classification accuracy was estimated at 70.4% ±
  18.4%."

By the rule for this check, Bak 2019 does **not** count as zero-phase. What the text does show:
the filter ran on the continuous recording before epoching, and evaluation was leave-one-trial-out
within subject. Correction to section 5, G5: "in fixed windows with zero-phase filtering: Bak
2019" should read "in fixed windows; filter phase not stated".

**Wording:** "Bak et al. band-pass filtered the whole recording before epoching (a 'zero-order'
third-order Butterworth; the phase isn't stated) and evaluated leave-one-trial-out."

### 7.6 — Gap searches

#### 7.6a Trial order balanced or tested for decoding: open

No fNIRS decoding or BCI study was found that balances the class of the preceding trial
(first-order counterbalancing) or tests how much of the accuracy the trial order supplies. Closest:

- Designs that randomise class order without testing it: Bak 2019 ("a specific task type was
  displayed at random", p. 2), Zhou 2026 and Shin 2018 (7.6c), Buccino 2016 (7.4; but rest always
  precedes task).
- Esmaelpoor et al. 2026, IEEE TNSRE 34:3190–3198, https://doi.org/10.1109/TNSRE.2026.3709314
  (abstract only): "disrupting temporal structure-either by randomizing trial order or by
  artificially jittering the alignment between stimulus onset and the extracted hemodynamic
  response resulted in substantial reductions in decoding accuracy". This perturbs the model's
  input to show it uses waveform timing; it doesn't test the design's order as a confound.
- The recommendation without a decoding test: Yücel 2021 (7.1).
- Outside fNIRS: Abdoun 2026 (L28), the MEG case with a structure-matched null.

**Narrowed wording:** "We found no fNIRS decoding study that balances the preceding trial's class
or measures what a learnable trial order contributes to accuracy; datasets that randomise the order
[Bak 2019; Zhou 2026] don't test it, and the closest analogue is an MEG re-analysis with a
structure-matched null [Abdoun 2026]."

#### 7.6b Pre-onset accuracy as a check: still open (one new close case)

Nothing beyond Waldert 2012, Bogler 2014 and Zeng 2025 (G6) uses pre-onset accuracy as a check. New
close case:

- Ning, Yücel, von Lühmann, Boas & Sen 2022, bioRxiv, https://doi.org/10.1101/2022.09.06.506821
  (preprint; Europe PMC lists no journal version; abstract checked verbatim, full text read on the
  bioRxiv page): "Surprisingly, the performance was significantly above chance level 1s after cue
  onset, which is well before the peak of the fNIRS response." The authors attribute it to the
  onset of the response; the text doesn't consider anticipation, order or leakage. The design
  jitters the blank interval between trials (14–16 s), places the cue at random among three
  locations, and fits GLM and classifier inside each fold.

**Narrowed wording (addition to G6):** "… and one fNIRS study reports above-chance accuracy 1 s
after the cue, before the response peaks, without testing order or leakage [Ning 2022]."

#### 7.6c Timing of open fNIRS motor datasets

| Dataset | Task / rest | Order | Rest length | Source (quote) |
|---|---|---|---|---|
| Khan 2021 (finger-tapping-2025) | 10 s tap / 10 s rest | fixed, thumb → little finger | fixed | Sensors 21:7943, §2.4, p. 5: "The single trial includes 10 s rest followed by 10 s of the task." |
| Khan 2026 (individual fingers) | 10 s tap / 10 s rest (15 s in S25) | fixed, alternating, thumb → little finger | fixed | §4.1: "each trial containing alternating rest and task blocks. Within a single trial, five blocks of rest and task were presented, with finger-tapping performed sequentially from thumb to little finger." |
| Akhter 2026 (hand gripping) | 10 s grip / 20 s rest | fixed alternation, one task | fixed | Neurophotonics 13:S32604, §2.2: "10 trials of activity versus rest (10-sec activity and 20-sec rest)." |
| Khan 2025 (lower-limb MI) | 5 s MI / 10 s rest | fixed: plantarflexion then dorsiflexion, three times | fixed | Front. Robot. AI 12:1695169: "participants performed an MI task involving ankle plantarflexion, guided by on-screen instructions for a duration of 5 s. This was followed by a 10-s rest period … Subsequently, participants engaged in an MI task involving ankle dorsiflexion for 5 s." |
| Cui 2010 (not open) | 10 s tap / 20 s rest | alternating | fixed (no jitter reported) | 7.2 |
| Buccino 2016 | 6 s rest then 6 s movement, every trial | movement randomised; rest always first | fixed | 7.4 |
| Bak 2019 | 2 s cue, 10 s tap / 17–19 s break | random among three tasks | 17–19 s | Electronics 8:1486, p. 2: "a specific task type was displayed at random"; "an inter-trial break (17–19 s)" |
| Zhou 2026 (ball squeezing) | 1 s cue / 5–15 s ISI | "fully randomized" | randomised, 5–15 s | Neurophotonics 13:S32606: "The stimulus lasted 1 s followed by a randomized interstimulus interval (ISI) of 5 to 15 s." |
| Shin 2018 (word generation; cognitive, not motor) | 10 s task / 13–15 s rest | at random | 13–15 s | Sci. Data 5:180003: "In total, twenty trials (ten WG and ten BL) were repeated at random in each session." |

Not checked: Shin et al. 2017 (IEEE TNSRE, motor imagery and mental arithmetic; paywalled, and the
TU Berlin page doesn't give the timing).

**Narrowed wording:** "Several open motor datasets alternate one task with rest at fixed lengths
[Khan 2021; Khan 2026; Akhter 2026; Khan 2025], while others randomise class order and rest length
[Bak 2019; Zhou 2026]." Don't state a prevalence; nine datasets aren't a survey.

#### Searches (2026-11-21)

Europe PMC REST:

| # | Gap | Query | Hits | Relevant |
|---|---|---|---|---|
| E15 | 6a | `(TITLE_ABS:fNIRS OR TITLE_ABS:"near-infrared spectroscopy") AND (TITLE_ABS:classif* OR TITLE_ABS:decod* OR TITLE_ABS:BCI OR TITLE_ABS:"brain-computer") AND ("trial order" OR "preceding trial" OR "previous trial" OR "trial history" OR "carry-over" OR "carryover" OR "counterbalanc*" OR "sequence effect*" OR "order effect*")` | 24 | 0 |
| E16 | 6a | `(TITLE_ABS:fNIRS OR TITLE_ABS:"near-infrared spectroscopy") AND (TITLE_ABS:classif* OR TITLE_ABS:decod* OR TITLE_ABS:BCI) AND ("fixed order" OR "alternating order" OR "alternated" OR "predictable order" OR "pseudo-random order" OR "pseudorandom order") AND ("confound*" OR "bias*") AND ("order")` | 7 | 0 |
| E17 | 6a | `(TITLE_ABS:fNIRS OR TITLE_ABS:"near-infrared spectroscopy" OR TITLE_ABS:NIRS) AND (classification OR decoding OR "brain-computer interface") AND ("previous trial" OR "preceding trial" OR "trial history") AND (accuracy) AND (label OR labels)` | 5 | 0 |
| E18 | 6a | `(fNIRS OR "near-infrared spectroscopy") AND ("brain-computer interface" OR decoding) AND ("first-order counterbalanc*" OR "carry-over effect*" OR "carryover effect*" OR "transition probabilit*")` | 5 | 0 |
| E19 | 6a | `(fNIRS OR "near-infrared spectroscopy") AND (classification OR decoding) AND ("randomized order" OR "randomised order" OR "random order") AND ("fixed order" OR "alternating") AND ("accuracy") AND (TITLE_ABS:order OR TITLE_ABS:randomi* OR TITLE_ABS:sequence)` | 7 | 0 |
| E20 | 7 | `(TITLE_ABS:fNIRS OR TITLE_ABS:"near-infrared spectroscopy") AND (classif* OR decod*) AND ("leave-one-run-out" OR "leave-one-session-out" OR "leave-one-block-out" OR "block-wise" OR "blockwise" OR "chronological split") AND ("random k-fold" OR "random cross-validation" OR "shuffled" OR "k-fold cross-validation") AND (inflat* OR overestimat* OR optimistic)` | 1 | 0 (Wang 2025, domain adaptation) |
| E21 | 7 | `(TITLE_ABS:fNIRS) AND (TITLE_ABS:"cross-validation" OR TITLE_ABS:"data splitting" OR TITLE_ABS:"evaluation") AND (TITLE_ABS:inflat* OR TITLE_ABS:overestimat* OR TITLE_ABS:optimistic OR TITLE_ABS:bias*) AND (FIRST_PDATE:[2024-01-01 TO 2026-12-31])` | 10 | 0 (Süzen 2026: leakage in short-channel correction benchmarks, not decoding) |

PubMed. `P` stands for `(fNIRS[tiab] OR "functional near-infrared"[tiab] OR "near-infrared
spectroscopy"[tiab] OR NIRS[tiab])`.

| # | Gap | Query | Hits | Relevant |
|---|---|---|---|---|
| P10 | 6a | `P AND (classif*[tiab] OR decod*[tiab] OR BCI[tiab] OR brain-computer[tiab]) AND ("trial order"[tiab] OR "previous trial"[tiab] OR "preceding trial"[tiab] OR "trial history"[tiab] OR "carry-over"[tiab] OR carryover[tiab] OR counterbalanc*[tiab] OR "order effect"[tiab] OR "order effects"[tiab] OR "sequence effects"[tiab])` | 1 | Esmaelpoor 2026 (partial) |
| P11 | 6b | `P AND (classif*[tiab] OR decod*[tiab] OR BCI[tiab]) AND ("pre-stimulus"[tiab] OR prestimulus[tiab] OR "pre-onset"[tiab] OR "before onset"[tiab] OR "before the onset"[tiab] OR "prior to onset"[tiab] OR anticipat*[tiab])` | 11 | 0 |
| P12 | 6a/b | `P AND (classif*[tiab] OR decod*[tiab] OR BCI[tiab]) AND (leakage[tiab] OR confound*[tiab] OR "sanity check"[tiab] OR "null model"[tiab] OR "shuffled labels"[tiab] OR "permuted labels"[tiab]) AND (temporal[tiab] OR order[tiab] OR timing[tiab] OR design[tiab])` | 5 | Premchand 2023 (cue timed to respiration: physiology, not order) |
| P13 | 6c | `P AND ("open-access"[tiab] OR "open access"[tiab] OR "public dataset"[tiab] OR "open dataset"[tiab]) AND (motor[tiab] OR tapping[tiab] OR "motor imagery"[tiab] OR movement[tiab]) AND (dataset[tiab])` | 14 | Khan 2026, Akhter 2026, Zhou 2026, Khan 2025, Shin 2017 |

Web search (mode in brackets):

| # | Gap | Query | Relevant |
|---|---|---|---|
| W12 | 6a | [extended] `fNIRS brain-computer interface trial order predictable alternating rest task classifier exploits previous trial confound decoding accuracy randomized order` | 0 |
| W13 | 6a/b | [extended] `decoding accuracy above chance before stimulus onset "trial order" OR "sequence" confound previous trial leakage counterbalanced EEG fMRI fNIRS classifier history` | Abdoun 2026 (already L28); EEG/MEG only |
| W14 | 6b | [extended] `fNIRS decoding "before stimulus onset" OR "pre-stimulus" OR "baseline window" classification accuracy above chance control leakage trial order analysis` | Ning 2022; Adeika 2026 (already in G6) |
| W15 | 6c | [standard] `Shin 2016 open access dataset hybrid brain-computer interfaces EEG NIRS motor imagery task 10 s rest 15-17 s random` | timing not found |
| W16 | 7 | [extended] `fNIRS classification "leave-one-run-out" OR "block-wise cross-validation" versus random k-fold accuracy drop same pipeline temporal leakage 2024 2025 2026` | fNIRSAtlas |
| W17 | 7.5 | [standard, extended] two queries on Bak 2019's "zero-order filter" | the paper itself; later reusers call it zero-phase without evidence |

Google Scholar wasn't used (no automated access). The Semantic Scholar API was used only to locate
the Bak PDF.

### 7.7 — random k-fold against block-wise on the same fNIRS pipeline: one new hit

Mäkelä & Ruotsalo 2026, "fNIRSAtlas: A Large-Scale Benchmark for Functional Near-Infrared
Spectroscopy Classification", arXiv:2611.10082v1 (6 Nov 2026, unrefereed), Appendix K, pp. 26–27:
"Within-subject results use stratified 5-fold cross-validation with shuffled trials, which means that
test trials can be recorded close in time to training trials." "We split each subject's trials into
5 consecutive blocks. Each block was used once as the test set, with the model trained on the other
four. All other steps were the same as in the main within-subject evaluation." "Blocked splits
lowered mean accuracy from 59.9% to 58.6%, and accuracy dropped in 16 of 23 tasks (Wilcoxon
signed-rank test, W = 70, n = 22, p = 0.068)." "Without them, the mean drop was 0.3 instead of 1.3
points, so in most tasks the choice of split had little effect on accuracy." Table 12: Bak2019
78.2 → 77.6 (−0.6), Buccino2016 60.8 → 59.6 (−1.2). The pipeline filters the whole recording
offline ("A finite impulse response band-pass filter is applied with a low cutoff frequency of 0.01
Hz and a high cutoff frequency of 0.1 Hz") and classifies baseline-corrected epochs, not sliding
windows over a continuous stream.

This cuts against a general "random k-fold inflates fNIRS accuracy" claim: on trial-locked epochs
with baseline correction, blocked splits cost about a point. Our larger gap has to be framed as
specific to windows over continuous data and to the order effect, not as typical.

**Wording:** "On trial-locked, baseline-corrected epochs, contiguous splits cost about one point
across 23 fNIRS tasks [Mäkelä 2026]; the gap we find arises with windows over continuous data and a
learnable order."

### 7.8 New BibTeX entries

Crossref, checked 2026-11-21. Crossref's author lists for the two Neurophotonics entries are
incomplete; those are taken from Europe PMC. None of these is in references.bib.

```bibtex
@misc{makela2026fnirsatlas,
  author        = {M{\"a}kel{\"a}, Kalle and Ruotsalo, Tuukka},
  title         = {{fNIRSAtlas}: a large-scale benchmark for functional near-infrared spectroscopy classification},
  year          = {2026},
  eprint        = {2611.10082},
  archivePrefix = {arXiv},
  doi           = {10.48550/arXiv.2611.10082},
}

@misc{ning2022attended,
  author       = {Ning, Matthew and Y{\"u}cel, Meryem A. and von L{\"u}hmann, Alexander and Boas, David A. and Sen, Kamal},
  title        = {Decoding attended spatial location during complex scene analysis with {fNIRS}},
  year         = {2022},
  howpublished = {bioRxiv},
  doi          = {10.1101/2022.09.06.506821},
}

@article{esmaelpoor2026cnn,
  author  = {Esmaelpoor, J. and Mao, D. and Wunderlich, J. and Henshall, K. and Balasubramanian, G. and Fakhry, M. and McKay, C. and Gao, D. X.},
  title   = {{CNN}-based modeling reveals temporal brain dynamics of auditory intensity processing},
  journal = {IEEE Transactions on Neural Systems and Rehabilitation Engineering},
  year    = {2026},
  volume  = {34},
  pages   = {3190--3198},
  doi     = {10.1109/TNSRE.2026.3709314},
}

@article{akhter2026gripping,
  author  = {Akhter, Jamila and Nazeer, Hammad and Naseer, Noman},
  title   = {{fNIRS} dataset of motor hand-gripping activity using the {NIRSport2} system},
  journal = {Neurophotonics},
  year    = {2026},
  volume  = {13},
  number  = {S3},
  pages   = {S32604},
  doi     = {10.1117/1.NPh.13.S3.S32604},
}

% First names of Zhou and Gao weren't in Crossref or Europe PMC; complete them from the article.
@article{zhou2026multidistance,
  author  = {Zhou, S. and Rogers, De'Ja and Boas, David A. and Y{\"u}cel, Meryem A. and Gao, Y.},
  title   = {Open-access multidistance {fNIRS} dataset generated during ball-squeezing and motion-artifact induction tasks},
  journal = {Neurophotonics},
  year    = {2026},
  volume  = {13},
  number  = {S3},
  pages   = {S32606},
  doi     = {10.1117/1.NPh.13.S3.S32606},
}

@article{khan2025lowerlimb,
  author  = {Khan, Haroon and Nazeer, Hammad and Minhas, Hamza Shabbir and Naseer, Noman and Mirtaheri, Peyman},
  title   = {Open-access {fNIRS} dataset for motor imagery of lower-limb knee and ankle joint tasks},
  journal = {Frontiers in Robotics and AI},
  year    = {2025},
  volume  = {12},
  pages   = {1695169},
  doi     = {10.3389/frobt.2025.1695169},
}

@article{shin2018dataset,
  author  = {Shin, Jaeyoung and von L{\"u}hmann, Alexander and Kim, Do-Won and Mehnert, Jan and Hwang, Han-Jeong and M{\"u}ller, Klaus-Robert},
  title   = {Simultaneous acquisition of {EEG} and {NIRS} during cognitive tasks for an open access dataset},
  journal = {Scientific Data},
  year    = {2018},
  volume  = {5},
  pages   = {180003},
  doi     = {10.1038/sdata.2018.3},
}
```
