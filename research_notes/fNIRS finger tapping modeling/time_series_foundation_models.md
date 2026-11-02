# Time-Series Foundation Models (TSFMs) for Few-Shot, Subject-Specific fNIRS Finger-Tap Classification (as of Nov 2026)

Scope note: These notes cover the research questions in the brief. The project setting is 40 variates (20 channels x HbO/HbR) at 10.17 Hz, about 5,700 samples per subject, 15 labelled tap trials plus rest, and a causal live decoder. Throughout, **forecasting benchmarks** (GIFT-Eval, fev-bench, TIME) and **classification evidence** (UCR/UEA, HAR, EEG) are kept separate. Items marked "(prior knowledge, not re-fetched)" come from my training data, which runs to mid-2026, and were not re-checked against a live page in this session. The report writer should treat them as lower-confidence.

---

## Q1. Model-by-model comparison on the properties that matter here

### Takeaway
Timestral is real and was released 15 Oct 2026. Its weights page and repo confirm most of the brief: four sizes, a causal patch-32 transformer with time and variate attention, 32,768 context, a 1,024-step horizon per pass, 21 quantiles, and past, known-future and categorical covariates. Several points are missing from the brief or wrong in it:
- **Embeddings:** there is no documented hidden-state or embedding API.
- **Fine-tuning:** there is no public fine-tuning code. Fine-tuning is offered commercially through "Mistral Forge."
- **Tech report:** it is "coming soon."
- **"Finetunes" on the Hub:** the five listed for Timestral-209M appear to be CoreML conversions and tiny-random test stubs, not real domain fine-tunes.

For explicit classification and embedding use, MOMENT and Mantis/MantisV2 are the models built for it. Among forecasters, Chronos-2 and TimesFM 2.5 have the most mature covariate tooling and community fine-tuning.

### Cited Findings

