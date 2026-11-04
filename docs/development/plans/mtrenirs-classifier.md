# MtReNIRS encoder for subject-specific finger decoding

* **Author:** Claude, with the project owner
* **Status:** Proposed; not started
* **Date:** 2026-11-02
* **Companion:** [Timestral deviation plan](timestral-deviation.md), the second approach explored. It
  uses the data, tasks and evaluation defined here.

## Overview

The goal is live, subject-specific classification of right-hand finger tapping on the Sport 2
dataset. We want two things: decisions earlier than a fixed post-onset window allows, and higher
accuracy than the current linear classifiers. The plan uses MtReNIRS as a frozen fNIRS encoder,
adapts it to each subject with a small head, and compares it with shrinkage LDA under a causal,
chronological evaluation.

MtReNIRS is the main approach. Of the pretrained models we reviewed, it is the only one built for
fNIRS. It also encodes where each channel sits on the scalp, and that spatial pattern is what
separates fingers. The [Timestral plan](timestral-deviation.md) is a smaller side experiment aimed
at rest-vs-tap earliness.

## Decisions

| Question | Decision |
|---|---|
| Datasets | Sport 2 is the test set. Scout (the [finger tapping 2025 dataset](../datasets/finger-tapping-2025.md)) and public data are used for pretraining and population priors only. |
| Scout channels | Restrict Scout to the 20 channels that exactly match Sport 2 ([mapping](#channel-mapping)). |
| Scout rate | Upsample Scout from 3.91 Hz to Sport 2's 10.17 Hz. MtReNIRS then resamples everything to 10 Hz. |
| Scout finger labels | Not used to train finger heads: Scout always taps thumb → little in a fixed order, so the label is predictable from the predecessor alone. Scout supplies rest-vs-tap labels and unlabelled signal. |
| Adaptation | Subject-specific. No zero-calibration (new-subject) decoding. |
| Split | Calibrate on Sport 2 blocks 1–3, test on blocks 4–5. Nothing learned from blocks 4–5. |
| Causality | Every step that runs live is causal. Statistics (z-score, PCA, channel selection) are fit on blocks 1–3 only. |
| Encoder training | Frozen first. LoRA and continued pretraining are later ablations. Never fine-tune the backbone on the 15 labelled trials. |
| Where the code lives | `tools/` first, as an offline experiment. Runtime integration behind the model adapter comes later, like the planned GRU (PyTorch as an optional extra). |

## Goals

1. Accuracy-vs-decision-time curves for the four tasks on Sport 2, t = 1..15 s after onset.
2. A fair answer to whether a pretrained fNIRS encoder beats shrinkage LDA when it has 3 trials per finger.
3. A confound-controlled result: block 5 and pre-onset null models show how much of any score
   is real finger information.

## Non-goals

* Decoding new subjects without calibration.
* Running inside the live program in this plan.
* Training an encoder from scratch at MtReNIRS's scale (that is ablation M5 at most).
* Supervised fine-tuning of the backbone on calibration trials.

## Data, tasks and evaluation (shared)

The [Timestral plan](timestral-deviation.md) uses this section unchanged.

### Sport 2

* `data/raw/Sport2FingerTapping/` (BIDS; converted into `data/bids/sport2/` in M13.10): 20 subjects (sub-Sub1..Sub20), one run each, NIRSport 2 at
  10.1725 Hz.
* 20 source–detector pairs × 760/850 nm, raw intensity (`AU`), 3 cm spacing over both motor
  cortices. No short-separation channels. Optode positions are 10-10 template coordinates, not
  measured per subject.
* Four channels share detector D3 at C3, over the left hand area: S1-D3, S2-D3, S3-D3, S4-D3.
* Protocol:
  * 30 s initial rest, then 5 blocks of 5 × (10 s tap, 10 s rest), then 30 s final rest.
  * Block finger orders: TIMRS, IMRST, MRSTI, RSTIM, SRMIT.
  * Labels: rest 0, T 1, I 2, M 3, R 4, S 5.
* `events.tsv` holds a single `0 0 0 0` row, so the stimulus markers are missing.
  * Recover onsets from the SNIRF stim groups or the NIRSport 2 trigger file if they exist.
  * Otherwise rebuild them from the protocol, then check the alignment. Cross-correlate mean HbO
    on the left channels with the tap boxcar convolved with an HRF, over lags of ±20 s. Fit the
    lag on blocks 1–3 only.
  * Check that each recording is at least 560 s long.
* Handedness is not recorded. Confirm right-hand tapping.

### Channel mapping

The 20 Sport 2 pairs are an exact subset of Scout's 48 channels:

| Sport 2 | 10-10 | Scout | | Sport 2 | 10-10 | Scout |
|---|---|---|---|---|---|---|
| S1-D1 | C1–FC1 | CH03 | | S5-D5 | C2–FC2 | CH47 |
| S1-D2 | C1–CP1 | CH04 | | S5-D6 | C2–CP2 | CH48 |
| S1-D3 | C1–C3 | CH05 | | S5-D7 | C2–C4 | CH46 |
| S2-D1 | FC3–FC1 | CH06 | | S6-D5 | FC4–FC2 | CH40 |
| S2-D3 | FC3–C3 | CH08 | | S6-D7 | FC4–C4 | CH39 |
| S2-D4 | FC3–FC5 | CH09 | | S6-D8 | FC4–FC6 | CH37 |
| S3-D2 | CP3–CP1 | CH10 | | S7-D6 | CP4–CP2 | CH43 |
| S3-D3 | CP3–C3 | CH11 | | S7-D7 | CP4–C4 | CH42 |
| S4-D3 | C5–C3 | CH16 | | S8-D7 | C6–C4 | CH36 |
| S4-D4 | C5–FC5 | CH17 | | S8-D8 | C6–FC6 | CH34 |

Use Scout's raw `_TRIM` recordings with our own causal pipeline, not its Satori-filtered columns.
S25 (the only Scout subject recorded on a NIRSport 2) stays excluded, as the dataset document
requires.

### Tasks

| Task | Classes | Chance |
|---|---|---|
| 1 | rest vs tap | 50% |
| 2 | rest, thumb, not-thumb | 33% |
| 3 | rest, thumb, index–middle, ring–little | 25% |
| 4 | rest, T, I, M, R, S | 16.7% |

The four tasks are decoded from one probability tree:
1. P(tap)
2. P(thumb | tap), trained on all 15 tap trials
3. P(IM vs RL | not thumb), from 12 trials
4. P(I vs M) and P(R vs S), from 6 trials each

Each task is a marginal of the same tree, so its predictions stay consistent and every stage
trains on the most data available to it. A flat multinomial head is the ablation.

### Shortcuts the evaluation must expose

Trials start every 20 s, so the previous trial's response, now in its undershoot, overlaps every
new onset. Each finger mostly follows the same predecessor:

| Finger | Predecessors, blocks 1–3 | Block 4 | Block 5 |
|---|---|---|---|
| T | rest, S, S | S (matches) | I (breaks) |
| I | T, S, T | T (matches) | M (breaks) |
| M | I, I, T | I (matches) | R (breaks) |
| R | M, M, M | I (breaks) | S (breaks) |
| S | R, R, R | R (matches) | M (breaks) |

* **The predecessor shortcut.** A decoder that only reads the predecessor's leftover response
  would score 4/5 in block 4 and 0/5 in block 5. Block 5 is the only test block that breaks the
  shortcut fully.
* **The rest-phase shortcut.** Every rest starts at the end of a tap, so position in the 20 s
  cycle alone can separate rest from tap at t = 1 s. Cap rest decision times at t ≤ 10 s.
  Clean rest examples can also come from the initial and final 30 s.

### Protocol

* **Decision times.** Evaluate per onset at t = 1..15 s. The metric is balanced accuracy. For
  tasks 2–4, also report finger-only accuracy on tap trials: the rest class alone can carry the
  whole margin above chance.
* **Blocks.** Report blocks 4 and 5 separately as well as pooled.
* **Null models.**
  * A pre-onset null, trained on the −5 to 0 s window. Anything above chance from it is
    leakage.
  * A predecessor-only null.
* **Tuning.** Leave-one-block-out within blocks 1–3, or on other subjects. Never on blocks 4–5.
* **Statistics.** Group-level Wilcoxon or permutation tests against chance and between models,
  with FDR correction over decision times.
  * Each subject has 10 test taps, so 20 subjects give 200. That is about ±6 pp (95%) on the
    5-finger task and ±8.5 pp for block 5 alone.
  * Differences under about 5 pp will not be resolvable.
* **Earliness.**
  * The first t that is significantly above chance.
  * The time to 90% of peak accuracy.
  * Time to the first sustained correct decision.

### Baselines to beat

| Id | Model | Notes |
|---|---|---|
| B1 | Shrinkage LDA per subject | Features: the last 0.5–2 s of HbO/HbR per channel, plus window mean and slope, minus the pre-onset mean. |
| B2 | Riemannian tangent space | Block-diagonal HbO/HbR shrinkage covariances, re-centred per subject. Also a variant with class-mean templates appended. |
| B3 | Cross-subject pooled linear model | Trained on the other 19 Sport 2 subjects plus Scout (rest vs tap), after Euclidean alignment. A per-subject shrinkage head is pulled toward the population. |
| B4 | MiniRocket + ridge | Non-pretrained control for any deep model. |

For reference, the project's M9 comparison on Scout used different folds and windows. With LDA, its
trial-locked balanced accuracy over t = 1–10 s reached a mean of 0.715 for rest vs tap (0.806 at 6 s),
and 0.305 for which finger against 0.20 chance ([results](../experiments/classifier-comparison.md)).

## The MtReNIRS model

Verified against the repository on 2026-11-02:

* **Code and weights.** [github.com/microsoft/MtReNIRS](https://github.com/microsoft/MtReNIRS),
  MIT. It ships the encoder weights (`models/weights/mtrenirs_10s.pt`, 1,226,368 parameters),
  inference code, and the MtSi1005 montage-alignment toolkit.
  * Training code, the reconstruction decoder and the training data are not released.
  * The README's clone URL points to `msr-central/MtReNIRS`; use the `microsoft` repository.
* **Paper.** Chae et al., arXiv 2610.36159 (26 Oct 2026), a preprint.
* **Architecture.**
  * Tokens: one token is one chromophore channel over a 10 s window (100 samples at 10 Hz),
    projected to 128 dimensions.
  * Position and chromophore: the channel's canonical 10-05 coordinate and the HbO/HbR flag are
    encoded with Fourier features and an MLP, then added to the token.
  * Encoder: 6 transformer blocks (128 dimensions, 4 heads). Temporal RoPE links up to six
    consecutive windows (a 60 s crop).
* **Pretraining.**
  * Objective: masked reconstruction, with 25% of tokens hidden, scored by MSE.
  * Data: 12 public datasets, 268 subjects, 567 h.
  * Preprocessing:
    * optical density, scalp-coupling index < 0.5 marked bad, TDDR
    * MBLL with a partial pathlength factor of 6
    * band-pass 0.01–0.5 Hz, resample to 10 Hz
    * per-channel z-score over the whole run, clipped to ±6
* **Inputs and outputs.** Run-normalised HbO/HbR, shape (B, C, T) at 10 Hz, with channel
  positions from `MtSi1005.align`. The output is (B, W, C, 128) per 10 s window. Pooling options
  are `none`, `flatten` and `temporal_mean`.

```python
from mtrenirs.alignment import MtSi1005
from mtrenirs.models import MtReNIRS

mapping = MtSi1005.align(positions=midpoints_mm, names=channel_names, unit="mm")
model = MtReNIRS.from_pretrained(
    "mtrenirs-10s",
    ch_types=channel_types,              # hbo / hbr per row
    ch_pos_1005=mapping.ch_pos_1005,
    ch_pos_1005_valid=mapping.valid,
)
emb = model.embed(windows)               # (B, W, 40, 128)
```

### Evidence

On Bak 2019, a held-out motor dataset (left hand, right hand and foot tapping; 30 subjects; 3
classes; chance 33%), within-subject few-shot macro-F1:

| Model | 2-shot | 4-shot | 8-shot |
|---|---|---|---|
| MtReNIRS, frozen + linear head | 40.4 | 46.2 | 53.0 |
| Same architecture from scratch | 35.2 | 38.0 | 41.9 |
| CNN | 37.8 | 42.7 | 48.9 |
| RBF-SVM on statistics | 32.6 | 37.4 | 40.8 |

* **Few-shot within-subject.** The gains over scratch are significant on two of three datasets.
  This is the setting we care about.
* **New subjects.** In leave-one-subject-out evaluation there is no significant gain over scratch
  or the SVM.
* **Random weights.** The same frozen encoder with random weights is only 3.2 points worse on Bak.
  Much of the benefit comes from the architecture and the linear head.
* **Positions.** Shuffling channel coordinates during pretraining costs 5–9 points on Bak.
* **Window length.** 10 s tokens beat 2 s and 5 s tokens. Only the 10 s checkpoint is released.
* **Caveats.**
  * Few-shot trials are sampled at random from the session, not chronologically, so the
    numbers are optimistic.
  * The SVM baseline is untuned. At 2 shots on a 2-class dataset it scores below chance.
  * There is no shrinkage LDA baseline.
  * The preprocessing is not causal.
  * Bak contrasts body parts, which is much easier than fingers of one hand.

## Technical plan

### 1. Causal preprocessing to the encoder's input format

1. Raw intensity → optical density → MBLL with a partial pathlength factor of 6, to match
   pretraining.
2. Mark bad channels with the scalp-coupling index on blocks 1–3. Mask them rather than dropping
   them, so the montage stays fixed.
3. Replace TDDR, which uses the whole recording, with a causal spike filter. Alternatively, fit
   TDDR's parameters on blocks 1–3.
4. Apply a causal band-pass close to 0.01–0.5 Hz: a low-order IIR, run forward only. Record the
   group delay at each decision time.
5. Resample 10.17 → 10 Hz causally: interpolate onto the 10 Hz grid from past samples only.
6. Z-score each channel with mean and SD from blocks 1–3, then clip to ±6.

Run the same chain on Scout (after upsampling) and on any public data used later.

### 2. Montage

* Compute the source–detector midpoints from `optodes.tsv`.
* Map them with `MtSi1005.align`, and check its slot collisions and `valid` mask.
* Apply the same mapping to Scout's 20 matched channels.

### 3. Features at decision time t

* **Default (W = 1).** For an onset at time o, embed the window [o + t − 10 s, o + t). For t < 10 s
  the window includes pre-onset signal, so it is exposed to the predecessor shortcut. Pretraining
  used random crops, so windows that start at any offset are within its training distribution.
* **Ablation (W = 6).** Add the five preceding 10 s windows as context.
* **Feature size.** The embedding is 40 channels × 128 dimensions = 5,120 features per sample.
  Reduce it before the head:
  * PCA fit on calibration windows (labelled and unlabelled), or
  * pooling each channel's HbO and HbR tokens, or
  * both.

### 4. Per-subject head

* **Head.** Shrinkage LDA, or logistic regression with an L2 penalty, on the reduced embedding,
  in the probability tree.
* **Training data.** The 15 calibration taps and the calibration rest windows, sampled at each t.
* **Calibration and decisions.** Calibrate posteriors with temperature scaling under
  leave-one-block-out. Commit when the top posterior crosses a threshold tuned on blocks 1–3.

### 5. Population prior

* Fit the same head on the other 19 Sport 2 subjects. Add Scout for rest vs tap only.
* Shrink each subject's class means toward the population means. The shrinkage weight is tuned
  leave-one-block-out.

### 6. Later stages

* **LoRA.** Per subject, rank 8 and α 16 as in the paper, on attention and MLP layers. Use only a
  self-supervised loss on blocks 1–3, which needs the decoder (below).
* **Continued pretraining.**
  * Reimplement the 2-block decoder and the masked-reconstruction loop from the paper.
  * Continue pretraining on Scout, the non-target Sport 2 subjects, Klinkhammer 2026 (100
    subjects, right-hand tapping, NIRSport 2, CC BY 4.0) and Bak 2019.
  * Use our causal preprocessing throughout, so pretraining matches deployment.
* **Upper bound.** Run MtReNIRS's own non-causal preprocessing once, offline, to measure what
  causality costs.

## Ablation ladder

Keep a rung only if it improves group balanced accuracy at a pre-registered t (6 s) by about
3–5 pp, and the gain holds in block 5.

| Rung | Change | Question |
|---|---|---|
| M0 | B1–B4 and the null models | How strong are the baselines and the shortcuts? |
| M1 | Frozen MtReNIRS (W = 1) + shrinkage head | Does the pretrained encoder beat B1? |
| M2 | The same encoder with random weights | How much is pretraining, and how much architecture? |
| M3 | W = 6 context | Does longer context help, especially at small t? |
| M4 | Population prior on the head | How much do other subjects help? |
| M5 | Continued pretraining with causal preprocessing | Does in-domain motor data help? |
| M6 | Per-subject self-supervised LoRA | Does unlabelled personalisation help? |
| M7 | Non-causal preprocessing (offline only) | What does causality cost? |
| M8 | Tree vs flat head | Does the coarse-to-fine structure pay off? |

## Expected accuracy

These are estimates, assuming both shortcuts are controlled. They are not results.

| Task (chance) | t ≈ 2 s | t ≈ 4 s | Best t (≈ 6–12 s) |
|---|---|---|---|
| 1 (50%) | 50–60% | 60–75% | 75–90% |
| 2 (33%) | 35–42% | 40–50% | 50–62% |
| 3 (25%) | 26–32% | 30–38% | 38–48% |
| 4 (16.7%) | 17–22% | 20–26% | 25–35%; finger-only near chance |

If early finger accuracy is much higher in block 4 than in block 5, read it as the predecessor
confound, not as success.

## Risks

1. **Misaligned or rebuilt onsets** shift every accuracy-vs-time curve. Check alignment first.
2. **The predecessor and rest-phase shortcuts** inflate early accuracy. Only block 5 and the
   null models expose them.
3. **Systemic physiology** can pose as motor signal without short channels. Check that decoder
   weights favour the C3 channels, and compare against global-signal regression fit on
   calibration rest.
4. **Domain shift.**
   * Causal preprocessing and calibration-only z-scoring differ from pretraining.
   * Upsampled Scout has no content above 1.95 Hz, which a model can learn as a dataset
     fingerprint. Apply one shared low-pass below 1.9 Hz to all data.
5. **Small test sets** leave about ±6 pp of uncertainty, so most model differences will not be
   resolvable.
6. **A single preprint.** The model and its evidence come from one October 2026 preprint with a
   weak baseline set.

## Open questions

* Do the Sport 2 SNIRF files contain triggers, or the NIRSport 2 accelerometer?
* Did all Sport 2 participants tap with the right hand?
* Is W = 1 enough, or does early decoding need the context of W = 6?

## References

* Chae et al. 2026, MtReNIRS, [arXiv 2610.36159](https://arxiv.org/abs/2610.36159); code and
  weights at [microsoft/MtReNIRS](https://github.com/microsoft/MtReNIRS).
* Khan, Nazeer & Mirtaheri 2026, Scout dataset,
  [Front. Hum. Neurosci.](https://www.frontiersin.org/journals/human-neuroscience/articles/10.3389/fnhum.2026.1747655/full).
* Benerradi et al. 2023, BenchNIRS, a leakage-free fNIRS benchmark
  ([PMC10790918](https://pmc.ncbi.nlm.nih.gov/articles/PMC10790918/)). On Bak 2019, within-subject
  LDA scores 0.51 against 0.33 chance.
* Cui, Bray & Reiss 2010, early onset detection with stacked HbO/HbR history
  ([PLoS ONE](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0015474)).
* Näher et al. 2025, Riemannian fNIRS classification
  ([PMC12523035](https://pmc.ncbi.nlm.nih.gov/articles/PMC12523035/)).
* Bak et al. 2019 ([MDPI](https://www.mdpi.com/2079-9292/8/12/1486)); Klinkhammer et al. 2026
  ([Zenodo](https://zenodo.org/records/22911602)).
