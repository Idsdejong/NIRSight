# Early and real-time (causal, online) fNIRS decoding: time course of decodable information and latency-reducing methods

Context for the report writer: the project decodes right-hand finger tapping (rest vs tap, up to rest + 5 fingers) within each subject. The main dataset is NIRSport 2: 10.17 Hz, 20 long channels, no short channels, 10 s tap / 10 s rest, 20 s from one onset to the next. Calibration uses blocks 1–3 and testing uses blocks 4–5, all strictly causal. Labels used throughout:
- **[WS] / [CS]**: within-subject vs cross-subject evaluation.
- **[OFF] / [ON]**: offline evaluation vs a real online system.
- **[NC?]**: preprocessing that is non-causal or not stated as causal.

Most of the literature below is [WS][OFF], uses small samples (n = 3–8), and usually does not say whether its filters are causal.

---

## 1. Initial dip / early HbR–HbO changes (0–3 s): is information present, and how reliable is it?

### Takeaway
Keum-Shik Hong's group reports above-chance decoding from 0–2.5 s windows built on the "initial dip". Examples: 74.9% for 2-class finger tapping with a 2.5 s window, and 69.1% for 3-class mental tasks with a 0–2 s window. All of these results are offline, within-subject and from small samples (about 3–8 subjects), mostly from a single lab, and the filters are usually zero-phase or unstated. Hong & Zafar's own review calls the fNIRS initial dip promising but unresolved. Treat it as a weak, unreliable signal, not a dependable feature.

