# Turbo-Satori replication evidence

How Turbo-Satori 2.2.2 (TS) processes, which the per-sample methods follow. Each rule comes from
TS's code, read for us by the user's local AI, or was measured on a TS export; where the two
disagreed (three times), the export won.

The accepted algorithms are in [program methods](../../program/methods.md#method-rules).
This report owns evidence and provenance, not a second algorithm specification.
Processing assumptions and deliberate deviations remain explicit in those methods.

## Export experiments

**The exports** (`data/raw/comparison-data/<name>/`, git-ignored; the `data` tests read them): TS
playing back `data/raw/Sport2FingerTapping/sub-Sub1/nirs/sub-Sub1_task-Motor_run-1_nirs.nirs` (20
pairs at 760 and 850 nm, 5734 samples, 3-D positions in mm), participant age 30, TS restarted
before each.

- Folders by what was on: `none`; `ma-lp`, `ma-hp`, `default` (moving-average low-pass and
  high-pass: `TS_INSPIRED`); `ema-lp`, `ema-hp`, `ema-lphp`; `bw-lp`, `bw-lp3` (order 3), `bw-hp`,
  `bw-lphp`, `bw-bp` (centre and bandwidth 0.001 Hz, TS's defaults); `dt`, `dt-ma`; `ma_bw`
  (moving-average high-pass and Butterworth low-pass).
- Each holds `_TSI.ntc` (Beer–Lambert's output, the same in all), `_filtered_TSI.ntc`, and the
  settings in `_filtered_TSI.txt` and `.sri`.

**Raw-wavelength options check** (2026-10-30): the user supplied `none-with-raw` with raw
linear detrend and moving average enabled. Compared with `none`, `_TSI.ntc` is byte-identical.
The filtered NTC differs only at indices 0–202, before the baseline completes; all HbO, HbR
and HbT values from index 203 onward are exactly equal, with no tolerance (5,734 samples,
20 pairs). In both exports, filtered Hb equals unfiltered Hb after baseline. Settings text,
`.sri`, GLM results, AR orders and protocol are byte-identical too. This supports the
[adopted raw-input rule](../../program/methods.md#method-rules) for processed output, but does not prove the controls took effect in the raw
display: their state is not recorded in these settings files. Filtered pre-baseline display
values are excluded. A `data` regression test checks full Hb byte equality and exact
post-baseline filtered equality.

**M10.4 published-dataset exports** (`data/raw/ts-exports/`, inspected 2026-10-30): a separate
experiment on `NIRS-FingerTappingDataset_Published2025`, not the exports above. Every copied
input matches the canonical `.nirs` by SHA-256: 1,367 samples, 48 pairs, 760/850 nm, positions
in mm, 3.90625 Hz. Baseline 0–20 s, first processed sample index 78, Hb scale 200.

- `S01R1/age-30-diagnostic` and `S01R1/default`: effective age 30, moving-average LP 0.4 Hz
  and HP 0.03 Hz, both order 2. Full `TS_INSPIRED` matches after baseline to 3.63 × 10⁻¹³.
  The age-32 sidecar added beside `default` later does not describe its existing export.
- `S03R1/age-30`, `age-34`, `age-50`: the respective effective ages, no Hb filters. Hb and
  filtered Hb are identical after baseline and match to 7.11 × 10⁻¹⁵. Controlled differences
  agree with independently computed age-dependent DPF conversion to 8.89 × 10⁻¹⁵.
- All ten NTCs were also checked with an independent two-wavelength linear solve and FIR
  reconstruction. Regression tolerance per species: `1e-8 + 1e-5 * max(abs(export))` after
  baseline, without fitted gains or time shifts. Filtered pre-baseline display values are
  excluded; our per-sample prefix remains zero. This validates Hb processing, not TS's GLM
  statistics or AR orders. Diagnostic script and report: `outputs/m10-4-export-audit/`.

**Age loading in TS 2.2.2** (user-supplied code tracing, corroborated by the controlled S03
exports; not a claim from the TS user guide): the `.nirs` loader reads the adjacent
`<stem>_description.json`, a top-level object with a string age, e.g. `{"age": "32"}`. A JSON
number is not accepted by that reader; `.inf` belongs to the legacy wavelength-file loader.
Reload the `.nirs` after editing the sidecar, then start the run; the MBLL operator uses the
loaded age at run start. The exports confirm effective ages, but do not by themselves prove
the parser, reload behavior or a universal missing-sidecar default. Use explicit workbook
ages for our published-dataset tests and batch, independently of TS's loader defaults.

## Method comparisons

These compare the implemented methods with the original Sport2 exports. The published-dataset
exports above are a separate experiment.

- **Beer–Lambert:** ours matches `_TSI.ntc` to 5.3 × 10⁻¹⁵ (values up to 9.3).
- **Moving average:** ours matches `ma-lp`, `ma-hp` and `default` to 1.2 × 10⁻¹⁴,
  3.6 × 10⁻¹³ and 3.6 × 10⁻¹³.
- **EMA:** ours matches `ema-lp` to 4.9 × 10⁻¹⁵ and `ema-hp` and `ema-lphp` to 2.8 × 10⁻¹².
- **Butterworth:** ours matches `bw-lp`, `bw-lp3`, `bw-hp` and `bw-lphp` to 2.4 × 10⁻¹⁴,
  2.1 × 10⁻¹⁴, 3.5 × 10⁻¹¹ and 5.2 × 10⁻¹¹ with either method, and `ma_bw` to 1.2 × 10⁻¹³.
- **Filter order:** `ma_bw` matches the moving-average high-pass, then the Butterworth low-pass,
  to 1.0 × 10⁻¹³ in the original filter-bank check. The later port comparison above records
  1.2 × 10⁻¹³; both measurements are retained with their original context.
- **TS band-pass:** `bw-bp` matches to 3.3 × 10⁻⁸ (values up to 0.94); poles within
  3 × 10⁻⁴ of the unit circle amplify rounding. The deliberate bug-compatible form and the
  complete DSPFilters alternative are specified in [methods](../../program/methods.md#method-rules).
- The port was checked against the DSPFilters sources (2026-10-30). It equals scipy's bilinear
  `butter` for the low-pass, the band-pass and an even-order high-pass.

## Sample rate and baseline evidence

In the original Sport2 comparison exports, TS's saved float32 "SamplingRate" is 10.172772
(10.172772407531738), where the file says 10.172526 and the `.sri` shows 10.1728. Butterworth
pins the value: each neighbouring float32 is off by 1.9 × 10⁻⁷. The per-sample methods receive
that value through `processing_sample_rate_hz`. With the 0–20 s baseline, samples 0–202 are
zero and sample 203 is first processed. This rate is specific to those exports; the published
dataset experiment above uses 3.90625 Hz and starts at sample 78.

## Export file format

**Turbo-Satori exports** (`.ntc`, read by `tools/turbosatori/ntc.py` only to compare with TS): int16
version 1, int32 sources, detectors and samples (14 bytes), then float64 values series-major:
HbO for every channel, then HbR, then HbT, each `samples` long, channels in the input's pair
order.

## Response (M12)

Evidence gathered for the [Response plan](../plans/response.md) on 2026-11-03. Nothing here is
verified against our code yet; M12.4 compares the GLM.

**TS user guide** (BrainVoyager's online TSI user guide):

- [Channel selection and analysis](https://download.brainvoyager.com/Satori/TSI/TSIUsersGuide/07_channelSelectionAnalysis.html):
  - Ch.-Corr., Anti-Corr., Beta and t-Test switch the statistic in every view that shows one.
  - Ch.-Corr. is the Pearson r of one channel with the others, or with the selected channels'
    average when "Show avg." is on.
  - Anti-Corr. is the Pearson r of HbO with Hb within each channel, the same in every column.
  - Beta shows each channel's beta for the selected contrast; with several conditions of one
    sign, the mean of their betas.
  - The threshold spin boxes set the colour coding from min to max.
  - FDR and Bonferroni apply only to the t-Test.
- [Contrasts](https://download.brainvoyager.com/Satori/TSI/TSIUsersGuide/08_Contrasts.html):
  - Each condition's square cycles +1, −1 and off. Contrasts are two-sided: positive red,
    negative blue.
  - A condition's check box shows or hides its modelled HRF and event-related average.
  - Conjunction takes "the minimum of t values of all active contrasts", over contrast pages.
  - For Beta, a "−" inverts a beta's sign before averaging.
- [The GLM](https://download.brainvoyager.com/Satori/TSI/TSIUsersGuide/12_GLM.html):
  - Conditions are modelled without a baseline predictor, and tests are two-sided by default.
  - Serial correlation: an AR model per channel, with the order chosen by BIC and parameters
    estimated by Burg's method rather than Yule–Walker; then the GLM is refitted on the whitened
    data.
- [GLM dialog](https://download.brainvoyager.com/Satori/TSI/TSIUsersGuide/11_GLMWindow.html):
  - Confounds: linear, high-pass (sine and cosine at the cutoff), heartbeat and channel
    predictors.
  - "Use fully preprocessed signal for GLM" decides what a channel confound uses.
- [Layout manager](https://download.brainvoyager.com/Satori/TSI/TSIUsersGuide/16_LayoutManager.html):
  - Statistics are drawn as connection strength and colour between sources and detectors.
  - Layouts come from NIRStar's `*_probeInfo.mat` or a `.slf` file.
  - The editor adds optodes and drags them in 2D.

**The user's TS screenshots:**

- **Channel Selection / Analysis:**
  - A table of Beta HbO, Beta Hb and Beta Total Hb per channel; Select All and Mask All.
  - HbO, Hb and Total (the guide says "Mean HbO/Hb") and a threshold of 0.20 to 0.80 for Beta.
  - FDR q, Bonferroni and P value threshold.
  - Show Channel Average and Apply Channel Mask.
  - A contrast table (Cond. 3–5 with +/−), Conjunction and "Contr." (the contrast page).
- **Event-related average:** a protocol-cycle panel and a single-condition panel with "Error
  Intervals".

**The Sport2 exports** (the 16 folders above):

- **Identical in every export:**
  - `.sri`: `ErAVGValuesType: Seconds`, `ErAVGFullWindowSize: 30`, `ErAVGPreOnsetWindow: 10`,
    `ProtocolIncludesRest: 0`.
  - `_filtered_TSI.txt`: GLM Filter off; linear confound on; high-pass confound on, with an
    expected run length of 600 and a cutoff of 0.006; heartbeat and channel confounds off; serial
    correlation correction on.
- **The protocol:** `_autosave.prt` has 7 conditions, with 25, 5, 5, 5, 5, 5 and 1 blocks, in
  volumes.
- **`_GLMResults_TSI.txt`:**
  - For oxy, deoxy and total Hb, each channel has 15 (beta, t, p) triplets.
  - The "GLM CONTRAST RESULTS" section lists the channels with no values.
- **The GLM follows the Hb filters.** The results differ in every export except `none` and
  `none-with-raw` (15 distinct files out of 16). S1-D1's first HbO beta (t):

  | Export | Beta | t |
  |---|---|---|
  | `none` | −0.305 | −1.062 |
  | `default` | −0.511 | −1.727 |
  | `ma-lp` | −0.461 | −1.858 |
  | `ma-hp` | −0.401 | −1.235 |
  | `bw-lp` | −0.202 | −0.817 |

  The AR orders differ too: S1-D1 to S1-D3 HbO are 10, 25 and 25 in `none`, and 101, 101 and 101
  in `default`. So TS fits the filtered Hb, despite "GLM Filter: off".

**Comparison with our GLM (M12.4, 2026-11-03).** `uv run python -m tools.turbosatori.compare_glm`
fits TS's own exported filtered Hb (`_filtered_TSI.ntc`) with our GLM (`analysis/response/`), so
only the GLM is compared. Settings: `ResponseSettings()` (constant, linear, 3 sine/cosine pairs over
600 s from the first sample, AR by Burg and BIC up to 10 s of samples); TS's protocol as the
conditions; TS's rate 10.172772 Hz; rows from TS's first processed sample (203) on, as our
filtered Hb is NaN in the baseline. Conditions 1–6 compared (condition 7 is one volume at the end).
`tests/fnirs_analyses/analysis/response/test_glm_ts_export.py` keeps the bounds.

| Export | Species | AR orders equal | median \|Δβ\| | median \|Δt\| | r(β) | TS β ≈ k × ours |
|---|---|---|---|---|---|---|
| `none` | HbO | 20/20 | 0.069 | 0.39 | +0.947 | +0.85 |
| `none` | HbR | 20/20 | 0.160 | 1.25 | −0.934 | −2.81 |
| `none` | HbT | 20/20 | 0.103 | 0.29 | +0.961 | +1.29 |
| `default` | HbO | 20/20 | 0.048 | 0.16 | +0.985 | +1.07 |
| `default` | HbR | 20/20 | 0.291 | 1.95 | −0.974 | −3.62 |
| `default` | HbT | 20/20 | 0.143 | 0.17 | +0.969 | +1.50 |

- **Settled:**
  - The 15 columns are the 7 conditions, then 8 confounds: TS's 7th column holds condition 7's
    single-volume block (huge, noisy betas), and 6 high-pass columns plus linear plus constant
    make 8. The confounds' order within the 8 isn't known; it doesn't change the condition
    betas.
  - Serial correlation: every AR order equals TS's, for all three species, 20 channels and both
    exports (120 of 120), with Burg's method, BIC `n · ln σ² + p · ln n`, a limit of 10 s of
    samples (TS's highest, 101) and the rows from the baseline's end. So the residuals TS models
    match ours closely, and TS fits from the end of the baseline.
  - TS's GLM reads the filtered Hb (the orders follow the filters, above).
- **Differs (open):**
  - **HbR's sign.** TS's deoxy t is ours with the opposite sign (`default`: median
    \|t_TS + t_ours\| 0.10), and its deoxy beta is −2.8 to −3.6 × ours. TS seems to report HbR
    inverted and rescaled; we keep HbR's own sign until the user decides.
  - **Beta scale.** TS's betas are k × ours with k varying by export (HbO 0.85 and 1.07), so it
    isn't one HRF scaling. Our HRF sums to 1 (a long block plateaus at 1). TS's t is closest for
    HbO and HbT in `default` (median \|Δt\| 0.16, 0.17).
  - Candidate causes, not tested apart: the HRF's exact shape or sampling in TS, the high-pass
    basis (a cosine set with 6 columns fitted the betas slightly better with OLS in a probe, but
    TS's guide says sines and cosines), and how TS treats the samples before its baseline.

## Open questions and future comparisons

**SVM** (M11, M12): TS's SVM (LIBSVM) reads per-sample rows built after the baseline: a linear
term, cosine terms, a channel average, the selected channels' values and a constant; masked
channels are left out.

**From the S02R1 TSI log:** linear and high-pass confounds; serial correlation on; GLM high-pass
for an expected run length of 600 with cutoff 0.006.

Still to ask the user (they can check TS); record each answer here:

| Question | Needed for |
|---|---|
| Where TS's "SamplingRate" setting (10.172772 here) comes from, and when it is written | Setting `processing_sample_rate_hz` for new data |
| GLM: why TS's HbR t has the opposite sign and its betas a different, export-dependent scale; the HRF's exact shape and scaling; the high-pass basis; what "GLM Filter" does and whether the design is filtered too; conjunction with negative t (see [Response](#response-m12)). Settled in M12.4: the 15 columns, the AR method, order limit and rows | Response (asked in M12.4) |
| SVM: input features (single-trial betas?), window, normalisation, kernel and C, classes, training runs | TS comparison (M11) |
| Per-trial TS predictions for `ts_predictions.csv` | M11 |
| Aurora: channel names, montage, marker stream name, type and value format (first lab check) | LSL (M8) |
