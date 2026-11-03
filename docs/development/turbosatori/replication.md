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
| GLM: HRF parameters, the high-pass confound, the serial-correlation method | Response (M12) |
| SVM: input features (single-trial betas?), window, normalisation, kernel and C, classes, training runs | TS comparison (M11) |
| Per-trial TS predictions for `ts_predictions.csv` | M11 |
| Aurora: channel names, montage, marker stream name, type and value format (first lab check) | LSL (M8) |