**Timestral (Mistral, 15 Oct 2026)**
- It comes in four sizes: 5M, 28M, 123M and 209M parameters. All share one architecture and training recipe. Context is 32,768 time steps, and it supports multivariate forecasting with past-only and known-future covariates. Output is 21 quantiles trained with pinball loss as a discrete approximation of CRPS — [Mistral blog](https://mistral.ai/news/timestral/)
- **Covariate-aware attention.** Each input series has a role: target, past-only covariate or known-future covariate. Known-future covariates are visible across the whole window, targets stay causal, and "information flows only from covariates to targets" — [Mistral blog](https://mistral.ai/news/timestral/). The repo adds that "covariates feed targets but never read them, and only known-future covariates see the horizon" — [GitHub mistralai/timestral](https://github.com/mistralai/timestral)
- **Decoupled Horizon Forecasting (DHF).** Contiguous patch masking hides the values to be forecast, so those values are lost as context. DHF keeps the full history in the sequence and adds learned forecast tokens that read the history before them. Each observed value is both a target and context, true gaps stay flagged as missing, and horizon length and missing-data augmentation are tuned independently. Mistral contrasts this with the causal decoders in Toto 2.0 and TimesFM-3 — [Mistral blog](https://mistral.ai/news/timestral/)
- **Model card for the 209M model.** It has 24 layers and embedding dimension 768, with F32 safetensors. Patch size is 32, and each patch is embedded from its values plus missing-value indicators. Context is up to 32,768 steps (1,024 patches). The horizon is up to 1,024 steps (32 patches) per forward pass; longer horizons are forecast block by block, appending each block's median. Quantiles run from 0.01 to 0.99. Missing values are passed as NaN, and categorical covariates are target-encoded — [HF model card Timestral-209M](https://huggingface.co/mistralai/Timestral-209M)
- **Repo API.** Load with `TimestralForecaster.from_pretrained(...)` and call `.forecast(context, prediction_length=...)`. Outputs are `.quantiles` with shape (B, V, horizon, 21), plus `.median` and `.quantile(level)`.
  - Target shapes: (B, V, T), (B, T) or (T,).
  - Past covariates: (B, C_past, T).
  - Known-future covariates: (B, C_known, T + horizon). **Rows that contain only 0/1 values are treated as indicators**, which suits stimulus boxcars.
  - Categorical codes are target-encoded for univariate targets. Multivariate targets receive raw codes.
  - An `observation_mask` is supported.
  - **Inference only.** Hidden states and embeddings are not documented.
  - Code is Apache-2.0, and the weights carry a separate Modified MIT license.
  - fp32 file sizes run from 21 MB (5M) to 837 MB (209M). Requirements are Python ≥3.10 and torch ≥2.4.
  - Source: [GitHub mistralai/timestral](https://github.com/mistralai/timestral)
- **Training data.** It is mostly synthetic: univariate processes with trends, seasonality and noise, combined into multivariate series with nonlinear dependencies. Pre-training is on purely synthetic data at context 8,192. Post-training uses a mix of real and synthetic data at a 4x longer context. **The real data sources are not named** — [Mistral blog](https://mistral.ai/news/timestral/)
- **Forecasting benchmarks (vendor-reported, single checkpoint, zero-shot):**
  - GIFT-Eval GMean WQL: 209M 0.4460, 123M 0.4476, t0-gamma 0.4520, TimesFM-3 0.4557.
  - GIFT-Eval MASE: 209M 0.6575, 28M 0.6780, TimesFM-3 0.6668.
  - TIME CRPS: 209M 0.5223, 28M 0.5344, 5M 0.5445, Toto-2.0-2.5B 0.5394.
  - fev-bench SQL skill: 209M 50.39%, 28M 48.42%, Chronos-2 47.28%.
  - Mistral also claims the 28M model beats Chronos-2, which is about 4x larger, on GIFT-Eval and TIME.
  - Source: [Mistral blog](https://mistral.ai/news/timestral/). The card gives fev-bench MASE skill as 39.49 — [HF card](https://huggingface.co/mistralai/Timestral-209M)
- **Latency (vendor).** On an 8-thread CPU, a one-day-ahead forecast from three weeks of 15-minute history (about 2,016 steps) takes 17 ms with the 5M model and 113 ms with the 209M model. The 28M model is about 3.6x faster than the 209M. The 123M model is within 0.2% of the 209M score at about three-quarters of its latency. No GPU is needed — [Mistral blog](https://mistral.ai/news/timestral/). Secondary coverage gives conflicting figures of 10 ms and 140 ms — [search summary of aiweekly / marktechpost coverage](https://www.marktechpost.com/2026/10/18/mistral-timestral-time-series-foundation-model/)
- **Fine-tuning and adaptation.** Mistral advertises fine-tuning on proprietary data, "architectural extensions, such as domain-specific covariates," control of the training mix, replay of pre-training data and domain-specific synthetic data, all through **Mistral Forge**, a commercial service. It is not part of the open repo — [Mistral blog](https://mistral.ai/news/timestral/)
- **Tasks and domains.** Classification is not mentioned. Anomaly detection appears only as a narrative use case, using quantile bands for alert thresholds, with no benchmark. Physiological and medical data are not mentioned; the stated domains are industrial, energy, finance, supply chain and capacity planning — [Mistral blog](https://mistral.ai/news/timestral/)
- **Model card gaps.** The card has no limitations section, no fine-tuning guidance, no embedding access and no notes on sampling frequency or normalization. The tech report is "coming soon" — [HF card](https://huggingface.co/mistralai/Timestral-209M)
- **Hub "finetunes" of Timestral-209M (5 repos).**
  - `coreai-community/Timestral-209M-CoreAI` and `mlboydaisuke/Timestral-209M-CoreAI`, both labelled "Time Series Forecasting."
  - `general-forecast/timestral-209m`, with no description.
  - `tiny-random/timestral` and `yujiepan/timestral-tiny-random`, each with about 671k downloads (likely CI test traffic).
  - None of them describes training data or a LoRA or full fine-tuning method.
  - Source: [HF finetune listing](https://huggingface.co/models?other=base_model:finetune:mistralai/Timestral-209M)
- A web search for community Timestral LoRA, fine-tuning or embedding work returned nothing relevant — [WebSearch, 2 Nov 2026; no hits]

**Chronos family (Amazon)**
- **Chronos-2** (arXiv 2510.15821, Oct 2025). Group attention shares information across the series in a group, which enables in-context learning. The model handles univariate, multivariate and covariate-informed forecasting zero-shot. It is trained on synthetic data that imposes multivariate structure on univariate series, and it claims SOTA on fev-bench, GIFT-Eval and Chronos Benchmark II, with wide margins on covariate tasks — [arXiv 2510.15821](https://arxiv.org/abs/2510.15821)
- **Chronos-2 card.** About 120M parameters, encoder-only and T5-encoder-inspired, with group attention. Max context is 8,192 and max prediction length is 1,024. It supports multivariate input plus past-only and known-future real and categorical covariates. License is Apache-2.0. Throughput is over 300 forecasts/s on one A10G, and it runs on CPU. The card documents no official fine-tuning method, but the Hub shows 29 adapters and 16 finetunes — [HF amazon/chronos-2](https://huggingface.co/amazon/chronos-2)
- Chronos-2 has been fine-tuned with LoRA on wearable data: 19 channels with 336-step input to predict the next 24 h, as a population-level setup — [OpenMHC arXiv 2607.16235](https://arxiv.org/pdf/2607.16235)
- **Chronos-2 as a frozen classifier backbone (4th-layer features)** reached a 0.7242 average on the MantisV2 EEG suite and 0.6849 on HAR — [MantisV2 arXiv 2602.17868](https://arxiv.org/html/2602.17868v1)
- **Chronos (T5) and Chronos-Bolt** (prior knowledge, not re-fetched). Chronos tokenizes scaled values into bins with a T5 encoder-decoder and is univariate. Chronos-Bolt is a patch-based, direct multi-step quantile model that is much faster. Both are Apache-2.0, and the repo has fine-tuning scripts — [amazon-science/chronos-forecasting](https://github.com/amazon-science/chronos-forecasting)

**TimesFM (Google)**
- **TimesFM 2.5** has 200M parameters, context up to about 16k points, and continuous quantile forecasts up to a 1k-step horizon via an optional quantile head. Covariates are handled through XReg, a regression on covariates, "added back" for 2.5. The official PyPI and repo list a LoRA fine-tuning example via HF Transformers and PEFT. A third-party guide lists "Native LoRA: No; Fine-tuning: Full + ICF (in-context fine-tuning)" — [TSFM.ai TimesFM 2.5 page](https://tsfm.ai/models/google/timesfm-2.5-200m-pytorch); [PyPI timesfm](https://pypi.org/project/timesfm/2.0.1/); [TSFM.ai LoRA guide](https://tsfm.ai/blog/lora-peft-time-series-foundation-models). These are secondary sources; check against [google-research/timesfm](https://github.com/google-research/timesfm).
- **TimesFM-3** exists (Mistral benchmarks against it) and uses a causal decoder with contiguous patch masking — [Mistral blog](https://mistral.ai/news/timestral/). Its size and license were not verified.

**Moirai (Salesforce)**
- **Moirai 2.0** is a simpler decoder-only design with a single patch size, quantile forecasting and multi-token prediction, trained on 36M series. Its size is unclear in secondary sources: TSFM.ai lists an "11M" variant, with LoRA "research only" and full fine-tuning via uni2ts — [TSFM.ai LoRA guide](https://tsfm.ai/blog/lora-peft-time-series-foundation-models). Not verified against the Salesforce model card.
- **Moirai 1.x and Moirai-MoE** (prior knowledge, not re-fetched). These are masked encoders with "any-variate attention," which flattens variates into one sequence with variate IDs, and multiple patch sizes chosen by frequency. They support past and future covariates and are non-causal encoders. Weights were released under CC-BY-NC-4.0 for some versions. Fine-tuning is supported in uni2ts — [SalesforceAIResearch/uni2ts](https://github.com/SalesforceAIResearch/uni2ts); Moirai [arXiv 2402.02592](https://arxiv.org/abs/2402.02592); Moirai-MoE [arXiv 2410.10469](https://arxiv.org/abs/2410.10469)

**MOMENT (CMU)** (prior knowledge, not re-fetched except as noted)
- T5-encoder masked-reconstruction model in Small, Base and Large sizes (Large is about 385M). It takes a fixed 512-step input with patch length 8 and is channel-independent and non-causal. It explicitly supports classification, anomaly detection and imputation through embeddings or task heads. Weights are open — [MOMENT arXiv 2402.03885](https://arxiv.org/abs/2402.03885); [moment-timeseries-foundation-model GitHub](https://github.com/moment-timeseries-foundation-model/moment)
- **Single-thread CPU latency (verified).** In a synthetic diagnostic, median latency rose from 82.48 ms for MOMENT-Small to 1,354.18 ms for MOMENT-Large. The pretraining gain on classification did not grow with scale: +2.29 pp for Small vs +1.76 pp for Large — [arXiv 2610.30950](https://arxiv.org/html/2610.30950)

**Mantis / Mantis+ / MantisV2 (classification foundation models)**
- **Mantis (2025)** is a lightweight calibrated classification foundation model. It reports beating prior foundation models both frozen and fine-tuned, with the lowest calibration error — [MantisV2 search summary / Mantis arXiv 2502.15637](https://arxiv.org/abs/2502.15637)
- **Mantis+** is the original architecture retrained on 2M synthetic CauKer series: 8.1M parameters, or 2.9M after pruning. **MantisV2** is a refined encoder with 4.2M parameters (2.2M pruned), conv kernel 41, SwiGLU, RMSNorm and RoPE. Both use 6 layers, 8 heads, 32 tokens and dimension 256. The embedding concatenates the CLS token with the mean of the other tokens, giving 512 dimensions — [MantisV2 arXiv 2602.17868](https://arxiv.org/html/2602.17868v1)
- **Input and channels.** Input is resized or padded to a fixed length, 512 by default and a multiple of 32. Channels are processed independently and their embeddings concatenated, so the classifier input is d x channels. Channel-mixing adapters are left to future work. Weights are on HF, and the page states no license — [MantisV2 arXiv 2602.17868](https://arxiv.org/html/2602.17868v1)

**Toto (Datadog)**
- **Toto 2.0** has five open-weight sizes from 4M to 2.5B. The README says "fine-tuning and exogenous variable support are planned for a future 2.0 release." Toto 1.0 (151M) is the version to use for fine-tuning and exogenous variables today — [PyPI toto-2](https://pypi.org/project/toto-2/); [TSFM.ai guide](https://tsfm.ai/blog/lora-peft-time-series-foundation-models). Mistral describes Toto 2.0 as a causal decoder with contiguous patch masking — [Mistral blog](https://mistral.ai/news/timestral/)

**Models not verified this session** (prior knowledge, not re-fetched; listed so the writer knows they were not dropped)
- **Timer / Timer-XL / Sundial (THUML).** These are causal, decoder-only, generative models. Timer-XL adds multivariate "TimeAttention" for long context. Sundial is a flow-matching generative forecaster. They are open on HF — [Timer-XL arXiv 2410.04803](https://arxiv.org/abs/2410.04803); [Sundial arXiv 2502.00816](https://arxiv.org/abs/2502.00816)
- **Tiny Time Mixers (IBM Granite TTM r1/r2).** Under 1M to a few M parameters, MLP-Mixer based and non-transformer. They take fixed context lengths (for example 512 or 1,024) and support channel mixing and exogenous/control variables in fine-tuning. Apache-2.0, with official fine-tuning notebooks — [TTM arXiv 2401.03955](https://arxiv.org/abs/2401.03955); [ibm-granite/granite-tsfm](https://github.com/ibm-granite/granite-tsfm)
- **Lag-Llama.** Univariate, decoder-only (causal), with lag features and a Student-t head. About 2.5M parameters, Apache-2.0, with fine-tuning supported — [arXiv 2310.08278](https://arxiv.org/abs/2310.08278)
- **TabPFN-TS.** Treats forecasting as tabular regression on time features with TabPFN v2, and covariates go in as table columns — [arXiv 2501.02945](https://arxiv.org/abs/2501.02945)

**Newer (2025–2026) classification-oriented models**
- **UTICA** (ICLR 2026 workshop) is a Mantis-backbone model with DINOv2-style self-distillation. It reports 0.794 average UCR linear-probe accuracy, winning 52 of 128 datasets, and claims SOTA on UCR and UEA — [arXiv 2603.01348](https://arxiv.org/html/2603.01348v1)
- **Zeus** (arXiv 2607.01918) is a "tuning-free" TSFM. It uses 1-NN on embeddings over 26 UEA datasets and claims the best average accuracy with linear probing — [arXiv 2607.01918](https://arxiv.org/pdf/2607.01918)
- **Reverso** (2.6M parameters) is a forecasting model. Frozen features with a Random Forest reach about 74% on multivariate UEA, matching TiRex — [arXiv 2602.17634](https://arxiv.org/pdf/2602.17634)
- **In-context TSC with tabular foundation models:**
  - **RocketPFN** (ROCKET features + TabPFN v2.5) matches HC2 on 92 UCR datasets (0.900 vs 0.900). It significantly beats MOMENT, Mantis and MantisV2 (p<0.001) — [arXiv 2606.21786](https://arxiv.org/html/2606.21786v1)
  - **MASHT** (MultiRocket + Hydra + in-context tabular model) reports a lower average rank than HIVE-COTE 2.0 on univariate tasks — [arXiv 2607.19234](https://arxiv.org/html/2607.19234)
  - **TimEE** (end-to-end ICL classification) — [arXiv 2607.07500](https://arxiv.org/pdf/2607.07500)

### Inferences
- **Timestral fit.** On paper, Timestral is the best match for the "known-future stimulus indicator" idea. Its covariate-to-target attention plus the 0/1 indicator handling means a tap boxcar or HRF-convolved regressor can be passed as a known-future covariate with no code changes. Context of about 5,700 samples x 40 variates is well within limits.
- **Timestral embeddings.** Getting embeddings from Timestral means writing PyTorch forward hooks on internal layers, because nothing official exists. LoRA would mean writing a training loop with PEFT on the open PyTorch modules and a pinball loss. That is feasible because the weights and inference code are open, but it is unsupported and undocumented, with no tech report.
- **Timestral's fNIRS evidence.** It is synthetic-heavy, and its real-data sources are undisclosed. There is no evidence for or against Timestral on physiological signals; its benchmark lead is on GIFT-Eval-style operational and industrial data.
- **Causality by model:**
  - Strictly causal: Timestral, Timer/Sundial, Lag-Llama, TimesFM (decoder) and Toto.
  - Bidirectional over the context window: MOMENT, Mantis, Chronos-2 (encoder) and Moirai 1.x.
  - Encoder models can still be used causally, by feeding only past data in a sliding window. "Causal" in the deployment sense is a property of the windowing, not the architecture.
- **Fallback choice.** For a frozen-embedding classification baseline, MantisV2 (2–4M parameters, CPU-cheap, classification-native) or MOMENT-Small are the natural comparators. Chronos-2 4th-layer features are a third.

### Gaps
- No Timestral tech report exists yet. Layer counts for the 5M, 28M and 123M models, the exact real-data mixture, and any ablation of DHF are not public.
- The 7 open GitHub issues on mistralai/timestral could not be read. The general-forecast/timestral-209m repo's content is unknown.
- Moirai 2.0's official size and license, TimesFM-3's size and license, and current TTM, Timer-XL and Sundial details were not verified this session.
- The license terms of the "Modified MIT" weights were not read, for example whether they restrict commercial use. For a student project this is probably irrelevant.

---

## Q2. Evidence on TSFMs used for time-series classification

### Takeaway
Under frozen-embedding protocols, TSFMs are competitive but **do not beat strong non-pretrained baselines**: ROCKET, Hydra and Quant beat the best TSFM (Mantis) on UEA. Pretrained weights add only about 1.4–5.2 pp over architecture-matched random-init encoders. Classification-native models (Mantis/MantisV2/UTICA) beat forecasting TSFMs used as feature extractors. Logistic regression on pooled or intermediate-layer embeddings is the standard probe.

### Cited Findings
- **"Random Initialization as a Baseline for TSFMs" (arXiv 2610.30950, Oct 2026), protocol.** Seven instances were tested: MOMENT S/B/L, Mantis, MantisV2, UniTS and NuTime. Encoders were frozen, with ridge, logistic regression, RBF-SVM and random forest heads, on the UEA multivariate archive. Fine-tuning and LoRA were *not* evaluated — [arXiv 2610.30950](https://arxiv.org/html/2610.30950)
- **Pretrained vs random-init** (accuracy averaged over the four heads):

  | Model | Pretrained | Random-init |
  |---|---|---|
  | MOMENT-Small | 0.703 | 0.680 |
  | Mantis | 0.728 | 0.702 |
  | MantisV2 | 0.721 | 0.695 |
  | UniTS | 0.651 | 0.628 |
  | NuTime | 0.626 | 0.574 |

  Pretraining wins 127, ties 3 and loses 53 of 183 pairs, a mean gain of +2.58 pp. Only NuTime is significant after Holm correction — [arXiv 2610.30950](https://arxiv.org/html/2610.30950)
- **Same paper, 24-dataset UEA subset.** ROCKET scores 0.754 (avg rank 3.48), Hydra 0.752, Quant 0.752, and the best foundation model, Mantis, 0.731 (rank 3.94). The authors conclude that "much of the downstream performance may come from the architecture and aggregation pipeline" — [arXiv 2610.30950](https://arxiv.org/html/2610.30950)
- **MantisV2 paper, zero-shot frozen protocol** (StandardScaler + logistic regression).
  - **HAR averages:** MantisV2 0.7562, Mantis+ 0.7459, NuTime 0.7382, TiRex 0.6993, Chronos-2 0.6849, MOMENT 0.6789.
  - **EEG averages:** MantisV2 0.7363, Mantis+ 0.7348, TiConvNext 0.726, Chronos-2 0.7242, MOMENT 0.7023.
  - On UEA-27, Mantis+ and MantisV2 beat the other foundation models by more than 2%.
  - Logistic regression "significantly improved most methods on UCR and UEA, but not on EEG."
  - Source: [arXiv 2602.17868](https://arxiv.org/html/2602.17868v1)
- **MantisV2 test-time tricks.**
  - Intermediate-layer features beat final-layer features. Layer 3 is best for the 2M-sample model, and other backbones were probed at MOMENT layer 10, TiRex layer 5 and Chronos-2 layer 4.
  - Concatenating CLS and mean tokens is best.
  - Self-ensembling over interpolation lengths 128/256/512/1024 plus first differences adds 0.5–0.7% on UCR.
  - Cross-model fusion with TiViT/TiConvNext gives the best results.
  - The authors say fine-tuned MantisV2 is matched by frozen models with fusion.
  - Source: [arXiv 2602.17868](https://arxiv.org/html/2602.17868v1)
- **UTICA** reports 0.794 average UCR linear-probe accuracy (52/128 wins) — [arXiv 2603.01348](https://arxiv.org/html/2603.01348v1)
- **RocketPFN** (random conv features + TabPFN in-context) significantly outperforms MOMENT, Mantis and MantisV2 (p<0.001) and matches HC2 (0.900) on 92 UCR datasets — [arXiv 2606.21786](https://arxiv.org/html/2606.21786v1)
- **AIMultiple 2026 benchmark** (33 UCR/UEA datasets, logistic probes on pooled foundation-model embeddings). HIVE-COTE 2 ranks first, and the top group is mostly convolutional transforms rather than pretrained models — [AIMultiple](https://aimultiple.com/time-series-classification). This is a secondary, industry source.
- **Reverso** frozen features + Random Forest reach about 74% on multivariate UEA, similar to TiRex — [arXiv 2602.17634](https://arxiv.org/pdf/2602.17634)

### Inferences
- **What to expect from TSFM embeddings.** Frozen TSFM embeddings are unlikely to beat a well-tuned MiniRocket/ROCKET + ridge or LDA baseline. With 15 trials, a fixed random-feature or hand-crafted pipeline (mean HbO/HbR slope and peak per channel + shrinkage LDA) is the bar to clear.
- **What "few-shot" means in these numbers.** UEA/UCR training sets are typically tens to hundreds of labelled series per class. 3 trials per finger is far below that, so the benchmark numbers overstate what to expect.
- **Required controls.** Any TSFM-embedding classifier in the project should be compared with (a) the same architecture with random weights and (b) MiniRocket, following 2610.30950's recommendation.
- **Channel-independent encoders.** Mantis, MOMENT and Chronos-2 (when variates are treated as separate series) produce per-channel embeddings: 40 channels x 512 dimensions = 20,480 features for 15 trials. That needs heavy regularization (PCA, shrinkage LDA, strong L2), or pooling across channels within regions.

### Gaps
- I did not find a paper actually titled "Are time series foundation models ready for classification?" The closest equivalents are 2610.30950 and the RocketPFN comparisons.
- I found no head-to-head of frozen probe vs full fine-tuning vs LoRA for a TSFM on UCR/UEA in this session. MOMENT's original paper reports its own SVM-on-embeddings results, which I did not re-fetch.
- No MiniRocket vs TSFM numbers were obtained (2610.30950 evaluated ROCKET, Hydra and Quant, not MiniRocket).

---

## Q3. TSFMs on physiological / biomedical signals (EEG, ECG, fNIRS, fMRI, wearables)

### Takeaway
General TSFMs transfer reasonably as frozen feature extractors for EEG classification, roughly matching EEG-specific foundation models in recent benchmarks. Zero-shot *forecasting* of neural signals shows spectral "hallucination" failure modes, and forecast-based anomaly detection often fails to beat trivial baselines. **No study of general TSFMs on fNIRS was found.** fNIRS-specific self-supervised models exist, and an fMRI-to-fNIRS transfer attempt failed (chance level).

### Cited Findings
- **NeuroAtlas (arXiv 2605.14698, May 2026)** benchmarks 10 EEG foundation models, 3 TSFM families and 7 supervised baselines with frozen-encoder probes. EEG-specific foundation models "do not consistently beat general time series models" — [alphaxiv NeuroAtlas](https://www.alphaxiv.org/abs/2605.14698.md)
- **OTiS** (a general TSFM pretrained mostly on ECG and weather) was evaluated on EEG age prediction, seizure detection and event classification. Zero-shot uses a frozen model with class prototypes. It is competitive with EEG-pretrained models on Epilepsy seizure detection. The authors say zero-shot EEG features separate by frequency band but that clinical utility is unclear — [arXiv 2502.21086](https://arxiv.org/html/2502.21086v2)
- **MantisV2 EEG suite (frozen + LR):** MantisV2 0.7363, Chronos-2 0.7242, MOMENT 0.7023. LR did not help on EEG, unlike on UCR/UEA — [arXiv 2602.17868](https://arxiv.org/html/2602.17868v1)
- **"Biological Hallucinations in TSFMs" (ICML 2026)** benchmarks Chronos-T5-Small and TimesFM-1.0-200M against DLinear and PatchTST on PhysioNet motor-imagery EEG. It introduces a spectral-fidelity metric, the Jensen-Shannon divergence of power spectral densities, to quantify how far forecasts drift from realistic EEG spectra — [ICML 2026](https://icml.cc/virtual/2026/71450). I saw only the abstract; numeric results were not obtained.
- **"Foundations without Fundamentals: Zero-Shot Blind Spots in Time Series FMs"** (ICML 2026) — [ICML](https://icml.cc/virtual/2026/71480). Only the title was surfaced; content was not read.
- **LoRA on Lag-Llama, Moirai and Chronos for ICU sepsis vital-sign forecasting** significantly improves forecasting, to results comparable to SOTA models trained from scratch. Full fine-tuning usually beats LoRA for the Small/Base variants. This is population-level, not per-patient — [arXiv 2405.10216](https://arxiv.org/abs/2405.10216)
- **NormWear** is a wearable physiological foundation model (PPG, ECG, EEG, GSR, IMU) with zero-shot via signal–text alignment, evaluated on 18 downstream tasks — [arXiv 2412.09758](https://arxiv.org/pdf/2412.09758v2)
- **OpenMHC** LoRA-fine-tuned Chronos-2 on 19-channel wearable data (population-level) — [arXiv 2607.16235](https://arxiv.org/pdf/2607.16235)
- **fNIRS-specific results:**
  - **Skill-assessment transformer.** Self-supervised pretraining on raw fNIRS from laparoscopic and intubation tasks gives over 88% accuracy. It uses fNIRS-specific channel attention, adapts to new procedures with few labels via a lightweight adapter, and appeared in ACM Trans. Computing for Healthcare, May 2026 — [arXiv 2506.22476 summary](https://aitopics.org/doc/arxivorg:F1FF3CAD)
  - **Masked autoencoder** for fNIRS (BCI 2025). It is comparable to supervised learning with one-third of the labels — [search result summary, DGIST](https://scholar.dgist.ac.kr/handle/20.500.11750/58409)
  - **fMRI-pretrained models fine-tuned on fNIRS** did not exceed chance (50%) — [HCI International 2026 AC best paper page](https://2026.hci.international/AC-best-paper-award.html). Secondary summary; primary paper not read.
- A FAPESP-funded project on evaluating foundation models for physiological signals exists but has no results yet — [FAPESP](https://bv.fapesp.br/en/auxilios/119211/evaluation-of-foundation-models-for-physiological-signals)

### Inferences
- **Why fNIRS is hard for these models.** Hemodynamic signals are slow, low-SNR and dominated by systemic physiology: cardiac (~1 Hz), respiration (~0.2–0.3 Hz), Mayer waves (~0.1 Hz) and motion artefacts. Mayer waves at ~0.1 Hz sit right in the task band.
  - A TSFM forecaster will model these quasi-periodic components well, since synthetic training emphasizes seasonality and noise.
  - That makes it a reasonable "physiological noise predictor." But the task-evoked response for one finger vs another differs mainly in *spatial pattern across channels*, which is subtle, not in temporal shape.
  - Models with variate attention (Timestral, Chronos-2 group attention, Moirai any-variate) are the only ones that can exploit cross-channel structure. Channel-independent encoders (MOMENT, Mantis) cannot, except through the downstream classifier.
- **Finger discrimination is the hard part.** Individual-finger discrimination from fNIRS is hard even for bespoke methods, because the motor-cortex representations of the fingers overlap at fNIRS spatial resolution. Expect tap vs rest to be feasible and finger identity to be near chance unless the montage is dense. This is domain knowledge, not from a fetched source; other researchers' notes on fNIRS finger decoding should confirm it.
- **Sampling rate.** TSFMs are nominally frequency-agnostic: they see indices, not Hz. 10 Hz fNIRS looks to them like a smooth, strongly autocorrelated, low-frequency series. That is comparable to the hourly or 15-minute operational data in GIFT-Eval in "samples per cycle" terms: a Mayer wave is ~100 samples per cycle, and cardiac is ~10 samples per cycle.

### Gaps
- No publication was found that applies Chronos, TimesFM, Moirai, MOMENT, Mantis or Timestral to fNIRS, for forecasting or for classification. This is a genuine literature gap, and possibly a contribution opportunity for the student project.
- The quantitative results of the "Biological hallucinations" and "Zero-shot blind spots" papers were not obtained.
- fMRI (BOLD) applications of general TSFMs were not found in this session.

---

## Q4. Parameter-efficient fine-tuning (PEFT) with very small data; per-subject adaptation

### Takeaway
LoRA on TSFMs is established for *population-level* domain adaptation in vital signs and wearables, and full fine-tuning often beats LoRA there. There is essentially no published evidence on LoRA with about 15 labelled trials per subject. The closest personalization work is PhysioPFM (ICML 2025), whose method details could not be retrieved. With 15 trials, frozen backbone + linear head, or in-context use, is the safer default.

### Cited Findings
- **LoRA for out-of-domain vital-sign forecasting** (Lag-Llama, Moirai, Chronos) gives significant gains. Full fine-tuning usually outperforms LoRA for the Small/Base sizes — [arXiv 2405.10216](https://arxiv.org/abs/2405.10216)
- **PhysioPFM, "Efficient Personalized Adaptation for Physiological Signal Foundation Model" (ICML 2025).** It proposes efficient personalization of TSFMs for physiological signals, motivated by privacy (patient data cannot go to the cloud) — [ICML poster](https://icml.cc/virtual/2025/poster/46446); [OpenReview](https://openreview.net/forum?id=55ysNwbOTI) (blocked by a verification wall; method details unread)
- The fNIRS skill-assessment foundation model adapts to a new procedure with few labels through a lightweight adapter module — [aitopics summary of arXiv 2506.22476](https://aitopics.org/doc/arxivorg:F1FF3CAD)
- **Official tooling status:**
  - **TimesFM 2.5:** official LoRA/PEFT fine-tuning example, plus "in-context fine-tuning" — [PyPI timesfm](https://pypi.org/project/timesfm/2.0.1/); [TSFM.ai](https://tsfm.ai/blog/lora-peft-time-series-foundation-models)
  - **Toto 2.0:** fine-tuning not yet supported — [PyPI toto-2](https://pypi.org/project/toto-2/)
  - **Chronos-2:** no official LoRA on the card, but 29 community adapters on the Hub — [HF chronos-2](https://huggingface.co/amazon/chronos-2)
  - **Timestral:** no open fine-tuning; only commercial Forge — [Mistral blog](https://mistral.ai/news/timestral/)
- **MantisV2:** frozen models with cross-model fusion match fine-tuned MantisV2, which suggests fine-tuning brings limited gains for classification-native encoders — [arXiv 2602.17868](https://arxiv.org/html/2602.17868v1)
- **Pretrained vs random-init gap** for frozen features is only about 2.6 pp on average, so the backbone's pretrained knowledge contributes modestly at the frozen stage — [arXiv 2610.30950](https://arxiv.org/html/2610.30950)

### Inferences
- **Data budget for LoRA.** Per-subject calibration data is about 5,700 samples x 40 variates, but only 15 labelled events.
  - For *self-supervised* adaptation (forecasting the subject's own signal with pinball loss), all ~5,700 samples are usable. That is plausible LoRA territory: rank 4–8 on attention projections, a few epochs, early stopping on held-out later blocks.
  - For *supervised* classification, 15 events will overfit any LoRA adapter. Train only a linear or LDA head, or use prototype/nearest-centroid classification on frozen features.
- **A middle ground.** Self-supervised LoRA on the calibration run, teaching the model this subject's physiological noise, followed by a frozen-feature classifier or residual scoring. This split uses unlabelled data for the backbone and labelled trials only for the head, and it is the most defensible design. No published precedent was found for TSFMs; it mirrors common test-time and self-supervised adaptation practice.
- **Implementation on Timestral.** Since Timestral has no training code, LoRA there means writing a custom training loop. Chronos-2 or TimesFM 2.5 would be lower-friction choices for the PEFT experiment.

### Gaps
- PhysioPFM's mechanism (LoRA, generated adapters or prompts), base model and few-shot protocol could not be retrieved because the OpenReview page was blocked.
- No paper found on per-subject LoRA of a general TSFM for EEG, fNIRS or BCI with fewer than 50 labelled trials.
- No evidence was found on prompt tuning or last-layer-only fine-tuning for TSFMs in small-data classification.

---

## Q5. Forecast error / likelihood as a classifier or anomaly score

### Takeaway
Forecast-residual anomaly detection with TSFMs has a poor track record. An ICLR 2026 paper found that MOMENT, Chronos, TimesFM, Time-MoE and TSPulse were not significantly better than one-liner baselines (moving-window variance, squared difference). Forecasters also "adapt into" anomalous segments, so error spikes only at transitions. The counterfactual "no-tap" deviation idea needs strong controls. The hypothesis-conditioned pinball-loss comparison is more principled: a likelihood ratio between conditional forecasts. But it has no direct TSFM precedent, and it depends on the model actually learning the covariate-to-target effect in context.

### Cited Findings
- **"When Foundation Models are One-Liners" (ICLR 2026)** tested MOMENT, Chronos, TimesFM, Time-MoE and TSPulse across sizes and context lengths. Anomaly-detection performance "did not differ significantly from simple one-liner baselines: moving-window variance and squared-difference." The authors call current approaches insufficient — [ICLR 2026](https://iclr.cc/virtual/2026/poster/10010437); [mlanthology](https://mlanthology.org/iclr/2026/zhu2026iclr-foundation/)
- **Zero-shot multivariate anomaly detection (arXiv 2607.12454).** In forecasting-based detection, the model adapts to anomalous dynamics within a sliding window, keeping prediction error low deep inside an anomalous segment. Error spikes at transitions into and out of anomalies, which makes the method better suited to change-point detection — [arXiv 2607.12454](https://arxiv.org/pdf/2607.12454) (via search summary)
- **On noisy periodic series**, Chronos does best among TSFMs, followed by TimesFM — [arXiv 2501.00889](https://arxiv.org/pdf/2501.00889)
- **Chronos-2 in-context learning.** Its claimed ICL comes from training on synthetic data with imposed multivariate structure, and it shows wide margins on covariate tasks. The model can use in-context covariate–target relations without fine-tuning — [arXiv 2510.15821](https://arxiv.org/abs/2510.15821)
- **Timestral design.** Known-future covariates are visible over the horizon, and information flows only from covariates to targets. 0/1 rows are treated as indicators — [Mistral blog](https://mistral.ai/news/timestral/); [GitHub](https://github.com/mistralai/timestral)
- **Timestral's only anomaly guidance** is to use quantile bands as alert thresholds, with no benchmark — [Mistral blog](https://mistral.ai/news/timestral/)

### Inferences
- **Counterfactual "no-tap" forecast + deviation score:**
  - The ~5–7 s hemodynamic peak spans about 50–70 samples. A forecast from just before tap onset predicts "background" well for the first 1–2 s. After that the residual includes the evoked response, plus any unpredictable Mayer wave or motion.
  - The "adapts into the anomaly" pitfall applies. In a rolling-origin setup, once the context includes the rising HRF, the model extrapolates it, so the residual shrinks. Keep the forecast origin fixed at the candidate onset and score a fixed post-onset window. Do not use rolling one-step errors.
  - The baselines this must beat: moving-window variance, and a GLM/HRF-regressor t-statistic per channel.
- **Hypothesis forecasts with known-future stimulus indicators, scored by pinball loss/CRPS:**
  - Construct 5 finger hypotheses plus rest. Each is a known-future covariate set: separate indicator rows per finger, or one row for "this candidate's finger."
  - Pick the hypothesis with the lowest pinball loss over the post-onset window. This is a likelihood-ratio classifier, with pinball/CRPS as a proper scoring-rule proxy for log-likelihood.
  - For this to work, the model must learn *from the in-context history* that finger-k indicators precede channel-specific HbO increases.
  - With only 3 examples per finger in a 5,700-sample context, and every indicator row being 0 almost all the time, it is doubtful whether a zero-shot model will extract finger-specific spatial maps.
  - A "tap vs no-tap" single indicator is a much more realistic in-context target.
  - The indicators' effect must also be causal and lagged (HRF delay ~1–2 s onset, ~5–7 s peak). Passing HRF-convolved regressors instead of raw boxcars hands the model a linear template, likely easing ICL. That is an inference, untested.
- **Calibration of hypothesis scores.** Pinball-loss differences between hypotheses will be small relative to background noise. Normalize per channel, aggregate over the channels expected to respond, and calibrate scores, for example via logistic regression on the 15 calibration trials using leave-one-trial-out. This turns forecast scoring into features for a tiny classifier rather than a raw argmin.
- **Cheap check of covariate use.** Compare forecasts with the true indicator vs a shuffled or zeroed indicator on calibration data. If the pinball loss does not drop, the model is not using the covariate, and the hypothesis classifier cannot work.

### Gaps
- No paper was found that uses conditional TSFM forecasts under alternative known-future covariate hypotheses as a classifier, a likelihood-ratio TSFM classifier. Closest analogues are generative-classifier ideas in other fields; none were sourced here.
- No quantitative evaluation was found of Timestral's or Chronos-2's ability to learn covariate effects in context from very sparse event indicators.

---

## Q6. Practical: latency, sampling rate, patch size vs ~10 Hz and the 5–7 s hemodynamic peak

### Takeaway
All candidates are fast enough for 10 Hz live use on CPU. Timestral's vendor-reported figures are 17–113 ms per forecast for about a 2k-step context on 8 CPU threads; MantisV2 has 2–4M parameters. The constraint is temporal granularity. A patch of 32 at 10.17 Hz is **3.15 s**, so a 5–7 s HRF peak spans only about 1.6–2.2 patches, and the patch grid sets when new information enters the model.

### Cited Findings
- **Timestral CPU latency:** 17 ms (5M) to 113 ms (209M) per one-day-ahead forecast from three weeks of 15-minute history, about 2,016 steps of context, on 8 threads. The 28M model is about 3.6x faster than the 209M — [Mistral blog](https://mistral.ai/news/timestral/)
- **Timestral input mechanics.** Patch size is 32 steps, embedded from values plus missing-value indicators. Context is up to 1,024 patches, and the horizon is up to 32 patches per pass — [HF card](https://huggingface.co/mistralai/Timestral-209M). NaN and `observation_mask` mark missing values — [GitHub](https://github.com/mistralai/timestral)
- **Chronos-2:** context 8,192, horizon 1,024, over 300 forecasts/s on an A10G — [HF chronos-2](https://huggingface.co/amazon/chronos-2)
- **MOMENT** single-thread CPU median: 82 ms (Small) to 1,354 ms (Large) — [arXiv 2610.30950](https://arxiv.org/html/2610.30950)
- **MantisV2:** 2.2–4.2M parameters. Input is resized to 512 by default (a multiple of 32), and self-ensembling uses lengths 128–1024 — [arXiv 2602.17868](https://arxiv.org/html/2602.17868v1)
- **TimesFM 2.5:** about 16k context, horizon up to about 1k — [TSFM.ai](https://tsfm.ai/models/google/timesfm-2.5-200m-pytorch)

### Inferences (calculations from the cited specs)
- **Sizes at 10.17 Hz:**
  - One patch = 32 / 10.17 = 3.15 s.
  - The full run of ~5,700 samples is ~178 patches, about 0.5% of Timestral's 32,768-step capacity.
  - With 40 variates, the effective token grid is about 178 x 40 = 7,120 tokens, split into time attention per variate and variate attention per time step.
  - Expect a full-run forecast to take tens to low hundreds of ms on CPU for the 28M/123M models, and less on GPU. This is extrapolated from the vendor figure; the variate count will raise cost roughly linearly with V for time attention. Measure it.
- **HRF:**
  - The hemodynamic response (onset ~1–2 s, peak ~5–7 s, return ~12–15 s) covers about 50–70 samples to peak and ~150 samples overall, about 2 patches to peak and ~5 patches total.
  - A decision at the HRF peak (~6 s post-onset) needs at most ~2 patches of post-onset data. That is compatible with live use, but the model sees only ~2 coarse tokens of evoked response per variate.
- **Live inference within a patch:**
  - Patching is aligned to the end of the context or to padding. For true sample-by-sample live use, either recompute every sample with left-padding (NaN) so the most recent sample closes a patch, or accept updates only every 32 samples (3.15 s). Check patch alignment in the repo.
  - Recomputing at 10 Hz with the 28M model on a GPU, or the 5M model on CPU, appears feasible from the vendor latencies, but this has not been measured.
- **Optional downsampling:**
  - Downsampling to ~2–5 Hz (anti-aliased low-pass first, which also removes cardiac ~1 Hz) changes the patch duration to 6–16 s. That is worse for temporal resolution but closer to the "smooth seasonal series" regime TSFMs train on.
  - Low-passing before the TSFM is likely beneficial in any case, because cardiac pulsation at ~1 Hz is about 10 samples per cycle and is pure nuisance for this task.
- **Normalization.** TSFMs apply internal per-series scaling (instance normalization). Absolute HbO/HbR amplitude differences between channels are lost unless supplied otherwise. For deviation scoring, compute residuals in the model's normalized space or rescale consistently.
- **MOMENT's fixed 512-sample window** is 50 s at 10.17 Hz. That suits "last 50 s" embedding windows, but a single 15–20 s trial must be padded or resampled. Mantis resizes to 512 by interpolation, which temporally stretches short trials, a known benign effect in their protocol.

### Gaps
- No independent latency benchmark for Timestral with V=40 variates and covariates was found. Vendor figures are univariate-style and unverified.
- Whether Timestral right-aligns patches to the forecast origin, and how partial patches are handled, is not documented on the card. Read `timestral` source code to confirm.
- No source discusses TSFM behaviour specifically at ~10 Hz physiological sampling vs their typical training frequencies.
