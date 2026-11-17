# Processing methods

This document defines the pipeline and adopted numerical methods. The
[specification's causality rules](specification.md#causality-and-recomputation-rules) apply
throughout; rule numbers below refer there. Dataset measurements, export provenance and
comparison results live in the [development evidence](../development/turbosatori/replication.md).

## Processing

A pipeline runs a preset's enabled stages in order. A preset is one ordered list of stages:
optical density converts raw intensities to OD, Beer–Lambert converts OD to Hb, and every other
stage sits where its kind allows. The pipeline exposes four taps, each with its channels and unit:

| Tap | What | Channels | Unit (`REFERENCE`; `TS_INSPIRED`) |
|---|---|---|---|
| `raw` | the input, untouched | the source's | `a.u.` |
| `od` | what enters Beer–Lambert | the wavelength channels, in input order | `OD`; `OD (log10)` |
| `hb` | Beer–Lambert's output | every pair's `hbo`, then `hbr`, then `hbt` (`S1_D1 hbo`, …) | `µM`; `a.u. (×200)` |
| `filtered` | the last stage's output; `hb` without later stages | as `hb` | as `hb` |

- **Stage interface:** a stage is built knowing its input, so `output_channels` and `output_unit`
  are attributes; `process(times, values) -> values` keeps its state between chunks.
- **Kinds and methods** (`processing/registry.py`, `STAGES`): a `StageKind` has a label, the
  domains it takes (`raw`, `od`, `hb`) and what it converts to. Optical density takes `raw` and
  gives `od`; Beer–Lambert takes `od` and gives `hb`; the filter kinds take any domain, the common
  average `od` and `hb`, and CBSI `hb`. Each kind
  has methods; a `Method` (`processing/base.py`) holds its params dataclass, its factory (None for
  a placeholder), its status, its source, its assumed parts and, for linear filters, its frequency
  response `gain(params, context, freqs)`.

  | Kind | Methods |
  |---|---|
  | `optical_density` | `standard`, `ts_implementation` |
  | `beer_lambert` | `standard`, `ts_implementation` |
  | `butterworth` | `standard` (band-pass), `ts_implementation`, `dspfilters` (DSPFilters ports) |
  | `moving_average` | `standard` (TS's moving average) |
  | `exponential_moving_average` | `standard` (TS's EMA) |
  | `linear_detrend` | `standard` (TS's structure, exact least squares) |
  | `common_average` | `standard` (the median per measure) |
  | `cbsi` | `standard` (Cui, Bray & Reiss 2010, α from the samples so far) |

  - **Statuses:** `standard` (our textbook definition), `placeholder` (not written yet; it can't
    be built), `unverified` (written from [method rules](methods.md#method-rules), no reference export compared yet),
    `verified` (equals a reference export, here TS's, in a `data` test).
  - **Parameters:** a frozen dataclass per method, mirroring the source's settings. Each field
    has `param(label, unit, choices, help)` metadata, and its type gives its kind (number, whole,
    boolean, choice, per wavelength), so the Pipeline tab edits every method the same way
    (`processing/params.py`).
  - The per-sample methods (`optical_density_ts_implementation.py`,
    `beer_lambert_ts_implementation.py`, `butterworth_dspfilters.py`, `moving_average.py`,
    `exponential_moving_average.py`, `linear_detrend.py`) import only `processing.base`,
    `processing.params` and `processing.per_sample` within `processing` (a test checks it), so
    they never depend on a standard method.
- **Building:** `Pipeline.build(preset, context)`. The context holds the raw channels, the rate, the
  montage, the baseline window, the participant's age and the processing sample rate. The stages up
  to Beer–Lambert end at `od`, Beer–Lambert is `hb`, the rest end at `filtered`. To recompute (rule
  5), build a new pipeline and push the raw history in one call; `push` rejects times that don't
  increase.
- **Unavailable taps:** data a stage can't handle makes its tap and every later one unavailable,
  with a reason the UI shows: no positions (raw and OD only), an unknown wavelength, a pair
  missing a wavelength or a position, a band edge above the Nyquist frequency.
- **Placeholders:** a preset with an enabled placeholder method can't be built
  (`NotImplementedError`); `Preset.unimplemented()` lists those stages for the model check.
- **Optical density (standard):** `-ln(I / I0)`, `I0` the mean intensity over the session's
  baseline window.
  - Without a baseline window, OD and every later tap stay NaN.
  - A ratio `I / I0` that isn't finite and > 0 gives NaN; a channel whose `I0` isn't finite and > 0
    is NaN throughout.
  - A window that holds no samples gives NaN throughout and logs a warning.
- **Beer–Lambert (standard):**
  - OD uses the natural log; the extinction coefficients (cm⁻¹/M, decadic) are multiplied by ln 10.
  - Wavelengths are paired per source–detector pair by channel name.
  - Distances come from the montage, in mm, converted to cm in one place.
  - `ΔHb = E⁻¹ · OD / (d · DPF)`, output in µM, with the pseudo-inverse for more than two
    wavelengths. HbT = HbO + HbR.
  - Prahl's table, stored for the wavelengths we meet (760 nm: HbO 1486.5865, HbR 3843.707;
    850 nm: HbO 2526.391, HbR 1798.643). An unknown wavelength makes Hb unavailable, naming it.
  - MNE's default table isn't Prahl's (760 nm: 586, 1548.52; 850 nm: 1058, 691.32), so our Hb
    differs from MNE's defaults by design. The [matched-coefficient comparison](../development/experiments/reference-run.md#beerlambert-oracle)
    records the numerical agreement and MNE's rounding.
- **Butterworth (standard):** a band-pass, `scipy` SOS, causal (rule 3).
- **Common average (standard):** each channel minus the median, at the same sample, of the finite
  channels of its measure (`hbo`, `hbr`, `hbt`, or a wavelength in OD), which removes a signal
  every pair shares, such as systemic physiology. The median is a robust mean, so a few bad
  channels can't pull the reference far. A measure with no finite channel at a sample gives NaN
  there. It has no state.
- **CBSI (standard):** correlation-based signal improvement (Cui, Bray & Reiss 2010). Per pair,
  with `x` its HbO and `y` its HbR, `x₀ = (x − α·y) / 2`, `y₀ = −x₀ / α` and HbT `x₀ + y₀`, with
  `α = SD(x) / SD(y)` (ddof 0). A response moves HbO and HbR apart and noise moves them together,
  so CBSI keeps the first and removes the second.
  - Cui et al. took the SDs over the whole recording. Here they are over the pair's samples from
    the baseline's end up to and including the current one, from running sums in one `cumsum`, so
    the output is causal and the chunking never changes it. Hb exists only from the baseline's
    end, so α can't be frozen earlier.
  - Rows before the baseline's end pass unchanged and aren't counted. A row where a pair's HbO or
    HbR isn't finite gives NaN for the pair and isn't counted. α needs two counted samples and a
    spread in both; until then the pair is NaN.
  - Every pair needs `hbo` and `hbr`, or the stage is unavailable.
- **TS's methods:** the rules are in [method rules](methods.md#method-rules). Optical density's, Beer–Lambert's and
  Butterworth's `ts_implementation`, the moving average and the EMA (TS's) match TS's exports
  (`data` tests); `TS_INSPIRED` is built from them. Butterworth's `dspfilters` shares the
  low-pass and high-pass (checked against the same exports) but its band-pass has no export, and
  the linear detrend is checked by unit tests only: both are `unverified`.
- **Presets:**
  - `REFERENCE`: standard optical density; standard Beer–Lambert with Prahl and DPF 6 at both
    wavelengths; standard Butterworth band-pass 0.01–0.2 Hz, SOS order 2
    (`butter(2, [0.01, 0.2], "bandpass")`).
  - `TS_INSPIRED`: TS 2.2's default preprocessing: optical density's and Beer–Lambert's
    `ts_implementation` (scale 200, distances from the positions, the age required), the moving average (low-pass
    order 2 at 0.4 Hz, high-pass order 2 at 0.03 Hz).
  - `SWEEP` ("Sweep preset"): `REFERENCE` with the band-pass at 0.02–0.2 Hz, SOS order 2: the
    signal the [RQ4 sweep](../../reports/experiments/rq4-sweep-finger-tapping.md) chose on
    finger-tapping-2025's development runs. On its test runs that choice scored the same as the
    default.
- **Preset editing** (`processing/preset_editing.py`, for the Pipeline tab): pure functions from a
  preset to a changed one (insert, remove, move, enable, method, parameter; the kinds that may be
  inserted at a position). A change that breaks the chain raises `ValueError`; a new method keeps
  the stage's parameters when it has the same params type.
- **Frequency responses** (`processing/frequency_response.py`): `stage_gains(preset, context,
  freqs)` gives each enabled filter stage's complex response from its method's `gain`, at the
  frequencies of the source's rate; `chain_gain` multiplies them. Optical density and
  Beer–Lambert act on each sample alone and aren't listed. The common average and CBSI combine
  channels at each sample and filter nothing in time, so their response is 1 and their delay 0. A
  stage without a response (the linear
  detrend changes with every sample; a placeholder; a band above Nyquist) says why, and the chain
  leaves it out.
- **Group delays** (same module): `stage_delays(preset, context, freqs)` gives each filter stage's
  `−dφ/dω` in s of the input, from the phase difference of its gain at `f · (1 ± 10⁻⁴)`, so no
  unwrapping is needed. At a zero of the gain the phase jumps, so the delay is undefined (NaN).
  `preset_delays(preset, context)` summarises each stage and the chain (the sum, since phases add)
  at 0.1 Hz, and as the lowest and highest over 100 log-spaced frequencies in the haemodynamic band,
  0.01–0.2 Hz. A stage without a response has an unknown delay, not a delay of 0, so the chain's is
  unknown too; `known_stages` gives the sum of the others.
- Adding a method is its `Method` and an entry in its kind's methods; adding a kind is an entry in
  `STAGES`. Presets, the pipeline and the Pipeline tab need no change.

## Quality

- **Metrics,** per pair, from the raw intensities of one window: the baseline window for the
  flags, the last 60 s (`newest − 60 < t ≤ newest`) for "now".
  - **CV** per wavelength: `100 · SD / mean` of the raw intensity, SD at ddof 0.
  - **SCI:** each wavelength's window OD, `−ln(I / mean of I over the window)`, band-passed with
    `butter(2, [0.5, 1.5], "bandpass", output="sos")` through `sosfiltfilt` (zero phase, default
    padding); the Pearson correlation between the two wavelengths. With more than two
    wavelengths, the lowest correlation over all wavelength pairs.
  - **Cardiac share** per wavelength: a Welch spectrum of the window OD (Hann segments of the
    shortest power of two covering 16 s, at most the window; half overlap; constant detrend);
    `100 ·` the power in 0.7–1.5 Hz ÷ the power above 0 Hz. Shown only; flags don't use it.
  - Zero phase is still causal here: a metric is a statistic of a completed window, so it never
    uses a sample after the window's end. Quality therefore uses neither the pipeline's OD (NaN
    inside the baseline) nor its causal filters, and the view preset doesn't change it.
- **Flags,** from the baseline: **bad** if SCI < 0.6 or max CV > 15 %, or either is NaN; **check**
  if SCI < 0.8 or max CV > 7.5 %; else **good**. Thresholds are a setting (`QualityThresholds`).
- **NaN and short windows:**
  - A channel with a non-finite or non-positive intensity in the window gives NaN metrics, and so
    does a flat channel (its SCI and cardiac share are 0/0). Other pairs are unaffected.
  - A window with fewer than 16 samples gives NaN everywhere (`sosfiltfilt` pads 15 samples). A
    baseline that short flags every pair bad and logs a warning.
- **Freezing:** flags are computed at the first sample with `t ≥` the baseline end (the moment OD
  gets its reference) and frozen for the session, so a model sees the same channels throughout.
  Without a baseline window they stay pending. There is no reset: to recompute, the session builds
  a new `QualityTracker` and pushes the raw history once; only a new baseline window does that, and
  a view-preset change keeps it. "Now" is shown, never used.
- **Unavailable:** no wavelength channels; one wavelength; a pair missing a wavelength, or a
  duplicate channel; a sample rate ≤ 3 Hz (the 1.5 Hz band edge). The tracker raises
  `StageUnavailable` with the reason.

Baseline regression measurements are in the [reference report](../development/experiments/reference-run.md#quality-regression).

## Response

**Event averages** (`core/epochs.py`, computed by the Response view, M12.1):

- A condition is a marker value with the task role, or an unmapped value once seen
  (`core.events.conditions`); its trials start at its markers.
- A trial's window runs from `onset − pre` for `round(full · sfreq)` samples, starting at the
  sample nearest `onset − pre` (defaults 10 and 30 s, TS's). Each trial minus its mean over its
  pre-onset samples, per column.
- A trial counts once its window is covered without NaN; one whose window starts in the baseline
  (Hb is NaN there) or before the first sample never counts. The newest uncovered trial is the
  live trial, once its pre-onset samples are in.
- ROI: per trial, the mean of the ROI pairs' columns per species; then the mean over trials with
  the SD (ddof 1) or SE (SD / √n), shown from 3 trials on.

**GLM** (`analysis/response/`, M12.3; status unverified, compared in M12.4:
[TS replication](../development/turbosatori/replication.md#response-m12)):

- **Signal:** the view preset's filtered Hb tap, else Hb; each channel uses its rows with a value,
  so the fit starts at the baseline's end, as TS's does.
- **Design:** per condition with a block so far, its boxcar (the block rule) convolved causally
  with a two-gamma HRF (response mode 5 s, undershoot mode 15 s at 1/6, dispersion 1, 30 s,
  scaled to sum to 1, so a long block plateaus at 1). Then a constant, a linear trend and the
  high-pass set: sine/cosine pairs of 1 … ⌊cutoff · expected run length⌋ cycles over the expected
  run length (defaults 0.006 Hz and 600 s: 3 pairs). Time runs from the first sample, so columns
  never change as data arrive.
- **Fit:** OLS; with serial correlation, an AR model of each channel's residuals by Burg's method
  with the order minimising `n · ln σ² + p · ln n`, up to 10 s of samples (at most n / 4); data
  and design prewhitened (the first p rows dropped) and refitted. A channel needs 10 rows more than
  columns and a full-rank design; otherwise its values are NaN.
- **Statistics:** covariance `σ² (XᵀX)⁻¹` with `σ²` the residual variance over `n − k` (n after
  whitening), from the design's QR (`R⁻¹ R⁻ᵀ`) rather than inverting `XᵀX`: early in a run the
  high-pass columns are nearly collinear, and the inverse then gave negative variances; a contrast page's t is `cᵀβ / √(cᵀ C c)`, p two-sided from Student's t. Its effect
  is the mean of its conditions' signed betas. Without pages, one page has every condition at +1.
- **Live:** a refit on all data so far after `refit_seconds` (5 s) of new data, at once after a
  recompute, a marker or a marker-map change, or a model setting change, on one worker thread;
  the newest request wins. After a fit the worker rests twice as long as it took, so at most a
  third of the time goes to fitting when fits are slower than the data (a long run, a fast
  replay). A contrast change re-evaluates the latest fit without refitting.

**Map statistics** (`app/views/response/statistics.py`, M12.5), one value per pair and measure:

- **Beta, t-Test:** the contrast page's effect and t from the latest fit. **Conjunction** (t only)
  takes per channel the minimum t over the pages, with that page's p; how TS treats negative t
  in a conjunction is open ([TS replication](../development/turbosatori/replication.md#response-m12)).
- **Ch.-Corr.:** Pearson's r of each channel with the mean of the ROI pairs' channels of its
  measure (NaN rows skipped per channel). **Anti-Corr.:** r of a pair's HbO with its HbR, shown
  in every measure. Both use the samples up to the last whole second.
- **Threshold:** a value is coloured when `|value| ≥ min`; the colour runs from the low to the
  high end of its side (positive warm, negative cool) and saturates at `max`.
- **Correction** (t only), over the N channels of the measure with a p: p < α; Bonferroni
  `p ≤ α / N`; FDR (Benjamini–Hochberg) `p ≤ p₍ₖ₎` for the largest k with `p₍ₖ₎ ≤ k / N · q`.
  The passing channels' smallest |t| is the minimum shown; when none passes, nothing is coloured.


These are the adopted Turbo-Satori 2.2.2 compatibility rules. Their source, validation
scope and unresolved questions are recorded in the
[replication report](../development/turbosatori/replication.md).

**Which methods are TS's.** Optical density's, Beer–Lambert's and Butterworth's
`ts_implementation` follow TS where our `standard` method differs. The moving average, the EMA and
the linear detrend have no other version: their `standard` methods are TS's algorithms, the same
as TS's, under their plain names (the linear detrend with the fit corrected, see below).
Butterworth's `dspfilters` is TS's Butterworth with DSPFilters' full band-pass instead of TS's.
The later DSPFilters families (RBJ, Chebyshev, Elliptic, Bessel, Legendre) get a `dspfilters`
method, and a `ts_implementation` one only where TS's form differs from DSPFilters.

**How TS processes:**

- One new sample at a time, all channels; history is never filtered again.
- Sample 0 is the first one after a run reset; the per-sample methods number the pushed samples
  the same way.
- The input is the raw intensity. TS's raw-wavelength preprocessing (linear detrend, moving
  average) changes only the raw display, never what Beer–Lambert reads (code reading,
  corroborated by the `none-with-raw` [export check](../development/turbosatori/replication.md#export-experiments) for processed Hb).
- No handling of saturated or missing samples.
- **Sample rate:** TS uses its saved "SamplingRate" setting as a float32, not the file's rate.
  The per-sample methods take it from the session setting `processing_sample_rate_hz`.
  The [rate investigation](../development/turbosatori/replication.md#sample-rate-and-baseline-evidence)
  records the exact export value and its sensitivity.
- **Baseline:** samples `[trunc(start · rate), qRound(end · rate))`; for the original Sport2
  exports' rate and 0–20 s window, that is 0–202. Sample 203 is the first TS processes,
  and every output before it is 0 (deliberate, so the
  per-sample methods output 0, not NaN; causality rule 4). The sample that completes the baseline is
  still 0.

**Optical density:** `v = max(I + DBL_EPSILON, 1e-6)`; `I0 = Σ v / max(end − begin, 1)` over the
baseline's samples; `ΔA = −log10(v / I0)`.

**Beer–Lambert:**

- Gratzer's table, Prahl's compilation (https://omlc.org/spectra/hemoglobin/summary.html), which
  TS holds in 1 nm steps. We store the 2 nm table verbatim (`processing/gratzer.tsv`); an odd
  wavelength is the mean of its neighbours (assumed; TS's 455 nm HbO, 51524, equals it). A
  wavelength is looked up as a whole number of nm.
- Per pair: `M[λ, species] = ((ε' / 10) · DPF(λ)) · L` with `ε' = (ε · 2.303) / 1000`; the
  operator is the SVD pseudo-inverse of `M` without a threshold.
- `DPF(λ) = (((A^0.8493 · 0.05624 + 223.3) − λ³ · 5.723e−7) + λ · λ · 0.001245) − λ · 0.9025`, `A`
  the participant's age in whole years. Without an age the stage is unavailable and says so; TS
  maps an unset age to 0, and an effective age supplied by TS's file loader may differ (see
  [age-loading evidence](../development/turbosatori/replication.md#export-experiments)).
- `L = float32(3-D distance in mm) / 10`, as TS plays back a file with positions. TS's live
  fixed 3.0 cm for every pair isn't offered: without positions the stage is unavailable.
- `[vA, vB] = pinv(M) · ΔA`; the outputs are `s · vA`, `s · vB` and `s · (vA + vB)`, `s` the
  "Scale factor" (float32, default 200), applied before the filters.

**Filter bank:** after the baseline, per sample, in a fixed order: Hb linear detrend, moving
average, EMA, Butterworth, then RBJ biquad, Chebyshev I, Chebyshev II, Elliptic, Bessel and
Legendre. Each family has low-pass and high-pass parts (Butterworth also band-pass), each on or
off with its own order and cutoff, and several families can be on. A family reads the previous
family's output. The [filter-order check](../development/turbosatori/replication.md#method-comparisons)
records the `ma_bw` comparison. HbO, HbR and HbT are separate series. TS's filtered exports hold display values
before sample 203; we don't reproduce those.

**Moving average:**

- Window length per part: `x = float32(fc) / float32(rate)`; `N = 1` if `x > 0.49`, else
  `N = trunc(sqrt(double(float32(x · x)) + 0.196196) / x + 0.5)`: 150 points at 0.03 Hz and 11 at
  0.4 Hz at TS's rate.
- A part is `order` causal boxcars of `N` points in series (sum / N), with zero history.
- `lp` is the low-pass boxcars of the input `x`; `m` the high-pass boxcars, also of `x`. The
  output is `(base + 10) − (m + 10)` with `base = lp` (or `x` without the low-pass); with the
  low-pass only, it is `lp`.

**EMA:** `α = T / (1 / ((fc + fc) · π) + T)` with `T = 1 / rate` and `fc` the float32 cutoff,
clamped to [0, 1]. Each stage starts with `state = x` at its first sample after the baseline,
then `state = (1 − α) · state + α · x`; `order` stages in series. Wired as the moving average,
with offsets 100: `(base + 100) − (m + 100)`.

**Butterworth:** a port of DSPFilters by Vinnie Falco (MIT,
https://github.com/vinniefalco/DSPFilters): analog poles `π/2 + (2i + 1)π / (2N)`, prewarped with
`tan(π fc)`; `setLayout` normalises the gain on stage 0; Direct Form II sections
`w = (x − a1·v1) − a2·v2`, `y = (b1·v1 + b0·w) + b2·v2`, with no anti-denormal term. Frequencies
are `cutoff / rate` in double; the parts run in series, low-pass, then high-pass, then band-pass.
- **An odd-order high-pass is sign-inverted.** DSPFilters' `setOnePole` writes the one-pole
  section's numerator as `−zero + z⁻¹`, so the high-pass zero at +1 gives `−(1 − z⁻¹)`, and the
  gain normalisation fixes only the magnitude. No export has an odd-order high-pass; the user
  chose to port it as is (2026-10-30), listed as assumed in both methods.
- **TS's band-pass is a bug.** Section 0 is the first pole pair with low-pass zeros, `b = k · (1, 2,
  1)`, `k` from the correct two-section cascade (9.533041 × 10⁻⁸ for `bw-bp`); section 1 writes its
  pole pair into the numerator too (`b = a`), so it cancels itself. Our `ts_implementation` leaves
  that section out: the output is the same up to rounding, whatever its values. The
  [band-pass comparison](../development/turbosatori/replication.md#method-comparisons) records
  the numerical tolerance and its cause. For an order other than 2 the second section of each pole pair is left out the same
  way, and an odd order's last section is DSPFilters' (assumed). The user wants both: method
  `ts_implementation` is TS's form, `dspfilters` DSPFilters' full band-pass.
- A cutoff or band-pass centre at or above half the processing rate makes the stage unavailable.

**Hb linear detrend** (TS's "Enable linear detrending for HbO/Hb data"): one fit per
channel and series, first in the bank; `x` is the sample number from the run's start, `y` the
current value; the fit is fed, then `y − line(x)` is output for the current sample only; the first
output is 0. TS's own fit is a float32 online update that isn't least squares, and the quoted
update doesn't reproduce `dt` or `dt-ma`. By the user's bug decision ours is the exact causal
least-squares fit, with TS's structure (listed as assumed): running sums of `x`, `y`, `x²` and
`x · y` per column, with `x` counted from the first sample after the baseline. It is
`unverified`, checked by unit tests only.
