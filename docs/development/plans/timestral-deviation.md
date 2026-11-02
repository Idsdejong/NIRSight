# Timestral deviation forecasting for early tap detection

* **Author:** Claude, with the project owner
* **Status:** Proposed; side experiment, not started. It starts only after the go/no-go test in
  phase 0.
* **Date:** 2026-11-02
* **Companion:** [MtReNIRS plan](mtrenirs-classifier.md), the main approach. Its section
  [Data, tasks and evaluation](mtrenirs-classifier.md#data-tasks-and-evaluation-shared) defines
  the datasets, channel mapping, tasks, shortcuts, protocol and baselines used here.

## Overview

Timestral is Mistral's causal forecasting foundation model. Here it forecasts the fNIRS signal
from each trial onset onward, and classification compares the observed signal with those
forecasts:

* **Counterfactual "no-tap" forecast.** At onset, predict how the signal would continue without
  tapping. Then measure how far the observed signal departs from that prediction, in units of the
  forecast's uncertainty.
* **Hypothesis forecasts.** At onset, forecast once per hypothesis (rest, T, I, M, R, S), each with
  a different known-future stimulus indicator. Score the observed samples against each forecast
  with pinball loss and turn the losses into a posterior.

The appeal is earliness:
* The forecast is issued once at onset and scored sample by sample, so a decision exists at every
  t.
* The context contains the previous trial, so its leftover response is predicted rather than
  mistaken for a new one.

The target is rest vs tap (task 1) at t ≈ 2–4 s. Finger tasks follow only if phase 0 shows that
the model responds to finger-specific indicators.

## Why this is a side experiment

* **No evidence on physiology.** Timestral has none on physiological or classification data.
  Forecast-error anomaly detection with time-series foundation models has scored no better than
  simple moving-variance baselines (ICLR 2026).
* **Forecasters adapt into events.** Once an event enters the context, the forecaster
  extrapolates it, so the forecast error rises mainly at the event's start and end.
* **Channel positions and amplitudes are lost.** Variate attention does not know channel
  positions, and per-series scaling removes amplitude differences between channels. Telling
  fingers apart depends on exactly that spatial pattern.
* **No open fine-tuning.** The repository is inference-only. Fine-tuning is offered only
  through the commercial Mistral Forge service, so it needs our own loop around undocumented
  internals.
* **A cheaper equivalent exists.** A causal Kalman-filter GLM with an HRF regressor for each past
  onset tests the same innovation idea, and it must be compared directly.

## Decisions

| Question | Decision |
|---|---|
| Data, tasks, split, evaluation | As in the [MtReNIRS plan](mtrenirs-classifier.md#data-tasks-and-evaluation-shared). |
| Scope | Task 1 first. Tasks 2–4 only if phase 0 shows that the model responds to finger indicators. |
| Model sizes | Start with Timestral-5M and -28M, for fast iteration and fine-tuning. Run 209M only zero-shot. |
| Forecast origin | Fixed at each trial onset; the error is scored over a fixed post-onset window, never as rolling one-step errors. |
| Test-time covariates | Earlier test trials enter the context as a finger-agnostic "tap" indicator. Their finger labels are unknown live, so the finger rows stay 0 (or carry the decoder's own past predictions, as an ablation). |
| Combination | If it helps, its scores join the MtReNIRS or LDA features. It does not replace them. |

## The Timestral model

Verified against the release on 2026-11-02:

* **Release.** Released on 15 Oct 2026 in four sizes: `mistralai/Timestral-5M`, `-28M`, `-123M`
  and `-209M`. Weights are Modified MIT; code is Apache-2.0.
  * Install: `pip install git+https://github.com/mistralai/timestral.git` (Python ≥ 3.10,
    torch ≥ 2.4).
* **Architecture.**
  * A causal patch transformer with patch size 32, with time attention and variate attention.
    The 209M model has 24 layers and width 768.
  * Context up to 32,768 steps, and up to 1,024 forecast steps per pass. A whole Sport 2 run
    (about 5,700 samples) fits in the context.
  * 21 quantile outputs (0.01, 0.05, 0.1, …, 0.9, 0.95, 0.99).
* **Covariates.**
  * Past, known-future and categorical covariates; information flows from covariates to targets
    only.
  * Rows that contain only 0 and 1 are treated as indicators.
  * NaN marks missing values.
* **API.** `TimestralForecaster.from_pretrained(...).forecast(context, prediction_length=H,
  past_covariates=..., known_covariates=..., observation_mask=...)`. It returns `.quantiles`
  with shape (B, V, H, 21), `.median`, and `.quantile(q)`.
* **Limits.**
  * No documented embeddings or hidden states, and no tech report yet.
  * The fine-tunes listed on Hugging Face are format conversions and test checkpoints.
  * Training data are mostly synthetic. Vendor CPU latency is 17–113 ms per forecast, measured
    at about 2,000 steps of context, not with 40 variates.
* **Timescale.** At 10.17 Hz one patch spans 3.15 s, so the 5–7 s haemodynamic peak covers about
  two patches. Scoring works sample by sample, so the patch length does not quantise decision
  time.

## Technical plan

### Inputs

* **Targets.** 40 variates: the 20 channels × HbO/HbR, preprocessed causally as in the MtReNIRS
  plan, at the native 10.17 Hz. Low-pass the signal below about 1 Hz to remove the cardiac
  component.
* **Known covariates.** Six 0/1 rows:
  * `tap`: any finger.
  * `T`, `I`, `M`, `R`, `S`: per finger.
* **Values in the rows.**
  * Calibration trials carry their true finger.
  * Earlier test trials carry only `tap`.
  * The future part of each row encodes the hypothesis under test.

### Phase 0: go/no-go test without training

Run on blocks 1–3 of each subject, with the 5M, 28M and 209M models.

1. **Covariate sensitivity.** At each calibration onset, forecast with:
   * the true indicator,
   * a shuffled indicator (a wrong finger, or tap where rest is true), and
   * all indicators set to zero.

   Compare the pinball loss over 0–10 s.
   * If the true indicator does not lower the loss reliably, the model ignores the covariate.
     Hypothesis scoring cannot work, so stop or go straight to phase 1.
2. **Uncertainty band.** Measure the q90−q10 band of the no-tap forecast at t = 2–6 s, and compare
   it with the typical evoked response on the C3 channels. A band much wider than the response
   means the deviation score cannot detect taps early.
3. **Alignment.** The residuals averaged over onsets should show the haemodynamic response
   peaking at 5–7 s. This doubles as a check of the rebuilt onsets.

### Phase 1: fine-tune with our own loop

This phase starts only if phase 0 shows some covariate sensitivity, or if the no-tap band is
tight.

* **1a. Inspect the code.** Find the `torch.nn.Module` behind `forecast()`, check that the
  quantile outputs are differentiable, and check how patches are aligned. Keep these notes in this
  document.
* **1b. Stage A, population forecasting.**
  * Data: Scout's 20 matched channels upsampled to 10.17 Hz, the non-target Sport 2 subjects, and
    public tapping data with events.
  * Loss: pinball loss over all 21 quantiles, on horizons that start at trial onsets.
  * Training: LoRA on the attention layers, or full fine-tuning for 5M.
  * Finger slots: in each episode, randomly reassign which finger maps to which indicator row. The
    model must then learn a finger's response from earlier examples in the context, which is what
    a new subject requires.
  * Scout's fixed order makes finger and predecessor collinear. Weight Sport 2 episodes higher for
    the finger rows.
* **1c. Stage B, per subject.**
  * LoRA on the subject's blocks 1–3, with the true finger indicators as covariates. Calibration
    labels are known, so they may be used.
  * Same loss. Early stopping uses leave-one-block-out within blocks 1–3.

### Phase 2: classification

* **No-tap deviation score.** For each variate, divide the residual by the q90−q10 band, then sum
  over 0..t with weights that favour the C3 channels. A threshold tuned on blocks 1–3 gives a
  rest-vs-tap decision at each t.
* **Hypothesis posterior.** Use the six hypothesis forecasts. The temperature `tau` is fit on
  blocks 1–3. The groups map the posterior to tasks 1–4.

```python
FINGERS = 5                      # finger rows T, I, M, R, S follow the tap row
GROUPS = {                       # hypothesis 0 = rest, 1..5 = T..S
    1: [[0], [1, 2, 3, 4, 5]],
    2: [[0], [1], [2, 3, 4, 5]],
    3: [[0], [1], [2, 3], [4, 5]],
    4: [[0], [1], [2], [3], [4], [5]],
}

def hypothesis_forecasts(model, x, stim, onset, H, tap_len):
    """x: (V, T) causal HbO/HbR; stim: (6, T) rows tap, T..S, past values as in Inputs.
    Returns quantiles (6, V, H, 21) and quantile levels."""
    known = []
    for k in range(FINGERS + 1):
        fut = np.zeros((FINGERS + 1, H))
        if k:
            fut[0, :tap_len] = 1
            fut[k, :tap_len] = 1
        known.append(np.concatenate([stim[:, :onset], fut], axis=1))
    ctx = np.repeat(x[None, :, :onset], FINGERS + 1, axis=0)
    fc = model.forecast(ctx, prediction_length=H, known_covariates=np.stack(known))
    return np.asarray(fc.quantiles), np.asarray(fc.quantile_levels)

def task_posterior(qs, levels, y_obs, tau, task):
    """y_obs: (V, n) samples observed since onset."""
    n = y_obs.shape[1]
    d = y_obs[None, :, :, None] - qs[:, :, :n]
    loss = np.maximum(levels * d, (levels - 1) * d).mean(axis=(1, 2, 3))
    p = np.exp(-(loss - loss.min()) / tau)
    p /= p.sum()
    return np.array([p[g].sum() for g in GROUPS[task]])
```

* **As features.** The deviation scores and hypothesis log-posteriors at each t, appended to the
  B1 or MtReNIRS features.

### Live cost

Each onset needs one forecast per hypothesis, so six forward passes, made once. After that,
scoring is arithmetic on stored quantiles. Updating the forecast as new samples arrive is not
needed. At 5M–28M the cost is far below the 20 s trial spacing.

## Ablation ladder

Each rung uses the evaluation and keep rule of the MtReNIRS plan.

| Rung | Change | Question |
|---|---|---|
| T0 | Causal Kalman-GLM innovation test (HRF regressor per past onset) | What does the cheap equivalent achieve? |
| T1 | Zero-shot no-tap deviation, 5M / 28M / 209M | Does a generic forecaster detect taps early without training? |
| T2 | Zero-shot hypothesis posterior, task 1 | Does in-context covariate use work? |
| T3 | Stage A fine-tuning | Does population fNIRS forecasting fix T1–T2? |
| T4 | + Stage B per-subject LoRA | Does personalisation sharpen the forecasts? |
| T5 | Hypothesis posterior for tasks 2–4 | Are finger-specific responses forecastable from 3 examples? |
| T6 | Scores as extra features for B1 / MtReNIRS | Does it add anything to the main model? |
| T7 | Past test trials with predicted finger labels instead of `tap` only | Does knowing the predecessor help or reintroduce the shortcut? |

## Risks

1. **Timestral ignores the covariates.** Phase 0 tests this before any training.
2. **Predecessor leakage through the context.** The no-tap forecast predicts the predecessor's
   tail. This helps only if the forecast models that tail well. Otherwise the leftover response
   still looks like a deviation. Block 5 and the pre-onset null decide.
3. **Undocumented internals.** Hooks and LoRA rely on code that can change without notice. Pin
   the commit.
4. **Vendor claims.** Benchmarks come from Mistral's announcement, with no tech report.
5. **Overfitting in stage B.** About 3,400 calibration samples and 15 tap events can overfit
   even a 5M model. Keep LoRA rank low and stop early leave-one-block-out.

## References

* Mistral, [Timestral announcement](https://mistral.ai/news/timestral/); code at
  [mistralai/timestral](https://github.com/mistralai/timestral); model card at
  [mistralai/Timestral-209M](https://huggingface.co/mistralai/Timestral-209M).
* ICLR 2026, time-series foundation models for anomaly detection compared with simple baselines
  ([poster](https://iclr.cc/virtual/2026/poster/10010437)).
* Barker et al. 2016, real-time Kalman filtering with AR prewhitening for fNIRS
  ([Neurophotonics](https://biomedicaloptics.spiedigitallibrary.org/journals/neurophotonics/volume-3/issue-03/031410/Correction-of-motion-artifacts-and-serial-correlations-for-real-time/10.1117/1.NPh.3.3.031410.full)).
* Cui, Bray & Reiss 2010, onset detection latency in fNIRS finger tapping
  ([PLoS ONE](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0015474)).
