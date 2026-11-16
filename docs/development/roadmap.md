# Development roadmap

Status on 2026-11-03, after M13 and the M12 re-plan. Detailed task checkboxes, interface
notes and implementation history are preserved in the [implementation plan](plans/implementation.md).
Completed milestones are history, not instructions to rerun or reimplement them.

| Milestones | Status | Detail |
|---|---|---|
| M0–M4: foundations, input, processing, quality, session engine | Complete | [Implementation tasks](plans/implementation.md#m0-groundwork) |
| M5–M8: classification, Qt views, LSL, recording, Textual retirement | Complete | [Implementation tasks](plans/implementation.md#m5-live-classification-headless) |
| M9: batch and evaluation | Complete | [Results](experiments/classifier-comparison.md) |
| M10.1–M10.7: TS methods, preset comparison, Pipeline editing | Complete | [Tasks](plans/implementation.md#m10-pipeline-tab-and-ts-presets), [comparison](experiments/preset-comparison.md), [TS evidence](turbosatori/replication.md) |
| M11: GRU, leave-one-run-out, TS classifier comparison | Planned; re-plan after M13 | [Tasks](plans/implementation.md#m11-gru-leave-one-run-out-ts-comparison) |
| M12: Response (live event averages, TS-style GLM map and channel table) and positions (presets, distance editing) | Done (M12.0–M12.8, 2026-11-03); the GLM stays unverified against TS (HbR sign, beta scale) | [Design](plans/response.md), [tasks](plans/implementation.md#m12-response-tab-and-positions) |
| Appearance refresh and palette follow-up | Complete; spacing proposals remain unapplied | |
| Program/development documentation separation | Complete | |
| Training, batch and development code separation into `tools/` | Complete; training and batch removed in M13.3 | [Tools](../../tools/README.md) |
| Training again: model format v2 (training data, held-out time), the model on the session's signal, SVM and XGBoost examples | Complete (2026-11-03) | [Training and evaluation](tools.md#training-and-evaluation) |
| Experiments again: run to run on finger-tapping-2025 | Complete (2026-11-04) | [Results](experiments/run-to-run.md) |
| M13: dataset-owned BIDS experiments (import, LSL capture, replay = live; removes the global libraries and training tools) | Complete (2026-11-03) | [Design](plans/bids-datasets.md), [tasks](plans/implementation.md#m13-dataset-owned-bids-experiments) |
| M14: Experiment tab (cue screen, triggers to Aurora and the capture, run designs per dataset) | Complete (2026-11-16) | [Tasks](plans/implementation.md#m14-experiment-tab), [usage](../program/usage.md#experiment) |
| M15: one recording flow (the trigger stream opens by itself, Start blocked without it, Aurora's layout, an Aurora simulator) | Complete (2026-11-16) | [Tasks](plans/implementation.md#m15-one-recording-flow), [rehearsal](../program/usage.md#rehearsal-without-the-device) |

## Later

- Quality's montage map (reusing M12's map widget) and editable thresholds (including a decision
  on recomputing frozen flags).
- Quality flags from an earlier run.
- Subject-specific finger decoding on Sport 2 with a pretrained fNIRS encoder:
  [MtReNIRS plan](plans/mtrenirs-classifier.md) (main approach). Proposed.
- [Timestral](https://mistral.ai/news/timestral/) as another model kind behind the adapter (compare
  forecasts under each class), or as an artifact detector via forecast error:
  [deviation forecasting plan](plans/timestral-deviation.md) (side experiment). Exploratory.


The GRU is planned on raw windows (PyTorch, optional extra), with an architecture registry and
resampling to the model's rate. Single-trial GLM betas are planned features. Neither is an
implemented runtime capability. Quality map/earlier-run settings and simultaneous models remain
future work; preserve the decisions about recomputation and model state when those are designed.

Open scientific and device questions are in [TS replication](turbosatori/replication.md#open-questions-and-future-comparisons),
and interpretation risks in [experiment limitations](experiments/limitations.md).
