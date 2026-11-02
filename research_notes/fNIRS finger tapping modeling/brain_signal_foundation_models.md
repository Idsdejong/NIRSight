# Brain-signal and biosignal foundation models, and self-supervised fNIRS pretraining (as of Nov 2026)

How to read these notes: claims marked **[verified this session]** were checked against a search result or a fetched page during this research pass. Claims marked **[prior knowledge, not re-fetched]** come from the researcher's background knowledge of well-known papers (knowledge through mid-2026). The URLs given are the canonical arXiv or venue pages, but those pages were not re-opened in this pass. Treat their exact numbers as needing a check before they are quoted in a final report. Preprints are flagged as such.

Project context: subject-specific classification of 5-finger right-hand tapping. The input is 20 long channels x HbO/HbR = 40 variates at 10.17 Hz, with no short channels. Calibration is 15 tap trials plus rest. The datasets are Scout and Sport 2 (45 subjects in total) plus public fNIRS data. The backbone being considered is a generic time-series FM (Mistral Timestral).

---

## 1. EEG foundation models: architecture, channel-agnostic design, data, fine-tuning, licenses, and honest benchmark evidence

### Takeaway
There are now more than 15 EEG foundation models (FMs). Nearly all are transformers (or Mamba models) trained with masked reconstruction or contrastive objectives on roughly 2,000–60,000 h of mostly clinical scalp EEG (TUEG dominates), resampled to 128–256 Hz. Montage-agnostic designs work in one of three ways: per-channel tokens plus a learned channel or electrode embedding (LaBraM, BIOT, CBraMod, EEGPT), 3D/4D electrode-coordinate positional encodings (REVE), or cross-attention compression into a fixed latent (LUNA). Independent benchmarks from 2025–2026 (EEG-FM-Bench, "Are EEG FMs Worth It?" at ICLR 2026, OmniEEG-Bench, EEG-FM-Compass, EEG-Bench) agree on four points:
- Frozen or linear-probe FM features often fail and are sometimes near chance.
- Full fine-tuning is needed to beat task-specific baselines.
- Compact specialist models (EEGNet- or EEGConformer-class) trained from scratch stay competitive.
- Bigger is not reliably better.

All of these models are EEG-only. None has been pretrained on or evaluated with fNIRS.

### Cited Findings