### Cited Findings
- **Review: Hong & Zafar (2018), "Existence of Initial Dip for BCI: An Illusion or Reality", Front. Neurorobot. 12.**
  - Concludes the dip is unlikely to be an artifact, because it appears across ISOI (intrinsic optical imaging), fMRI and fNIRS. Attributes conflicting findings to differences in methods, physiology and modality.
  - Says "significant research is still needed" on analysis methods and fNIRS SNR before the dip is usable for BCI.
  - [Frontiers](https://www.frontiersin.org/journals/neurorobotics/articles/10.3389/fnbot.2018.00069/full)
- **Dip timing, as summarized in the same review:**
  - Dip peaks at about 2–2.5 s and the dip phase ends at about 3.5–4.5 s.
  - In fMRI the dip peaks at about 2 s, lasts about 4 s, and is about 1/3 of the main-response peak.
  - Vascular delay is 0.1–2 s, and fNIRS has an inherent onset delay of about 2 s.
  - [Hong & Zafar 2018](https://www.frontiersin.org/journals/neurorobotics/articles/10.3389/fnbot.2018.00069/full)
- **Early-window BCI accuracies (Table 5 of the same review; all small offline studies, no pooled statistics):**
  - Zafar & Hong 2017: 3 mental-task commands, 2.5 s window, LDA, **57.5%**.
  - Li et al. 2017: hand grasping, 2 commands, 2 s window, SVM, **85.5%** for fNIRS alone and **91.0%** for hybrid EEG-fNIRS.
  - Khan & Hong 2017: 4 mental-task commands, 2 s window, LDA, **75.6%**.
  - **Zafar & Hong 2018: finger tapping, 2 commands, 2.5 s window, LDA, 74.9%** (the closest analogue to this project).
  - [Hong & Zafar 2018](https://www.frontiersin.org/journals/neurorobotics/articles/10.3389/fnbot.2018.00069/full)
- **Speed-accuracy trade-off (Zafar & Hong, 3 prefrontal mental tasks):** using initial-dip detection "can reduce the command generation time from 7 sec to 2.5 sec" while accuracy falls from **65.9% to 57.5%** (3-class, chance 33%). [IEEE / ResearchGate record](https://www.researchgate.net/publication/323059188_Classification_of_prefrontal_and_motor_cortex_initial_dips_for_fNIRS-based-BCI)
- **Dual threshold circles in vector phase analysis (3-class prefrontal: mental arithmetic, counting, puzzle):**
  - 8 subjects, offline, mean accuracy **69.12% with a 0–2 s window**.
  - An earlier single-circle study reported 66.6% using signal mean and minimum in a 0–2.5 s window.
  - The circles are meant to suppress false detections from resting-state fluctuations and large task-period swings.
  - [IEEE 8971531](https://ieeexplore.ieee.org/document/8971531)
- **How vector phase analysis works:**
  - (ΔHbO, ΔHbR) are plotted as a trajectory. The Yoshino & Kato (2012) scheme splits it into 8 phases and treats phases 1–5 as dip phases.
  - Hong & Naseer (2016) added a single threshold circle. Zafar & Hong (2018) added an outer circle with ratio ρ = 0.3. The review gives no detection rates for the dual-circle method.
  - [Hong & Zafar 2018](https://www.frontiersin.org/journals/neurorobotics/articles/10.3389/fnbot.2018.00069/full); [PubMed 26971785](https://pubmed.ncbi.nlm.nih.gov/26971785)
- **Prediction to cut detection lag:** Hong & Naseer (2016) combined the single threshold circle with an ARMAX q-step-ahead predictor and report a detection delay of about **0.9 s**. The review warns that large non-dip fluctuations that cross the circle can still be misread as dips. [PubMed 26971785](https://pubmed.ncbi.nlm.nih.gov/26971785); [Hong & Zafar 2018](https://www.frontiersin.org/journals/neurorobotics/articles/10.3389/fnbot.2018.00069/full)
- **A later Frontiers in Neurorobotics paper (2020) says even 0–2 s or 0–2.5 s windows are "still too large" for real-time BCI** and proposes predicting HbO/HbR signals to shorten onset delay. [Frontiers fnbot.2020.00010](https://www.frontiersin.org/articles/10.3389/fnbot.2020.00010)

### Inferences
- The dip evidence base is thin: a handful of Hong-lab studies with n of about 3–8, offline, with filters that are often zero-phase or unspecified [NC?]. There is no large independent replication in fNIRS-BCI and no reported online use.
- A zero-phase band-pass (for example 0.01–0.15 Hz Butterworth with filtfilt) has an impulse response several seconds long in both time directions. It can therefore leak the main response at 4–7 s backwards into a "0–2 s" window. Early-window accuracies computed on zero-phase-filtered data may overstate what a causal system can reach. Any re-implementation should use causal filtering only.
- **Implication for the project:** 2.5 s initial-dip features gave 74.9% for 2-class finger tapping [WS][OFF]. A realistic causal expectation for rest vs tap at 2–3 s after onset is therefore modestly above chance, not reliable. Individual fingers are unlikely to separate in the dip window, because the dip is about 1/3 of the main response and finger maps overlap.
- In Sport 2 the previous trial's undershoot overlaps each onset (20 s onset-to-onset). During the dip window ΔHbO is still recovering upward and ΔHbR downward. This baseline trend can push the vector-phase trajectory into or out of "dip" phases independently of the new trial, so the baseline trend must be modelled or forecast first.

### Gaps
- No detection rates (dips found per trial or per subject) were retrieved for the dual-circle method. No replication by an independent lab using causal processing was found.
- Exact filter specifications (zero-phase or causal) for Zafar & Hong 2017/2018 were not confirmed.
- The full text of Zafar & Hong 2018 (finger tapping, 74.9%) was not retrieved, so subject count and validation details are unverified.

---

## 2. Accuracy vs window length / decision time; how many seconds for rest-vs-task above chance; time to peak

### Takeaway
The hemodynamic response peaks about 5–7 s after onset, and standard fNIRS-BCI feature windows are 5–10 s or longer, for example 2–7 s. Window position matters a lot: in one 3-class study, accuracy ranged from 50% for a 0–5 s window to 83.3% for a 2–7 s window. The strongest causal-style motor result is Cui et al. 2010 (finger tapping, 10 Hz, within-subject, train on the first half and test on the second). Using recent signal history, HbO+HbR together and multichannel patterns, they halved onset detection latency from about 4.8 s to about 2.4 s.

### Cited Findings
- **Cui, Bray & Reiss (2010), "Speeded NIRS response detection", PLoS ONE 5(11):e15474.** This study is the closest match to the project design.
  - Design: 6 subjects, right-hand finger tapping at 3–4 Hz, 10 s tap / 20 s rest, Hitachi ETG-4000 with 48 channels over bilateral motor cortex at 10 Hz.
  - Classifier: linear SVM evaluated at every sample.
  - Validation: within-subject, trained on the first half of trials and tested on the second half [WS].
  - Preprocessing: exponential moving averages, described as "an efficient real-time method" (likely causal, but not stated explicitly).
  - [PLoS ONE](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0015474)
- **Cui et al. timing results:**
  - One oxy-Hb channel: onset delay about 6 s, offset delay 1.6 s (participant 1, example trial).
  - Adding 2 s of amplitude history: onset delay about 4 s, offset delay 0.2 s. Even 0.5 s of history cut onset delay from 6 s to 3.5 s; accuracy plateaued after about 1 s of history.
  - 9-channel pattern: onset delay 1.2 s (participant 1).
  - Group, full feature set vs baseline: accuracy +7.7% (p = 0.004), mean onset delay down 2.4 s to **2.4 s**, offset delay down 1.3 s to 0.5 s. The abstract states latency "can be reduced by 50%" (4.8 s to 2.4 s).
  - [PLoS ONE](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0015474)
- **Cui et al. feature findings:**
  - First- and second-order gradients performed about the same as amplitude history, so derivatives added nothing.
  - HbO and HbR performed similarly. Using both added 2.4% accuracy and cut onset delay by 0.3 s.
  - Total Hb performed worst. CBSI-corrected HbO was about the same as HbO.
  - The authors recommend optimizing features per participant.
  - [PLoS ONE](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0015474)
- **Cui et al. state that the HRF typically peaks about 6 s after stimulus onset.** [PLoS ONE](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0015474)
- **Window position matters: Hong, Naseer & Kim (2015), 3-class prefrontal + motor fNIRS-BCI (motor imagery + mental arithmetic):** individual accuracies ranged from **50% (0–5 s window) to 83.3% (2–7 s window)**. [ScienceDirect](https://www.sciencedirect.com/science/article/abs/pii/S0304394014009744); [PubMed](https://pubmed.ncbi.nlm.nih.gov/25529197/)
- **Long windows in motor-imagery work:** one study reports the 11–20 s window gave significantly higher accuracy (minimum 91%) than other windows. A motor-execution study used a 15 s window shifted by 5 s to compensate for hemodynamic delay. [search summary of Frontiers/ResearchGate results](https://www.frontiersin.org/journals/human-neuroscience/articles/10.3389/fnhum.2018.00479/full)
- **Khan, Ghafoor & Hong (2018), Front. Hum. Neurosci.:**
  - Hybrid EEG-fNIRS studies "in most cases" used windows over 5 s, and Tomita et al. (2014) used 10 s.
  - fNIRS components of hybrid probability-score methods take "around 6 s".
  - Initial-dip studies used 2–2.5 s windows.
  - [Frontiers](https://www.frontiersin.org/articles/10.3389/fnhum.2018.00479/full)
- **The Hong & Zafar review gives the generic fNIRS onset delay as about 2 s.** [Frontiers](https://www.frontiersin.org/journals/neurorobotics/articles/10.3389/fnbot.2018.00069/full)

### Inferences
- **Expected latency for rest vs tap in Sport 2:**
  - Cui et al. used a very similar paradigm and sampling rate, with a within-subject temporal split much like blocks 1–3 vs 4–5. They reached a mean onset detection delay of about 2.4 s with multichannel (48 ch) history features.
  - Sport 2 has only 20 long channels and no short channels, so a realistic causal target is first reliable detection at about 2.5–4 s. Near-peak accuracy should come at about 5–7 s, at the HRF peak.
- **Practical feature design:** use the last 0.5–2 s of HbO and HbR from several channels as a stacked feature vector, re-evaluated at every sample. This beats a single-channel mean or slope for latency. Explicit derivatives add little once amplitude history is included.
- **Finger discrimination:** separating 5 fingers depends on small spatial-pattern differences in amplitude. SNR is highest near the 5–7 s peak, so finger-level decisions will probably need windows reaching 5–8 s even if rest vs tap is detectable earlier. A two-stage design (early tap detection, then later finger identity) matches this time course.
- **Window placement:** the 0–5 s vs 2–7 s gap (50% vs 83.3%) shows that windows starting at onset are diluted by pre-response samples. Causally, a rolling window ending at time t should be about 2–5 s long, and a decision should not be expected before about 3 s.

### Gaps
- No published accuracy-vs-decision-time curve was found for **individual finger** classification in fNIRS.
- The Naseer & Hong 2015 review ([Frontiers](https://www.frontiersin.org/articles/10.3389/fnhum.2015.00003/full)) was found but not read, so its summary table of window sizes is not quoted here.
- No cross-subject early-window results were found; everything retrieved is within-subject.

---

## 3. Online / real-time fNIRS systems: sliding windows, adaptive estimators (Kalman, RLS, real-time GLM), causal motion correction, causal filtering, online baseline

### Takeaway
The established causal toolkit includes:
- a Kalman-filter (state-space) GLM, updated per sample, with AR prewhitening and robust weighting for motion (Barker et al. 2016);
- RLS with a forgetting factor for noise removal and HRF extraction;
- exponential moving averages as cheap causal smoothers;
- sliding-window classifiers evaluated at every sample.

Online GLM equivalents exist and converge to offline estimates. The main pitfalls are zero-phase filtering and fitting the GLM or HRF on the full dataset; both leak test information.

### Cited Findings
- **Barker, Rosso, Sparto & Huppert (2016), Neurophotonics 3(3):031410, "Correction of motion artifacts and serial correlations for real-time fNIRS":**
  - Adapts the linear Kalman filter for online estimation that is robust to systemic physiology and motion. It uses AR-based prewhitening plus robust (iteratively reweighted) regression, the causal counterpart of the offline AR-IRLS method.
  - Real-time correction must be "forward directed", using only past samples. Wavelet and spline methods use data before and after an artifact, so they are retrospective only.
  - The online estimator converged to the offline model in simulation and real data, and both outperformed OLS.
  - [SPIE](https://biomedicaloptics.spiedigitallibrary.org/journals/neurophotonics/volume-3/issue-03/031410/Correction-of-motion-artifacts-and-serial-correlations-for-real-time/10.1117/1.NPh.3.3.031410.full); [Stony Brook record](https://researchconnect.stonybrook.edu/en/publications/correction-of-motion-artifacts-and-serial-correlations-for-real-t/)
- **Offline predecessor (Barker, Aarabi & Huppert, 2013, Biomed. Opt. Express):** AR-based robust regression outperformed OLS with no motion correction, wavelet correction and spline correction under physiological and motion noise. [PMC3756568](https://pmc.ncbi.nlm.nih.gov/articles/PMC3756568)
- **von Lühmann, Ortega-Martinez, Boas & Yücel (2020), Front. Hum. Neurosci. 14:30, on the GLM for single-trial classification:**
  - Online use requires a state-space (Kalman) form of the GLM that updates coefficients at every time step. Prior work cited: Diamond et al. 2006, Abdelnour & Huppert 2009, Hu et al. 2010, Gagnon et al. 2011.
  - The online version was not implemented or validated in this paper.
  - [Frontiers](https://www.frontiersin.org/journals/human-neuroscience/articles/10.3389/fnhum.2020.00030/full)
- **von Lühmann et al. 2020, cross-validation pitfalls:**
  - Fitting the GLM on the whole dataset before cross-validation is "methodologically wrong" and leaks test information.
  - Their fix: in each fold, estimate the channel- and subject-specific HRF from training trials only, then estimate single-trial β for test trials with the test interval excluded from the HRF fit.
  - Their pipeline itself uses a **zero-phase** 6th-order Butterworth low-pass at 0.5 Hz without flagging it [NC?].
  - [Frontiers](https://www.frontiersin.org/journals/human-neuroscience/articles/10.3389/fnhum.2020.00030/full)
- **von Lühmann et al. 2020, feature results:**
  - Single-trial GLM β gave separability r² of 0.165 with a short-channel GLM vs 0.076 without; slope 0.166 vs 0.102; mean 0.163 vs 0.107.
  - Mean accuracy gain +7.4% for REST vs STIM (regularized LDA, 10-fold CV, 14 subjects, 48 channels, synthetic HRFs added to resting data).
  - Caveat: with a fixed HRF shape, inactive channels can show false similarity between conditions, so channel and feature selection should be done on training data only.
  - [Frontiers](https://www.frontiersin.org/journals/human-neuroscience/articles/10.3389/fnhum.2020.00030/full)
- **RLS with an exponential forgetting factor for fNIRS noise removal and HRF extraction (BioMed. Eng. OnLine, 2018):** applied both offline and online, compared against a Kalman filter, low-pass filtering and ICA. The authors present it as especially suited to real-time and mobile use. [BioMed Eng OnLine](https://link.springer.com/article/10.1186/s12938-018-0613-2)
- **Other causal motion and artifact methods:**
  - Kalman filtering of NIR motion artifacts without extra sensors.
  - ARMA-based state-space Kalman (2013, compared with AR).
  - A square-root cubature Kalman filter with a weighted-moving-average model for online artifact rejection.
  - A CNN-based approach reporting 0.53 ms processing per sample.
  - [JIOHS 2013 PDF](https://www.researching.cn/ArticlePdf/m00092/2013/6/4/JIOHS-2013-04-1350035.pdf); [Frontiers 2024](https://frontiersin.org/journals/neuroscience/articles/10.3389/fnins.2024.1432138/text); [IEEE 9268412](https://ieeexplore.ieee.org/abstract/document/9268412)
- **Turbo-Satori (Lührs & Goebel, Neurophotonics 4(4):041504, 2017):** real-time fNIRS neurofeedback/BCI toolbox with real-time filtering and motion-correction steps. The full text could not be retrieved, so its exact filters and incremental GLM details are unverified here. [SPIE](https://astronomicaltelescopes.spiedigitallibrary.org/journals/neurophotonics/volume-4/issue-04/041504/Turbo-Satori--a-neurofeedback-and-braincomputer-interface-toolbox-for/10.1117/1.NPh.4.4.041504.full)
- **Cui et al. (2010) used exponential moving averages (α = 100 long, 20 short) as a real-time smoother** with a per-sample SVM decision. [PLoS ONE](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0015474)
- **Khan et al. (2018) used 4th-order Butterworth filters at 0.01 and 0.15 Hz** and did not state whether they were zero-phase [NC?]. Their analysis appears offline, although they claim decisions could run in real time. [Frontiers](https://www.frontiersin.org/articles/10.3389/fnhum.2018.00479/full)
- **RLS, Kalman filtering and GLS are formally linked:**
  - RLS is a special case of the Kalman filter under a state-space model.
  - The Kalman estimate at time t equals the GLS solution computed on data up to time t. This justifies a Kalman-GLM as the exact causal version of the offline GLM.
  - [Berkeley EECS225A notes](https://people.eecs.berkeley.edu/~jiantao/225a2020spring/scribe/EECS225A_Lecture_15.pdf); [Menke note](https://www.ldeo.columbia.edu/users/menke/research_notes/menke_research_note248.pdf)

### Inferences
- **Filter phase delay. These are standard filter-theory calculations, not taken from a source; the project should verify them numerically:**
  - A causal Butterworth low-pass has DC group delay equal to the sum of the pole real-part magnitudes divided by ω_c. For order 4 that sum is 2.613 and for order 2 it is 1.414.
    - Order 4 at f_c = 0.5 Hz: about 0.83 s. At 0.2 Hz: about 2.1 s. At 0.1 Hz: about 4.2 s.
    - Order 2 at 0.5 Hz: about 0.45 s.
  - A linear-phase FIR with N taps delays by (N−1)/(2·fs). A 101-tap FIR at 10.17 Hz delays about 4.9 s, which is unacceptable for early decoding.
  - Recommendation: use a low-order IIR low-pass at a high cutoff (0.5–1 Hz, or none, letting the classifier or Kalman filter handle noise). Remove drift with a very-low-cutoff causal high-pass, or better, with drift and polynomial regressors in a Kalman-GLM.
  - Avoid filtfilt anywhere in evaluation, including on calibration data whose filtered features feed a model applied causally at test time. Otherwise features differ in phase between calibration and test.
- **Online baseline correction:** the usual fixed pre-onset baseline (mean of −2 to 0 s) fails here because the previous trial's undershoot is still evolving at onset. Better options: (a) a causal forecast of the baseline trajectory (AR, Kalman-GLM carrying past-trial regressors, or a forecasting model); or (b) subtracting the baseline value at onset plus a linear-trend extrapolation.
- **Recommended default for the project:** a Kalman-GLM per channel and chromophore with these regressors:
  - drift terms;
  - one canonical-HRF (or FIR/basis) regressor per past onset, including the previous trial, so carry-over is modelled;
  - optional global-mean/PCA nuisance regressors.

  Use AR(p) prewhitening of the innovations, with p fitted on calibration blocks. Classify on the running β (task amplitude), its z-statistic, or the innovation (residual) pattern. This is the principled causal analogue of the offline single-trial GLM.

### Gaps
- No published fNIRS work found reporting **online** accuracy vs latency for a Kalman-GLM front end with a classifier, for finger tasks.
- The Turbo-Satori pipeline details and latency figures could not be retrieved.
- Numerical results from Barker et al. 2016 (online vs offline agreement metrics) were not retrieved; only the qualitative abstract claims are available.

---

## 4. Physiological noise removal without short-separation channels; carry-over / overlapping HRFs

### Takeaway
Without short channels the options are spatial methods (global mean or PCA component removal across the 20 channels), reference-signal adaptive filters (accelerometer/IMU, if recorded), and data-driven AR/Kalman modelling. All of them risk removing task signal, because in block designs systemic (blood-pressure-driven) changes can be time-locked to the task and resemble the HRF. Bilateral tapping-related activity can also be widespread enough to load on a "global" component. Overlapping HRFs are handled by GLM or deconvolution with regressors for every past onset; a Kalman-GLM does this causally.

### Cited Findings
- **Spatial global/local separation without short channels (Zhang, Noah & Hirsch 2016, Neurophotonics 3(1):015004):**
  - Separates global and local components using the spatial pattern across channels.
  - Motivation: temporal regression is unreliable when the systemic waveform correlates with the task response, and blood pressure and flow can resemble task responses in block designs.
  - [PMC4742567](https://pmc.ncbi.nlm.nih.gov/articles/PMC4742567); [SPIE PDF](https://spiedigitallibrary.org/journals/neurophotonics/volume-3/issue-1/015004/Separation-of-the-global-and-local-components-in-functional-near/10.1117/1.NPh.3.1.015004.pdf)
- **Comparison of spatial PC filtering with short-channel temporal separation (Neurophotonics 2020):** the two gave similar results. Adding a second short-channel principal component removed more non-neural signal. [PMC7881368](https://pmc.ncbi.nlm.nih.gov/articles/PMC7881368)
- **Even short-channel temporal regression can remove localized task signal and reduce sensitivity** (Hirsch group). [UCL PDF](https://discovery.ucl.ac.uk/10060356/1/041409_1.pdf)
- **A study without short channels (Frontiers 2017) found that the choice of multichannel correction method "had a considerable influence" on the outcome.** [Frontiers 2017](https://www.frontiersin.org/journals/human-neuroscience/articles/10.3389/fnhum.2017.00641/epub)
- **Accelerometer-referenced adaptive filtering:**
  - Uses a least-squares adaptive filter with acceleration as the reference input.
  - Assumes motion effects on fNIRS channels are linearly (or monotonically) related to the reference.
  - Full IMU signals (accelerometer, gyroscope, magnetometer) estimate artifacts better than accelerometer alone.
  - Reference-free alternatives include Wiener filtering and wavelet methods (wavelets are non-causal).
  - [Maynooth PDF](https://mural.maynoothuniversity.ie/id/eprint/3644/1/SMcL_fNIRS.pdf); [Algorithms 2015](https://boris.unibe.ch/74328/1/algorithms-08-01052.pdf); [BioMed Eng OnLine](https://biomedical-engineering-online.biomedcentral.com/track/pdf/10.1186/s12938-018-0554-9)
- **tCCA (temporally embedded CCA) nuisance regressors** combine auxiliary signals (short channels, accelerometer, respiration, blood pressure) and need a few minutes of resting data to train. von Lühmann et al. say gains are largest with few trials. This requires auxiliary channels, which Sport 2 lacks unless NIRSport 2 accelerometer data were saved. [Frontiers](https://www.frontiersin.org/journals/human-neuroscience/articles/10.3389/fnhum.2020.00030/full)
- **von Lühmann et al. warn that their simulation contained no task-evoked systemic changes.** In real tasks, time-locked scalp and systemic signals can be exploited by classifiers. [Frontiers](https://www.frontiersin.org/journals/human-neuroscience/articles/10.3389/fnhum.2020.00030/full)
- **The same paper's simulation used random inter-stimulus intervals of 0–6 s with 15 s HRFs, so trials overlapped, but how overlap was handled is not described.** [Frontiers](https://www.frontiersin.org/journals/human-neuroscience/articles/10.3389/fnhum.2020.00030/full)

### Inferences
- **Global-signal and PCA risk specific to Sport 2:**
  - Right-hand finger tapping drives contralateral (left) motor cortex strongly, plus some ipsilateral activity, and systemic changes during 10 s tapping blocks are likely task-locked.
  - Removing the 20-channel mean or the first PC can therefore remove (a) task-locked systemic signal, which may actually help "rest vs tap" detection even though it is not neural, and (b) part of the neural response.
  - Safer causal variants:
    - estimate the PCA/global spatial filter on **rest periods only** in calibration blocks 1–3, then project it out causally at test time;
    - use the ipsilateral (right-hemisphere) channel mean as a nuisance regressor for left-hemisphere channels, accepting some ipsilateral-activation loss;
    - compare decoding with and without the filter on the calibration blocks.
- **Finger discrimination** depends on local spatial differences. A global-component removal that whitens shared variance may help by removing common-mode signal shared by all fingers.
- **Carry-over handling (causal):** at 20 s onset-to-onset, the undershoot of trial k−1 (roughly 10–20 s after its onset) overlaps the early part of trial k. Options:
  - Kalman-GLM with an HRF regressor for every past onset (the onsets are known causally, so the model "knows" the predicted remaining tail of trial k−1 at the onset of trial k);
  - causal FIR deconvolution with basis functions spanning about 20–25 s;
  - a forecasting model that extrapolates the tail.

  All three are versions of the same idea: subtract the predicted continuation of past responses, then score the residual.
- **Block labels:** in a block design, "tap" vs "rest" labels across a 20 s cycle are strongly autocorrelated with the HRF lag. A per-sample classifier trained on stimulus-boxcar labels will be "wrong" for the first 2–4 s of each block by construction. Training labels should be shifted, or the HRF-convolved regressor used as the target, and latency should be reported as time from onset to the first sustained correct decision (as Cui et al. did).

### Gaps
- No study was found that quantifies task-signal loss from global or PCA removal specifically in **finger-tapping** data without short channels, or with a ground-truth simulation of overlapping trials and a causal deconvolution scheme.
- Whether the Sport 2 recordings include NIRSport 2 accelerometer channels is unknown and should be checked; it determines whether reference adaptive filtering or tCCA is possible.

---

## 5. Forecasting / model-based anomaly detection (predict baseline, detect deviation): precedent in fNIRS, fMRI, EEG

### Takeaway
Within fNIRS, the closest precedents are (a) ARMAX q-step-ahead prediction to shorten initial-dip detection delay (about 0.9 s; Hong & Naseer 2016) and the 2020 Frontiers in Neurorobotics work predicting HbO/HbR to reduce onset delay; and (b) AR-prewhitened Kalman estimation, where one-step-ahead prediction innovations drive estimation and robust down-weighting of outliers (Barker et al. 2016). Generic time-series foundation models have been tested zero-shot on fMRI forecasting (Crimi & Brovelli 2025/ICCS 2026), and a 2026 benchmark questions their fidelity on neural waveforms. No fNIRS study was found that uses a foundation-model counterfactual "no-task" forecast for onset decoding, so the proposed Timestral approach appears novel and unvalidated.

### Cited Findings
- **Hong & Naseer (2016): ARMAX-based q-step-ahead prediction combined with vector-phase threshold detection reduced initial-dip detection delay to about 0.9 s.** [PubMed 26971785](https://pubmed.ncbi.nlm.nih.gov/26971785); [Hong & Zafar 2018](https://www.frontiersin.org/journals/neurorobotics/articles/10.3389/fnbot.2018.00069/full)
- **A 2020 Frontiers in Neurorobotics paper predicts HbO/HbR signals to reduce fNIRS onset delay,** arguing that 0–2.5 s windows are still too slow. [Frontiers fnbot.2020.00010](https://www.frontiersin.org/articles/10.3389/fnbot.2020.00010)
- **Barker et al. (2016): real-time Kalman filter with AR prewhitening and robust regression.** It is causal and uses only past samples, so its innovations are effectively forecast residuals. [SPIE](https://biomedicaloptics.spiedigitallibrary.org/journals/neurophotonics/volume-3/issue-03/031410/Correction-of-motion-artifacts-and-serial-correlations-for-real-time/10.1117/1.NPh.3.3.031410.full)
- **Crimi & Brovelli (arXiv 2509.12497; ICCS 2026):** a time-series foundation model achieved competitive **zero-shot** forecasting of fMRI time series (MAPE 0.55 in controls, 0.27 in patients), and was also tested fine-tuned and for Granger-style causality. [arXiv](https://arxiv.org/html/2509.12497v1); [ICCS 2026 PDF](https://www.iccs-meeting.org/archive/iccs2026/papers/167840504.pdf)
- **"Biological Hallucinations in Time-Series Foundation Models" (ICML 2026):** benchmarks Chronos-T5-Small and TimesFM-1.0-200M against DLinear and PatchTST on PhysioNet motor-imagery EEG. Its framing: these models were pretrained mostly on financial, weather and energy data, so their fidelity on neural signals is an open question. Only the abstract was seen; no numbers were retrieved. [ICML 2026](https://icml.cc/virtual/2026/71450)
- **Zero-shot time-series anomaly detection with foundation models (TimesFM, Chronos, MOMENT) vs task-specific detectors** has been studied on general, non-brain benchmarks. [arXiv 2509.21190](https://arxiv.org/pdf/2509.21190); [ChronosAD arXiv 2606.01300](https://arxiv.org/pdf/2606.01300)
- **EEG-specific foundation models (e.g., LaBraM) reportedly perform strongly on EEG anomaly detection and event classification,** suggesting domain-trained models may beat generic forecasting models on brain signals. [arXiv 2509.03240](https://arxiv.org/pdf/2509.03240)

### Inferences
- **The counterfactual-forecast idea is conceptually equivalent to a causal GLM/AR model.** The "no-tap" forecast is the baseline prediction (drift, physiology, tail of the previous HRF). The deviation is the innovation, which a GLM would attribute to the new task regressor. A strong, cheap baseline for comparison is therefore:
  - an AR(p) or ARX model fitted on calibration rest segments, with past-onset HRF regressors as exogenous inputs, i.e. a Kalman-GLM;
  - forecast-residual scoring: cumulative or sequential (CUSUM/SPRT-like) sum of standardized multichannel residuals since onset.
- **Fairness to Timestral:** the proposed "hypothesis forecasts conditioned on known-future stimulus indicators" match the ARX/GLM with one exogenous input per finger hypothesis. Decoding then compares forecast likelihoods across hypotheses, like generative/likelihood-ratio classification. Its advantage over Kalman-GLM is not established. The project should benchmark against ARX/Kalman-GLM on the same causal split.
- **Risks with a generic foundation model on fNIRS:**
  - Context windows dominated by 0.1 Hz Mayer waves, respiration (about 0.2–0.3 Hz) and cardiac (about 1 Hz) oscillations may be forecast well at short horizons but drift at 2–7 s horizons.
  - The previous trial's undershoot is a stimulus-driven component that a model with no stimulus input sees only as a "trend". Forecasts should be conditioned on past onsets, or the model should be compared with a GLM that carries them.
  - Forecast uncertainty (quantiles) should be calibrated on calibration-block rest segments before deviations are z-scored.
- **Latency limit:** forecasting cannot create information that is not yet in the signal. The best-case gain is to remove baseline variance so that a smaller HRF rise (at about 2–3 s) becomes detectable. Cui et al.'s 2.4 s mean onset delay [WS] is a reasonable target to beat.

### Gaps
- No public technical documentation or peer-reviewed evaluation of a Mistral "Timestral" model was found in this search. Its architecture, covariate support and context length are unverified here.
- No fNIRS paper was found that uses deep or foundation-model forecasting residuals for task-onset detection. No EEG/fMRI paper was found that uses forecast-residual scoring specifically for BCI onset decoding; retrieved fMRI/EEG work is on forecasting fidelity, not decoding.

---

## 6. Hybrid EEG–fNIRS for latency reduction (brief; EEG not available in this project)

### Takeaway
Hybrid systems use EEG (decision within about 1 s) to trigger or speed up fNIRS decisions. Khan et al. report about 1.5 s command generation and 86% accuracy for thumb tapping (n = 3, offline). Li et al. report 91.0% hybrid vs 85.5% fNIRS-only in 2 s windows for hand grasping. None of this transfers here, because Sport 2 and Scout have no EEG.

### Cited Findings
- **Khan, Ghafoor & Hong (2018):**
  - Right thumb tapping, 3 subjects, 12 trials each (10 s tap / 20 s rest).
  - EEG beta-band power in a 1 s window (threshold 15% above the baseline maximum) defines the inner threshold circle for the fNIRS vector-phase trajectory.
  - Mean accuracy **86.0%**, vs 63.8% for LDA on EEG+ΔHbO features in a 1.5 s window. Command time about **1.5 s** (1 s EEG + about 0.5 s fNIRS).
  - No train/test scheme described; offline; filter phase unstated [NC?]. Initial dips were not actually detected; they were mentioned only as future work.
  - [Frontiers](https://www.frontiersin.org/articles/10.3389/fnhum.2018.00479/full)
- **Li et al. 2017: hand grasping, 2 s window, SVM, 85.5% fNIRS-only vs 91.0% hybrid.** [Hong & Zafar 2018, Table 5](https://www.frontiersin.org/journals/neurorobotics/articles/10.3389/fnbot.2018.00069/full)

### Inferences
- **Li et al.'s 85.5% fNIRS-only accuracy in a 2 s grasping window [WS][OFF]** is the most optimistic published early-window fNIRS motor figure in this search. Treat it as an upper bound pending causal replication.

### Gaps
- Not pursued further, by design.
