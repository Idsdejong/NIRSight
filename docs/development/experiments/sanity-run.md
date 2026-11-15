# Sanity run: the harness on real data before the sweep

Run before the sweep of the paper plan's
[order of work](../../../reports/paper-structure.md#order-of-work), not reported in the paper. Shrinkage LDA on the default input, one configuration per label scheme, on
both datasets. **The harness works: every replayed session matched exactly, and the scores agree
with the run-to-run record.** Two problems came up, both in the data rather than the code:

- **Sport2's markers weren't recorded.** Every subject has the same whole-second onsets, so how well
  they match each subject's actual taps is unknown. Its tapping HbO peaks early (3.8 s). Sport2 is
  left out of the experiments until this is answered
  ([decision](../../../reports/paper-structure.md#decisions)).
- **finger-tapping-2025's baseline rule had changed** to the first 20 s, so S20 no longer
  reproduced its documented score. It is back to the markers, and the numbers below are from a
  rerun with them.

- **Run:** 2026-11-09, at `ab01164` plus the launcher. Another session's uncommitted edits were in
  the tree.
- **Command:** `uv run python -m tools.experiments.sanity_run` (about 30 s).
- **Output:** the console only.

## Setup

| | |
|---|---|
| Data | Sport2: 13 of 20 subjects included, rounds 1–3 calibrate, rounds 4–5 test. finger-tapping-2025: 6 of 22 included, run 1 trains, run 2 tests. |
| Inclusion | At most 2 bad pairs in each run used (SCI < 0.6 or CV > 15 % over the baseline). |
| Labels | Sport2: L1–L4 and L2b. finger-tapping-2025: L1 only, since its finger order never changes. |
| Signal | Each dataset's `nirsight.json`: the Reference preset at its filtered tap, baseline from the markers. |
| Input | Mean and slope of HbO and HbR per pair; 10 s windows every 1 s; D = 0 s. |
| Test | The sweep (`sweep.py`) with one configuration per scheme. 5 subject × scheme pairs per dataset are replayed in a session, chosen from seed 0. |
| Statistics | Mean and t-based 95 % CI over subjects. |

## Results

**The harness.** All 10 replayed pairs matched: Sport2 Sub16 L2b, Sub19 L1, Sub20 L2b, Sub3 L4 and
Sub7 L2; finger-tapping-2025 S05, S06, S09, S11 and S20 on L1.

**Agreement with run to run.** Every one of the six scores exactly what
[run to run](run-to-run.md) records, and so do their mean and the values at 3, 6 and 10 s. The sweep
and the run-to-run code are separate scoring paths, so this checks both.

**Balanced accuracy**, mean over t = 1–10 s and at single times since onset. Every row is all test
trials, then Sport2's rounds 4 and 5 apart:

| Dataset, scheme (chance) | Mean 1–10 s | −5 s | −2 s | 0 s | 3 s | 6 s | 10 s |
|---|---|---|---|---|---|---|---|
| Sport2 L1 (0.50) | 0.729 (0.683–0.775) | 0.164 | 0.280 | 0.462 | 0.788 | 0.808 | 0.550 |
| – round 4 | 0.730 | 0.183 | 0.263 | 0.400 | 0.785 | 0.808 | 0.585 |
| – round 5 | 0.728 | 0.146 | 0.292 | 0.523 | 0.792 | 0.808 | 0.515 |
| Sport2 L2 (0.33) | 0.492 (0.442–0.541) | 0.114 | 0.184 | 0.315 | 0.524 | 0.550 | 0.364 |
| – round 4 | 0.539 | 0.138 | 0.176 | 0.300 | 0.574 | 0.612 | 0.374 |
| – round 5 | 0.445 | 0.092 | 0.188 | 0.331 | 0.474 | 0.488 | 0.354 |
| Sport2 L2b (0.50) | 0.510 (0.446–0.573) | 0.467 | 0.448 | 0.490 | 0.524 | 0.481 | 0.529 |
| – round 4 | 0.588 | 0.538 | 0.462 | 0.558 | 0.625 | 0.558 | 0.615 |
| – round 5 | 0.431 | 0.404 | 0.433 | 0.423 | 0.423 | 0.404 | 0.442 |
| Sport2 L3 (0.25) | 0.393 (0.340–0.446) | 0.086 | 0.135 | 0.253 | 0.404 | 0.447 | 0.316 |
| – round 4 | 0.458 | 0.081 | 0.129 | 0.285 | 0.485 | 0.552 | 0.340 |
| – round 5 | 0.328 | 0.085 | 0.129 | 0.221 | 0.323 | 0.342 | 0.292 |
| Sport2 L4 (0.50) | 0.634 (0.561–0.706) | 0.561 | 0.609 | 0.644 | 0.654 | 0.615 | 0.615 |
| – round 4 | 0.694 | 0.538 | 0.635 | 0.654 | 0.712 | 0.712 | 0.654 |
| – round 5 | 0.573 | 0.558 | 0.596 | 0.635 | 0.596 | 0.519 | 0.577 |
| finger-tapping-2025 L1 (0.50) | 0.748 (0.687–0.810) | 0.110 | 0.254 | 0.467 | 0.792 | 0.866 | 0.530 |

**Before onset.** L1 is far below chance before onset on both datasets (0.11–0.16 at −5 s), as
expected: rest and tapping alternate. L2 and L3 are too, through their rest class. L2b stays near
chance. L4 is above chance before onset and doesn't rise after it (0.609 at −2 s, 0.654 at 3 s).
That is the shape of the fixed finger order, not of a response.

**Onset alignment.** The tapping trials' HbO, averaged over each subject's good pairs and then over
subjects:

| | Group mean peaks at | Each subject's peak: median (range) |
|---|---|---|
| finger-tapping-2025 | 6.8 s | 6.3 s (3.2–8.8 s) |
| Sport2 | 3.8 s | 5.4 s (2.6–11.0 s) |

finger-tapping-2025 is in the expected 5–7 s. Sport2 isn't, and its subjects spread widely.

## Problems found

- **Sport2's markers are the protocol, not recorded triggers.** All 20 subjects have identical
  onsets on whole seconds (30, 40, 50 … 530 s), in the SNIRF and in the `.nirs` export's trigger
  matrix, whose first trigger is on sample 0 for every subject. The recordings end anywhere from
  536 to 590 s. finger-tapping-2025's onsets jitter (gaps of 9.98–10.04 s), as recorded triggers do.
  So a Sport2 subject's markers may be offset from that subject's taps by an unknown amount.
  - The early group peak fits markers that come a few seconds late. A fit of a canonical
    response, shifted from −9 to +9 s, puts 10 of 13 subjects 2–6 s early, and Sub14, Sub16 and Sub20
    near half a cycle off.
  - That fit is weak evidence: on finger-tapping-2025 it also centres at −2 s (−5 to +0.5 s), so
    part of the shift is the canonical shape, not the markers.
  - This matters most for RQ2 on Sport2, the latency axis. A per-subject offset would move every
    t on the curve. The scores themselves hold up, since training and test share the offset.
- **finger-tapping-2025's `nirsight.json` said `"baseline": first_seconds 20`.** The converter
  writes `baseline_markers`, and the run-to-run and M9 records ran with the markers. The file
  changed on 2026-11-05 at 15:06, after those records were committed, and it is git-ignored, so no
  commit showed the change. With 20 s, S20's LDA score fell from 0.716 to 0.680, S05's SVM and
  XGBoost scores moved, and the `data` test of S05's documented numbers failed. It is back to the
  markers (2026-11-09). A sweep record's `settings.json` holds each configuration's baseline rule
  and preset, so it would show such a change; the run-to-run and M9 records print to the console
  and don't.

## Sport2 on hold

Sport2 stays out of the paper until its marker timing is resolved. Its authors haven't replied.

- **A timing check (2026-11, not a record).** The markers look about 2.3 s late, by the same
  amount in every subject: the files start about 2.3 s into the 560 s protocol. Three signs agree:
  - In the 7 subjects whose gyroscope follows the tapping, motion stops 7.7–8.4 s after the
    labelled onset, not at 10 s.
  - 14 of 20 files are 555–559 s long (median 2.35 s short).
  - The group HbO peak is at 3.4 s, against 5.1 s on finger-tapping-2025 with recorded triggers.

  The fix would be to shift every onset by about −2.3 s, not to trim the runs.
- **Still open.** The gyroscope can't tell a 2.3 s shift from 22.3 s (the design repeats every
  20 s), and a 20 s error would label every tap as the previous finger. The lengths rule that out
  for 14 subjects only; Sub4, Sub12 and Sub18 have neither a usable gyroscope nor a normal length.
  The 0.3–0.5 s reaction time is assumed.
- **What brings it back.** The authors confirm the offset (for instance a lead-in in their
  stimulus program before the start trigger), or the shift is applied and checked: the gyroscope's
  motion end lands near 10 s and the group HbO peak near 5 s.
- **What it would add.** Finger schemes on 20 subjects with a rotated order; round 4 against
  round 5 as a predecessor test (round 5 breaks the order); a second multi-subject dataset to
  confirm the signal-quality result. Splits: develop on rounds 1–2 → round 3, test on rounds 1–3 →
  rounds 4–5. The good-signal rule keeps 13 of 20. Its test rounds always come last, so fatigue
  and drift are confounded with "test".

## Limits

- One configuration per scheme, so nested selection had nothing to choose.
- The alignment check averages every good HbO pair, including ipsilateral ones, which flattens and
  blurs a single subject's peak.
- Not the paper's numbers: the sweep selects the reported configuration.