**Recent channel-agnostic models (2025)**
- **REVE** (NeurIPS 2025, arXiv 2510.21585). It uses a 4D positional encoding that combines electrode 3D spatial coordinates with the temporal patch index, augmented with noise for robustness. The architecture is patch embedding, then the 4D position encoding, then a transformer backbone. It was pretrained with masked autoencoding on more than 60,000 h of EEG from 92 datasets and about 25,000 subjects. It was evaluated on 10 downstream tasks, including motor imagery, seizure detection, sleep staging, cognitive load and emotion recognition. **[verified this session]** — [arXiv 2510.21585](https://arxiv.org/html/2510.21585v1); [NeurIPS 2025 proceedings](https://proceedings.nips.cc/paper_files/paper/2025/hash/20a917f77773ac0fa8bea2bdd6606b66-Abstract-Conference.html)
- **LUNA** (NeurIPS 2025, ETH Zürich, arXiv 2510.22257). It compresses multichannel EEG into a fixed-size latent space that does not depend on electrode layout, using learned queries and cross-attention. Later blocks operate only on that latent, so compute is decoupled from channel count. It was pretrained on TUEG + Siena (>21,000 h, diverse montages) with masked-patch reconstruction. The NeurIPS abstract claims up to 300x fewer FLOPs and up to 10x less GPU memory, and 0.921 AUROC on TUAR artifact detection. The code is reportedly in the pulp-bio/biofoundation GitHub repo. **[verified this session]** — [NeurIPS 2025 poster](https://neurips.cc/virtual/2025/poster/115483); [arXiv 2510.22257](https://arxiv.org/html/2510.22257v1)
- **Large Cognition Model (LCM)** (arXiv 2502.17464, Feb 2025, **preprint**). A transformer with temporal and spectral attention; a later version adds a learnable channel embedding for different electrode placements. It claims cross-subject and cross-task generalization, and its abstract says the architecture "generalizes well even without pretraining". There are no independent reproductions, and SOTAVerified lists it as unverified. **[verified this session]** — [arXiv 2502.17464](https://arxiv.org/pdf/2502.17464); [SOTAVerified](https://sotaverified.org/papers/large-cognition-model-towards-pretrained-eeg)
- **MIRepNet** (arXiv 2507.20254, **preprint**). Billed as the first EEG FM tailored to the motor imagery paradigm. It applies Euclidean alignment (EA) to the data before the model. It reports 73.67% on BNCI2014001 when fine-tuned on only 30% of a single subject's trials, with convergence in about 10 epochs. The pretrain-vs-scratch margin was not confirmed in this pass. The summary came partly via a third-party site. **[verified this session, via snippet]** — [arXiv 2507.20254](https://arxiv.org/pdf/2507.20254); [Pith summary](https://pith.science/paper/2507.20254)
- **ST-EEGFormer** (from "Are EEG Foundation Models Worth It?", ICLR 2026, KU Leuven). A minimal ViT trained with pure MAE reconstruction of raw EEG, built for 128 Hz input, 6 s segments and up to 142 channels. It comes in small, base and large sizes, plus a V2 further pretrained on HBN. The code is MIT-licensed; no separate license for the weights was stated on the README. **[verified this session]** — [GitHub STEEGFormer](https://github.com/LiuyinYang1101/STEEGFormer)
- A HuBERT-style EEG FM pretrained on 8 scalp channels for low-profile, real-time BCI (arXiv 2506.01867, **preprint**). It covers P300 and motor imagery, and the authors say it also captures subject identity and alpha rhythms. It includes a from-scratch control, but the result numbers were not visible on the abstract page. **[verified this session]** — [arXiv 2506.01867](https://arxiv.org/abs/2506.01867)
- Other 2025–2026 models seen in passing:
  - CSBrain is included in the EEG-FM-Bench v2 model list. **[verified this session]** — [EEG-FM-Bench v2](https://arxiv.org/html/2508.17742v2)
  - CORTEG (arXiv 2605.10337, **preprint**) adapts scalp-EEG FMs to intracranial recordings, which is evidence that cross-modality transfer of FMs is an active topic. **[verified this session]** — [arXiv 2605.10337](https://arxiv.org/pdf/2605.10337)
  - An "invariance-oriented pre-training" EEG FM appeared (arXiv 2608.24597, **preprint**); details were not read. — [arXiv 2608.24597](https://arxiv.org/pdf/2608.24597)

**Earlier models (2021–2025) [prior knowledge, not re-fetched; verify numbers]**
- **BENDR** (Kostas et al., Front. Hum. Neurosci. 2021). A wav2vec 2.0-style convolutional encoder plus transformer with a contrastive objective. Pretrained on TUEG at 256 Hz on a fixed 19-channel 10-20 subset plus a relative-amplitude channel. The original paper reported that downstream gains over training from scratch were modest and inconsistent. — [arXiv 2101.12037](https://arxiv.org/abs/2101.12037)
- **BrainBERT** (Wang et al., ICLR 2023). Built for intracranial (sEEG) recordings, not scalp EEG. It applies masked reconstruction to per-electrode spectrograms and treats each electrode independently, which makes it channel-agnostic by construction. — [arXiv 2302.14367](https://arxiv.org/abs/2302.14367)
- **BIOT** (Yang et al., NeurIPS 2023; repo ycq091044/BIOT). It tokenizes each channel into fixed-length segments (STFT-based), adds channel and position embeddings, and flattens everything into one "sentence" for a linear-attention transformer. This handles mismatched channels, variable lengths and missing segments. Inputs are 200 Hz. — [arXiv 2305.10351](https://arxiv.org/abs/2305.10351); [GitHub](https://github.com/ycq091044/BIOT)
- **Neuro-GPT** (Cui et al., ISBI 2024). An EEG encoder plus a GPT decoder trained to predict masked chunks, pretrained on TUH with a fixed 22-channel montage. It was fine-tuned on BCI Competition IV-2a motor imagery in a low-data setting, and the authors report that it "significantly" beats training from scratch. **[snippet verified this session]** — [arXiv 2311.03764](https://arxiv.org/pdf/2311.03764)
- **LaBraM** (Jiang et al., ICLR 2024 spotlight; repo 935963004/LaBraM). It splits each channel into 1 s patches at 200 Hz and uses learned spatial (channel) plus temporal embeddings. A vector-quantized "neural tokenizer" is trained to predict Fourier amplitude and phase, and the transformer then does masked token prediction. It was trained on about 2,500 h from about 20 datasets, in sizes of roughly 5.8M, 46M and 369M parameters. — [arXiv 2405.18765](https://arxiv.org/abs/2405.18765); [GitHub](https://github.com/935963004/LaBraM)
- **EEGPT** (Wang et al., NeurIPS 2024). About 10M parameters. It combines masked reconstruction with latent spatio-temporal representation alignment, and uses a local spatio-temporal embedding with a learnable channel-embedding codebook. Inputs are 256 Hz. — [NeurIPS 2024](https://proceedings.neurips.cc/paper_files/paper/2024) (exact page not re-fetched)
- **CBraMod** (Wang et al., ICLR 2025; repo wjq-learning/CBraMod). A criss-cross transformer with separate spatial and temporal attention, plus an asymmetric conditional positional encoding that adapts to arbitrary montages. Pretrained on TUEG (about 27k h) at 200 Hz with patch masking and reconstruction. — [arXiv 2412.07236](https://arxiv.org/abs/2412.07236); [GitHub](https://github.com/wjq-learning/CBraMod)
- **NeuroLM** (Jiang et al., ICLR 2025). Feeds a LaBraM-style VQ EEG tokenizer into an LLM for multi-task instruction tuning. Trained on about 25,000 h, at up to about 1.7B parameters. — [arXiv 2409.00101](https://arxiv.org/abs/2409.00101)
- **FEMBA** (Tegon et al., 2025, ETH, **preprint/conference**). A bidirectional Mamba encoder with linear-time sequence scaling, pretrained on more than 21,000 h of TUEG. Sizes range from about 7.8M to about 386M parameters, with the smaller ones aimed at wearables. — [arXiv 2502.06438](https://arxiv.org/abs/2502.06438)
- **Licenses.** The licenses of the BIOT, LaBraM and CBraMod repos were not verified in this session; check each repo's LICENSE file. A further caveat: TUEG-derived weights inherit the TUH data-use agreement terms.

**Benchmarks that question the gains [verified this session unless noted]**
- **EEG-FM-Bench** (arXiv 2508.17742, ICML 2026). Covers 14 datasets across 10 paradigms, including motor imagery.
  - v1 evaluated BIOT, BENDR, LaBraM, EEGPT and CBraMod. v2 evaluates 7 EEG FMs (adding CSBrain and REVE, among others) plus 2 general time-series models.
  - It compares frozen-backbone, full-parameter and LoRA fine-tuning.
  - With a frozen backbone, "pre-trained representations often fail to transfer effectively to novel tasks". A third-party review calls this a near-chance "catastrophic collapse" (the reviewer's wording, not the paper's).
  - The ICML listing says compact architectures with domain-specific inductive biases consistently outperform much larger models.
  - Code is at github.com/xw1216/EEG-FM-Bench.
  - Sources: [arXiv 2508.17742](https://arxiv.org/html/2508.17742v2); [ICML 2026 poster](https://icml.cc/virtual/2026/poster/60932); [Moonlight review](https://www.themoonlight.io/review/eeg-fm-bench-a-comprehensive-benchmark-for-the-systematic-evaluation-of-eeg-foundation-models)
- **"Are EEG Foundation Models Worth It? Comparative Evaluation with Traditional Decoders in Diverse BCI Tasks"** (ICLR 2026). Uses 6 decoding protocols, from population decoding through zero-shot and transfer learning. Classic neural decoders "remain highly competitive", and FMs often struggle under linear probing. Fully fine-tuned ST-EEGFormer-large, at more than 300M parameters, has the best average rank (5.61). — [GitHub STEEGFormer](https://github.com/LiuyinYang1101/STEEGFormer)
- **OmniEEG-Bench** (arXiv 2606.00815, **preprint**). Under full fine-tuning most FMs beat task-specific baselines. Under linear probing the FM advantage "diminishes significantly", and many FMs fail to match EEGConformer. — [arXiv 2606.00815](https://arxiv.org/html/2606.00815v1)
- **EEG-FM-Compass** (National Science Review 2026; arXiv 2601.17883). Linear probing is frequently insufficient, specialist models trained from scratch remain competitive, larger FMs do not necessarily generalize better, and full fine-tuning gives substantial advantages over linear probing. — [NSR](https://academic.oup.com/nsr/advance-article/doi/10.1093/nsr/nwag466/8750569); [arXiv](https://arxiv.org/html/2601.17883v3)
- **EEG-Bench** (clinical, arXiv 2512.08959, **preprint**). On mTBI, simple LDA beat all FMs. On sleep staging, baselines held at about 0.66 balanced accuracy while FMs "severely struggled". — [arXiv 2512.08959](https://arxiv.org/pdf/2512.08959)
- **Negative-control study** (arXiv 2607.24519, **preprint**). FM embeddings strongly encode dataset identity. It proposes negative controls for clinical FM benchmarks and notes that AdaBrain-Bench uses a related protocol. — [arXiv 2607.24519](https://arxiv.org/html/2607.24519v2)
- A 2026 systematic review (arXiv 2602.03269) concludes that a generalizable EEG FM "remains lacking". — [arXiv 2602.03269](https://arxiv.org/pdf/2602.03269)

### Inferences
- The benchmarks consistently show that a frozen FM plus a linear head (the cheapest option for 15 calibration trials) is the weakest way to use an EEG FM. The gains appear only with full or LoRA fine-tuning, and that is exactly what is risky with about 15 labelled trials per subject. For this project, any pretrained backbone should be compared against a compact from-scratch baseline (EEGNet/fNIRSNet-class, or shrinkage-LDA/SVM on HbO/HbR features) under the same 15-trial protocol.
- Montage handling: REVE's coordinate-based 4D positional encoding and LUNA's cross-attention latent are the two designs that could in principle accept fNIRS channels described by source–detector midpoint coordinates (MNI or 10-20 projected). Channel-index embeddings (LaBraM, BIOT) would need new learned embeddings for fNIRS channels. HbO/HbR can be treated as two "channels" at the same location, or as a chromophore-type embedding.

### Gaps
- I could not open the AdaBrain-Bench paper or verify its findings. It is referenced only inside other papers. I did not locate a paper titled exactly "Do EEG foundation models generalize?"; it may be a paraphrase of EEG-FM-Bench or the ICLR 2026 paper.
- Per-model motor-imagery numbers and licenses for LaBraM, CBraMod, EEGPT, BIOT, REVE and LUNA were not re-verified in this pass.
- No benchmark specifically isolates within-subject, few-trial (fewer than 20 trials) fine-tuning of EEG FMs against training from scratch.

---

## 2. fNIRS-specific pretrained and self-supervised models, EEG-to-fNIRS transfer, and fMRI/BOLD FMs as hemodynamic analogues

### Takeaway
As of November 2026 there is essentially one fNIRS "foundation model" preprint, MtReNIRS (Oct 2026). It is a montage-aware masked autoencoder pretrained on 12 public fNIRS datasets: 268 subjects and 567 h. That is two orders of magnitude smaller than the EEG FMs, and its weights and code have not been confirmed as released. Beyond that, fNIRS self-supervision consists of small studies: a 2024 fNIRS-conference abstract, a masked-segment-reconstruction transformer for surgical-skill assessment, and contrastive learning for workload. Standard supervised fNIRS deep models (fNIRS-T, fNIRSNet) are not pretrained FMs. fMRI FMs (BrainLM, Brain-JEPA) are the best-studied hemodynamic analogues, but they operate on parcellated BOLD at TR ≈ 0.7–2 s and have no fNIRS transfer results.

### Cited Findings
- **MtReNIRS: A Self-Supervised Foundation Model for Transferable Neurovascular Representations** (Chae, Avramidis, Emmanouilidou, Tashev; arXiv 2610.36159, submitted 26 Oct 2026 to IEEE OJSP; **preprint, one week old**). Its features are:
  - A montage-aware masked autoencoder that maps heterogeneous montages onto a shared anatomical reference and jointly encodes chromophore identity, cortical location and the slow hemodynamic signal.
  - Pretraining on 12 public fNIRS datasets (268 subjects, 567 recording hours) and evaluation on 3 external datasets.
  - Cross-subject performance "on par or better than fully supervised baselines".
  - Few-shot within-subject calibration that "outperforms prior state-of-the-art fNIRS models".
  - Robustness to sparse montages.
  - No numbers, dataset names, sampling rate, downstream tasks (finger tapping or otherwise) or code/weights status appear in the abstract. The full HTML returned 404. The CC BY 4.0 license covers the paper only.
  - **[verified this session, abstract only]** — [arXiv 2610.36159](https://arxiv.org/abs/2610.36159)
- **"An Interpretable Transformer-Based Foundation Model for Cross-Procedural Skill Assessment Using Raw fNIRS Signals"** (ACM, 2026). A transformer pretrained on raw fNIRS with masked-segment reconstruction. Per the search snippet, self-supervised pretraining helps most in the 20–30-shot range, where supervised models struggle. The full text was blocked (HTTP 403). **[snippet only]** — [ACM DOI 10.1145/3805808](https://dl.acm.org/doi/10.1145/3805808)
- **"Towards an fNIRS foundation model using self-supervision to improve machine learning classification"** (fNIRS 2024 conference abstract Sa-074). Self-supervised pretraining on unlabelled fNIRS segments. This is a conference abstract with no peer-reviewed paper found. **[snippet only]** — [fNIRS 2024](https://fnirs.org/615_2024fnirs/)
- **Contrastive learning for fNIRS.** A multi-labelling and deep-learning study reports gains on 3 public datasets (2 n-back and 1 finger-tapping) and says its contrastive method also improves baseline models. **[snippet only]** — [ResearchGate](https://www.researchgate.net/publication/354832772_Classification_of_fNIRS_Finger_Tapping_Data_With_Multi-Labeling_and_Deep_Learning)
- **Cross-modal transfer from EEG to fNIRS** (2022, PMC9021696). There is prior work transferring EEG-trained representations to fNIRS classification in BCI. The details were not read in this pass. — [PMC9021696](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC9021696/)
- **Hybrid EEG-fNIRS transfer learning for ICH rehabilitation** (Advanced Science 2025). It uses Wasserstein-metric source-domain selection across subjects, and the authors state that transfer learning in hybrid EEG-fNIRS BCIs "remains underexplored". — [PMC12631896](https://pmc.ncbi.nlm.nih.gov/articles/PMC12631896/)
- **Supervised fNIRS architectures (not FMs).**
  - fNIRS-T (Wang et al., IEEE TNSRE 2022) is a transformer. fNIRSNet (Wang et al., 2023) is a lightweight CNN built around delayed hemodynamic responses. **[prior knowledge]**
  - One 2025 domain-adaptation paper lists fNIRS-T at 78.22 ± 16.69% and fNIRSNet at 85.47 ± 17.61% on an MI task. Variance is large, and this is a single-study comparison. — [Entropy 27(1):14](https://doi.org/10.3390/e27010014)
- **Pretrain-then-fine-tune in fNIRS (non-FM).**
  - A CNN pretrained on multi-subject mental-workload data and fine-tuned on unseen subjects reported a best accuracy of 97.83%. It is a single study on a different task. — [PMC11366474](https://pmc.ncbi.nlm.nih.gov/articles/PMC11366474/)
  - A subject-independent CNN fNIRS-BCI study notes that subject-dependent BCIs needed 24 training trials (about 12 min) to match it. — [PMC7994252](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7994252/)
- **Individual-finger fNIRS is hard.** Two studies (2021; 2024, n=24) report that multi-class individual finger classification from fNIRS is very challenging. — [PMC8659988](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC8659988/); [PMC10904609](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10904609/)
- **fMRI FMs as hemodynamic analogues.**
  - **BrainLM** (ICLR 2024) is a spatiotemporal masked-reconstruction transformer trained on about 6,700 h of fMRI. The paper reports 77,298 subjects. The Hugging Face card lists UKB with 76,296 recordings (about 6,450 h) and HCP with 1,002 recordings (about 250 h), so the subject and recording counts differ between sources. BrainLM-Base has about 111M parameters. — [ICLR 2024 paper](https://proceedings.iclr.cc/paper_files/paper/2024/file/029ce70401321de3808b3ac39e1ab167-Paper-Conference.pdf); [HF model card](https://huggingface.co/vandijklab/brainlm); [arXiv 2605.07302](https://arxiv.org/pdf/2605.07302)
  - **Brain-JEPA** (NeurIPS 2024) uses JEPA latent prediction with "gradient positioning" (functional-gradient-based ROI positional embedding) and spatiotemporal masking. Brain-JEPA-Base (86M parameters) was pretrained on UK Biobank resting-state fMRI from 40,162 participants. Its downstream tasks are demographics, traits and diagnosis, compared against BrainLM. — [arXiv 2605.07302](https://arxiv.org/pdf/2605.07302); [Moonlight review](https://www.themoonlight.io/en/review/brain-jepa-brain-dynamics-foundation-model-with-gradient-positioning-and-spatiotemporal-masking)
  - A region-aware reconstruction fMRI FM (arXiv 2511.00443) and fMRI-LM (arXiv 2511.21760) continue this line. — [arXiv 2511.00443](https://arxiv.org/pdf/2511.00443); [arXiv 2511.21760](https://arxiv.org/pdf/2511.21760)

### Inferences
- MtReNIRS is the only directly relevant pretrained backbone. Its anatomical montage mapping fits a 20-channel bilateral motor layout, and it claims to beat prior fNIRS models in few-shot within-subject calibration, which is exactly this project's setting. Whether its weights are released, and whether it used short channels or finger-level motor tasks, is unknown. The team should check for a code release before planning around it.
- With 45 in-house subjects plus public data (for example, the open finger-tapping and motor sets that MtReNIRS presumably drew on), the team could build a pretraining corpus of the same order as MtReNIRS's (hundreds of subjects, hundreds of hours). Self-supervised fNIRS pretraining is therefore feasible at a scale comparable to the current state of the art. However, that state of the art is about 100x smaller than EEG FM corpora.
- fMRI FMs are not usable directly. Their tokens are cortical parcels at TR ≈ 1 s, not optode channels at 10 Hz. Their value is as design references: masking, gradient or anatomical positional encodings, and the JEPA latent objective.

### Gaps
- No published numbers for any fNIRS FM on individual-finger classification.
- No confirmed public weights for any fNIRS FM.
- No study fine-tuning an EEG FM (LaBraM, CBraMod, REVE, etc.) on fNIRS was found.
- fNIRS-T and fNIRSNet have no published self-supervised or pretrained variants that were found.

---

## 3. Multi-modal physiological foundation models (PPG, wearables, ECG) and their relevance to slow hemodynamic signals

### Takeaway
PPG, ECG and wearable FMs model cardiac-rate or faster signals (roughly 1–125+ Hz content) or minute-level aggregates. None targets cortical hemodynamics at 0.01–0.5 Hz. Their main relevance is indirect: fNIRS long channels contain strong cardiac (about 1 Hz), respiratory (about 0.2–0.3 Hz) and Mayer-wave (about 0.1 Hz) components. Without short-separation channels, these systemic signals are a nuisance that a PPG-like representation might help model. That use is speculative.

### Cited Findings
- **PaPaGei** (Nokia Bell Labs, ICLR 2025). A PPG FM pretrained on about 57,000 h / 20M segments of public PPG, using morphology-aware contrastive objectives. Open weights. **[prior knowledge, not re-fetched]** — [arXiv 2410.20542](https://arxiv.org/abs/2410.20542)
- **NormWear** (2024–2025, **preprint**). A multi-sensor wearable FM covering PPG, ECG, EEG, GSR and IMU, with channel-aware tokenization. **[prior knowledge, not re-fetched]** — [arXiv 2412.09758](https://arxiv.org/abs/2412.09758)
- **ECG-FM** (2024, **preprint**). A transformer ECG FM (wav2vec 2.0 / CMSC-style) on about 1.5M 12-lead ECGs at 500 Hz. **[prior knowledge, not re-fetched]** — [arXiv 2408.05178](https://arxiv.org/abs/2408.05178)
- The "Large Cognition Model" is EEG-only, not multimodal physiological. — [arXiv 2502.17464](https://arxiv.org/pdf/2502.17464)

### Inferences
- None of these is a sensible backbone for fNIRS finger-tapping classification. At most, a PPG FM could support an auxiliary systemic-noise regressor in the absence of short channels. That application is untested.

### Gaps
- No physiological FM was found that is trained on slow (<0.5 Hz) hemodynamic signals other than the fMRI and fNIRS models in Section 2.

---

## 4. Do brain-signal FMs help at very low sampling rates (~10 Hz) with slow signals, and how would EEG FMs be adapted?

### Takeaway
No evidence found. Every EEG FM surveyed assumes 128–256 Hz input, and most use about 1 s patches (128–256 samples) and/or spectral targets centred on EEG bands (1–45 Hz). At 10.17 Hz the entire fNIRS signal band (about 0.01–0.5 Hz) would fall into the lowest one or two frequency bins of an EEG FM's spectral tokenizer. Adapting one requires either naive upsampling (which keeps the content in the lowest bins) or time-compression resampling (relabelling 10 Hz data as if it were 200 Hz, which shifts the hemodynamic band into the EEG delta/theta/alpha range). Neither has been validated. fNIRS-native pretraining (MtReNIRS) or fMRI-style designs are better matched to the timescale.

### Cited Findings
- REVE ingests EEG patches with 4D positional encoding and was validated only on EEG tasks. — [arXiv 2510.21585](https://arxiv.org/html/2510.21585v1)
- ST-EEGFormer is fixed to 128 Hz input with 6 s segments. — [GitHub STEEGFormer](https://github.com/LiuyinYang1101/STEEGFormer)
- LaBraM resamples to 200 Hz with 1 s patches, and its tokenizer reconstructs Fourier amplitude and phase. BIOT uses 200 Hz with STFT tokens. CBraMod uses 200 Hz. EEGPT and BENDR use 256 Hz. **[prior knowledge]** — [LaBraM](https://arxiv.org/abs/2405.18765); [BIOT](https://arxiv.org/abs/2305.10351); [CBraMod](https://arxiv.org/abs/2412.07236); [BENDR](https://arxiv.org/abs/2101.12037)
- MtReNIRS is explicitly designed to encode "the slow hemodynamic nature of fNIRS". — [arXiv 2610.36159](https://arxiv.org/abs/2610.36159)
- EEG-FM-Bench v2 includes 2 general time-series models alongside the EEG FMs, so there is some published head-to-head between generic TSFMs and EEG FMs on EEG. Those results were not extracted. — [arXiv 2508.17742](https://arxiv.org/html/2508.17742v2)
- The ICML 2026 EEG-FM-Bench listing finds that compact models with domain-specific inductive biases beat larger models. — [ICML 2026](https://icml.cc/virtual/2026/poster/60932)

### Inferences
- **Patch length.** A hemodynamic response peaks about 5–7 s after onset and lasts about 15–20 s. At 10.17 Hz that is roughly 150–200 samples. An EEG FM patch of 200 samples would then cover one whole HRF in a single token, which leaves almost no temporal token structure in a 20–30 s trial. Upsampling to 200 Hz instead creates about 4,000–6,000 nearly redundant samples per trial.
- **Time-compression trick.** One could pretend 10.17 Hz fNIRS is 200 Hz EEG, which compresses time about 20x. The 0.01–0.5 Hz content then maps to 0.2–10 Hz (EEG delta–alpha) and an HRF spans about 1 s, so patch sizes become sensible. This is untested speculation. HbO/HbR statistics (smooth, highly autocorrelated, drifting) also differ strongly from EEG statistics.
- **Montage.** With coordinate-based positional encodings (REVE, LUNA), the 20 fNIRS channel midpoints would have to be supplied as 3D coordinates. HbO and HbR at the same location would need a chromophore embedding (as MtReNIRS does) or would collide.
- **Comparison with generic TSFMs.** Generic TSFMs (Timestral and similar) are sampling-rate-agnostic sequence models trained on very diverse series. At 10 Hz they are arguably no worse matched than EEG FMs, but they lack spatial or channel structure. This is a relative judgement; no fNIRS evidence exists either way.

### Gaps
- No paper was found that feeds fNIRS (or any signal below 20 Hz) into an EEG FM.
- No fNIRS evaluation of a generic time-series FM (Timestral, Chronos, MOMENT, Moirai) was found in this pass.

---

## 5. Within-subject fine-tuning: does multi-subject pretraining plus per-subject fine-tuning beat per-subject training from scratch? Alignment methods for few-shot calibration

### Takeaway
The evidence for pretraining on many subjects and then fine-tuning per subject is positive but weak and mostly author-reported:
- In EEG: Neuro-GPT, MIRepNet, and LaBraM/CBraMod-style MI results.
- In fNIRS: the MtReNIRS claim, CNN transfer studies, and autism fine-tuning results.

Independent benchmarks show that the advantage depends on full fine-tuning and often shrinks against well-tuned compact baselines. The most reliable cheap gains for few-shot calibration come from:
- Euclidean alignment (EA)
- Riemannian re-centering / Procrustes
- Light per-subject fine-tuning of a cross-subject model

These methods are paradigm-agnostic. They operate on covariance matrices, so they apply directly to fNIRS's 40 variates. Reported results include EA-type methods reaching with 10 trials per class what baselines need 30–40 for.

### Cited Findings
- **Neuro-GPT.** Fine-tuning a pretrained FM on low-data MI (BCI IV-2a) "significantly improve[s]" over training from scratch. — [arXiv 2311.03764](https://arxiv.org/pdf/2311.03764)
- **MIRepNet** (preprint). EA preprocessing plus an MI-specific FM reaches 73.67% on BNCI2014001 with 30% of one subject's trials and converges in about 10 epochs. The scratch baseline margin was not verified. — [arXiv 2507.20254](https://arxiv.org/pdf/2507.20254)
- **HuBERT-style 8-channel BCI FM.** Includes a de-novo-per-fold control and full vs head-only fine-tuning comparisons. The numbers were not retrieved. — [arXiv 2506.01867](https://arxiv.org/abs/2506.01867)
- **"Are EEG FMs Worth It?"** (ICLR 2026). Classic decoders remain highly competitive across protocols, including transfer protocols, and FMs win mainly with full fine-tuning. — [GitHub STEEGFormer](https://github.com/LiuyinYang1101/STEEGFormer)
- **MtReNIRS** (fNIRS, preprint). Claims few-shot within-subject calibration better than prior SOTA fNIRS models. — [arXiv 2610.36159](https://arxiv.org/abs/2610.36159)
- **Skill-assessment fNIRS transformer.** Self-supervised pretraining helps most at 20–30 shots. — [ACM 10.1145/3805808](https://dl.acm.org/doi/10.1145/3805808)
- **fNIRS autism temporal-generalization benchmark** (arXiv 2608.07567, **preprint**). Zero-shot cross-window transfer was near chance, while minimal subject-specific fine-tuning (about 5% of samples) "largely closes the performance gap". So personalization, not the pretrained model alone, drives the gain. — [arXiv 2608.07567](https://arxiv.org/html/2608.07567)
- **fNIRS CNN multi-subject pretraining plus fine-tuning on unseen subjects** reported up to 97.83% on mental tasks. — [PMC11366474](https://pmc.ncbi.nlm.nih.gov/articles/PMC11366474/)
- **Cross-subject transfer for stroke fNIRS MI.** A heterogeneous transfer-learning model improves cross-subject fNIRS MI classification in stroke patients. — [PMC11983500](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11983500/)
- **Euclidean alignment plus EMD** (PLOS ONE 2022). With 10 training trials per class, EA-EMD matched the baseline trained on 30–40 trials. — [PLOS ONE](https://journals.plos.org/plosone/article?id=10.1371%2Fjournal.pone.0263641)
- **Caveat on EA.** A calibration-free online test-time adaptation study found that EA yielded results below source performance on both of its datasets, so EA's benefit is setup-dependent. — [arXiv 2311.18520](https://arxiv.org/html/2311.18520v2)
- **Large-scale longitudinal MI study.** Compares fine-tuning strategies for continual online decoding. — [Pith 2502.06828](https://pith.science/paper/2502.06828)
- **Canonical alignment methods [prior knowledge, not re-fetched].**
  - Euclidean Alignment (He & Wu, IEEE TBME 2020) whitens each subject's trials by the inverse square root of that subject's mean covariance, using unlabelled trials. — [arXiv 1808.05464](https://arxiv.org/abs/1808.05464)
  - Riemannian re-centering (Zanini et al., IEEE TBME 2018) re-centres each session's covariances to the identity. — [IEEE TBME](https://ieeexplore.ieee.org/document/8013808)
  - Riemannian Procrustes Analysis (Rodrigues et al., IEEE TBME 2019) adds stretching and rotation. — [arXiv 1808.09314](https://arxiv.org/abs/1808.09314)

### Inferences
- **A recommended baseline ladder** for the 15-trial setting, built from the evidence above. Every model should be compared against rungs 1 and 2:
  1. Per-subject shrinkage-LDA/SVM on HbO/HbR mean/slope features (classic fNIRS-BCI).
  2. EA- or Riemannian-recentred cross-subject model (trained on the other 44 subjects plus public data), then per-subject head fine-tuning.
  3. A self-supervised fNIRS-pretrained encoder (own MAE/contrastive pretraining, or MtReNIRS if weights appear) with per-subject fine-tuning (head or LoRA).
  4. A generic TSFM (Timestral) or EEG FM, adapted.
- EA requires only unlabelled trials, including rest, to estimate each subject's reference covariance. It fits the project's live-calibration protocol and costs almost nothing.
- **Why self-supervised fNIRS pretraining is plausibly better than an EEG FM or a generic TSFM here.**
  - It matches the timescale (Section 4) and the montage.
  - It can exploit the roughly 45 in-house subjects plus public fNIRS sets, all unlabelled.
  - The only fNIRS-FM evidence (MtReNIRS; the ACM skill model) shows gains specifically in the few-shot regime.
  - The caveats are the small corpus and the absence of finger-level results anywhere.
- **Expected effect size.** EEG benchmarks suggest pretraining gains over a well-tuned compact scratch model are modest (a few percentage points) when they exist. With only 3 trials per finger, evaluation variance will likely exceed such gains. The team should use repeated within-subject cross-validation and report confidence intervals.

### Gaps
- No study was found that tests pretraining plus within-subject fine-tuning against scratch for fNIRS individual-finger classification.
- No fNIRS study combines EA or Riemannian alignment with a pretrained deep encoder.
- MtReNIRS's few-shot numbers and protocol are not public in the abstract.
