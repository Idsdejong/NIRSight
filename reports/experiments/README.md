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
| [RQ4 sweep on finger-tapping-2025](rq4-sweep-finger-tapping.md) | RQ4 | confirmatory (test); development exploratory | The choice ties the default on the test, 0.673 against 0.672 for the 22; the linear models and XGBoost tie it, the Riemannian model and MiniRocket score lower. |
| [Order confound on the own recording](order-confound-own-recording.md) | RQ1 | exploratory | Rest vs tap scores 0.61–0.66 before onset on eps-finger-tapping-2026: every still follows a tap. Still against tap after a tap: 0.57–0.62 before onset, 0.54–0.64 after. |
| [Early rise of rest vs tap on finger-tapping-2025](early-rise-rest-vs-tap.md) | RQ2 | exploratory | The jump from 0.49 at t = 0 to 0.61 at 1 s is the previous block's response at its phase in the fixed cycle: the scoring modes agree from 0.75 s, both classes gain alike, and neither P(tap) nor HbO/HbR leaves its pre-onset trend at onset. Onset can't be read there; time to peak is 5 s for the 22. |
| [Offline regimes on rest vs tap](offline-regimes-rest-vs-tap.md) | RQ3 | confirmatory | Against causal replay (0.673 for the 22), random k-fold adds +22.2 pp (CI +17.6 to +26.9) and k-fold with zero-phase filtering +23.0 pp, both Holm p < 0.001; zero-phase filtering alone adds +0.7 pp (p = 0.26), moving the curve earlier (+3.2 pp over 1–4 s, −1.0 pp over 5–10 s). K-fold drops the level before onset to 0.02–0.05. |
| [Finger schemes, fixed order](finger-schemes-fixed-order.md) | RQ1, RQ3 | confirmatory | Read against the level before onset, no finger scheme shows finger information (the 22). L2b scores 0.583 over 1–10 s (Holm p = 0.012 against 0.50), but it is already at 0.595 at t = 0 and its rise of +0.058 isn't significant (Holm p = 0.14). L3b stays at chance (0.387 against 0.33). L3 rises +0.224 from below chance (0.155), carried by rest (recall 0.58; thumb 0.22). Balanced class weights don't move L1. |
| [The four schemes on the own recording](own-recording-schemes.md) | RQ1, RQ2, RQ3, RQ4 | confirmatory | Leaving one run out (rest = still + late rest), only L1 rises above its level before onset: 0.630 over 1–10 s, rise +0.107 (Holm p = 0.013). The matched control (still against tap after a tap) is flat at 0.59 from before onset, rise −0.000 (p = 0.99), no onset. L2b, L3b and L3 don't rise (Holm p ≥ 0.55); L3's margin is rest's. The choice doesn't beat the default: +0.023 (CI −0.029 to +0.075, p = 0.40), matched −0.001. |

**Status** is one of:

- **planned**: the setup and analysis plan are written and committed; nothing has run.
- **exploratory**: it ran, but its settings or analysis were chosen along the way. It can motivate
  a claim; it can't confirm one.
- **confirmatory**: it ran exactly as its committed plan says. Only these numbers go into the
  paper as results.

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
- **RQ:** RQ1 … RQ4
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
