# Paper experiments

One record per experiment that answers a research question in the
[paper plan](../paper-structure.md). Experiments about the program itself (regressions,
replication, verification) stay in
[`docs/development/experiments/`](../../docs/development/experiments/).

Every record feeds rows of the [evidence map](../evidence-map.md). After each run, update its rows
there and check that the paper's contribution bullets still hold.

## Index

| Record | RQ | Status | Headline |
|---|---|---|---|
| [RQ4 sweep, every dataset choosing](rq4-sweep.md) | RQ4 | confirmatory (test); development exploratory | Open access: the development choice (logistic, 6 s window per second) scores 0.703 on the test for the 22 (0.718 on development); no model differs after Holm; selection optimism +0.15 pp (p = 0.82). Nested leave-one-run-out: balanced order 0.700, fixed order 0.898. Per second beats whole window on every dataset. |
| [Sweep on finger-tapping-2025](rq4-sweep-finger-tapping.md) (superseded by the RQ4 sweep) | RQ3 | confirmatory (test); development exploratory | The choice ties the default on the test, 0.673 against 0.672 for the 22; the linear models and XGBoost tie it, the Riemannian model and MiniRocket score lower. |
| [Early rise of rest vs tap on finger-tapping-2025](early-rise-rest-vs-tap.md) | RQ2 | exploratory | With the new sweep's choice, the jump from 0.51 at t = 0 to 0.60 at 1 s is the previous block's response at its phase in the fixed cycle: the scoring modes agree from 0.75 s, both classes gain, and neither P(tap) nor the tap trials' HbO/HbR leaves its pre-onset trend at onset (the rest trials' HbO departs upward, its fall slowing). Onset can't be read there; time to peak is 4 s for the 22. |
| [Offline regimes on rest vs tap](offline-regimes-rest-vs-tap.md) | RQ1 | confirmatory | Rerun with the redone sweep's choice (d3db289f1a). Against causal replay (0.703 for the 22), random k-fold adds +18.9 pp (CI +14.4 to +23.4) and k-fold with zero-phase filtering +21.3 pp, both Holm p = 1.2 × 10⁻⁴; zero-phase filtering alone adds +1.2 pp (p = 0.077), +1.1 pp over 1–4 s and +1.2 pp over 5–10 s (R7 doesn't hold by its rule). K-fold drops the level before onset to 0.03–0.05. |
| [Finger schemes, fixed order](finger-schemes-fixed-order.md) | RQ2 | confirmatory | Rerun with the redone sweep's choice (d3db289f1a). Read against the level before onset, neither L2b nor L3b rises significantly (the 22). L2b scores 0.575 over 1–10 s (Holm p = 0.011 against 0.50), but it is at 0.553 before onset and 0.559 at t = 0, and its rise of +0.022 isn't significant (Holm p = 0.71). L3b scores 0.401 (chance 0.33) from 0.364 before onset; rise +0.037 (Holm p = 0.51). L3 rises +0.224 from below chance (0.166), the rest–tap cycle of L1 (rest's recall 0.638; thumb's 0.202). |
| [Rest vs tap on the predictable-order recording](own-recording-predictable.md) | RQ2 | pre-specified, on data already seen | Rerun with the redone sweep's open-access choice. With rest = cued rest + late rest, rest vs tap is 0.540 before onset and 0.598 over 1–10 s: its rise of +0.058 isn't significant (Holm p = 0.36), so it doesn't rise above its level before onset. The matched control (the cued rests and the taps after a tap) is at 0.561 before onset and 0.560 after (rise −0.001). No finger scheme rises. Bad pairs 2–4 per run. |
| [Rest vs tap on the balanced-order recording](own-recording-balanced.md) | RQ2 | confirmatory | Outcome A: with each held-out run scored by the redone sweep's nested choice, rest vs tap is 0.502 before onset and 0.700 over 1–10 s (Holm p = 0.0004 against chance), a rise of +0.198 (95 % CI +0.159 to +0.236, Holm p = 0.0004); the matched control rises alike (+0.194). Bad pairs 0–1 per run. Sub-02, a second subject, recorded 24 November 2026. |
| [Rest vs tap on the fixed-order recording](own-recording-fixed-order.md) | RQ2 | confirmatory | The pattern reproduces: with each held-out run scored by the redone sweep's nested choice, rest vs tap is 0.050 before onset (Holm p = 0.0004), 0.317 at onset and 0.898 over 1–10 s, a rise of +0.848. Sub-03, the balanced record's subject, four runs on 24 November 2026. |

**Status** is one of:

- **planned**: the setup and analysis plan are written and committed; nothing has run.
- **exploratory**: it ran, but its settings or analysis were chosen along the way. It can motivate
  a claim; it can't confirm one.
- **confirmatory**: it ran exactly as its committed plan says. Only these numbers go into the
  paper as results.
- **pre-specified, on data already seen**: it ran exactly as its committed plan says, but the
  data had been analysed before the plan was written. Its numbers go into the paper with that
  qualification.

## Order of work for a record

1. Write the record from the template below, up to and including **Plan**.
2. **Commit it before running** a confirmatory experiment. The git history then shows that the
   inclusion rule, the selection rule and the metrics came first.
3. Run it. A rerun overwrites the record's numbers and data; git keeps the old ones. Commit `objectives.csv`, `chosen.csv`, `selected.csv` and `settings.json` from `data/<record name>/`, and the numbers
   `.tex`. `curves.csv`, every subject under every configuration, grows with the grid, so git
   ignores it. `settings.json` and its commit are enough to regenerate it: check out that commit
   and rerun the record's command into a new folder, and its `selected.csv` should match the
   committed one. Figures and the paper's numbers are generated from these files, never copied by
   hand.
4. Fill in **Results** and **Limits**. Record any deviation from the plan under **Deviations**.
   A deviation makes the record exploratory.
5. Update the index above and the [evidence map](../evidence-map.md).

## Template

```markdown
# <Title: the question in a few words>

<One paragraph: the answer, with the headline number, its CI and chance level.>

- **Status:** planned | exploratory | confirmatory
- **RQ:** RQ1 … RQ3
- **Paper elements:** the evidence-map rows this feeds (e.g. F1, C2)
- **Plan committed:** <commit> (confirmatory only)
- **Run:** <date>, at <commit>
- **Command:** `uv run python -m tools.experiments.<name>`
- **Data:** `reports/experiments/data/<name>/`

## Plan

| | |
|---|---|
| Data | Dataset, subjects, runs or rounds |
| Subjects | Who is scored (e.g. all 22 with two runs), and the good-signal subgroup: at most 2 bad pairs, SCI < 0.6 or CV > 15 % over the baseline, and how many it keeps |
| Labels | The label scheme(s) and chance levels |
| Signal | Preset, tap, baseline rule |
| Input | Windows, features, measures |
| Models | Algorithms and their search grids (same budget for each) |
| Selection | How configurations are chosen, on which development data (e.g. develop on run 3, test run 1 → 2: the [sweep plan](../sweep-plan.md)) |
| Test | What is held out, and how it is replayed |
| Metrics | Primary metric and decision times |
| Statistics | Tests, corrections, CIs, with subjects as n |

## Results

<Tables generated from the data folder.>

## Deviations

<Changes from the plan, or "None".>

## Limits

<What the numbers don't show.>
```
