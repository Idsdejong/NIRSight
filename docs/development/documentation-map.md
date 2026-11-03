# Documentation migration map

Reorganized on 2026-10-30–31. This map records where the previous documents' information now
lives. Algorithms, settings, numerical results, assumptions, limitations, task history and
design assets are retained; introductions and navigation are rewritten for their new roles.
Executable code and launcher paths were unchanged by that documentation step. The subsequent
[code migration](plans/code-separation.md), completed 2026-10-31, moved development tools and
updated commands; the source names below preserve the documentation migration history.

The old `spec.md` had replaced planning notes named `happy-knitting-catmull.md`. The program
documents below now own the current specification and adopted decisions; the development
documents retain the plans and evidence formerly mixed into it.

## Previous specification

| Previous section in `src/fnirs_analyses/docs/spec.md` | Current home |
|---|---|
| Purpose; Where information comes from; Program flow | [Program overview](../program/overview.md) |
| Decisions | [Program decisions](../program/decisions.md), with the newly accepted repository boundary |
| Causality and recomputation rules | [Specification](../program/specification.md#causality-and-recomputation-rules), retaining rule numbers |
| Engine: Time, Input and buffering, History, Session, Classification, Recording (now Capture, M13.13) | [Specification](../program/specification.md); the Model subsection is in [formats](../program/formats.md#model) |
| Engine: Processing and Quality | [Methods](../program/methods.md); measured baseline values are in [reference results](experiments/reference-run.md#quality-regression) |
| Engine: Response (built later) | [Response plan](plans/response.md), explicitly unimplemented |
| Engine: Training, evaluation and batch | Removed in M13.3; [development tools](tools.md) says where the code and results are |
| File formats | [Program formats](../program/formats.md); comparison-only NTC format in [TS replication](turbosatori/replication.md#export-file-format) |
| Dataset: finger tapping 2025 | [Dataset notes](datasets/finger-tapping-2025.md), including exceptions and demographic loading |
| Reference numbers | [Reference-run report](experiments/reference-run.md), including earlier and re-frozen results |
| Method rules: accepted algorithms | [Program methods](../program/methods.md#method-rules), including formulas, constants, assumptions and deliberate deviations |
| Method rules: exports, measured agreement, age loading, SVM/GLM evidence and unanswered questions | [TS replication](turbosatori/replication.md) |
| Risks | [Experiment limitations](experiments/limitations.md) |
| Later; planned GRU and GLM feature entries | [Roadmap](roadmap.md) and [M11/M12 tasks](plans/implementation.md#m11-gru-leave-one-run-out-ts-comparison) |

## Previous implementation plan

| Previous section in `src/fnirs_analyses/docs/plan.md` | Current home |
|---|---|
| How to work through this plan; Definition of done | [Contributing](contributing.md#how-to-work-through-this-plan) |
| Package layout (target) | [Detailed module design](plans/module-layout.md), explicitly distinguished from existing code and the future tools move |
| Layers; Threads and data flow | [Program architecture](../program/architecture.md#layers) |
| Milestone overview and M0–M12 task details | [Implementation tasks and history](plans/implementation.md), with current status summarized in the [roadmap](roadmap.md) |
| M8 verification | [Runtime validation](reviews/runtime-validation.md) |
| M9.2 small batch; M9.3 full comparison; M9 verification | [Classifier comparison](experiments/classifier-comparison.md) |
| M10.4 task, exports, regression, reproduction, result table and validation | [Preset comparison](experiments/preset-comparison.md), linked from the completed task |
| Appearance refresh and follow-up | [Appearance history](reviews/appearance.md#appearance-refresh) |

Task identifiers, completion states, original implementation details and historical validation
counts are retained. An old task can describe behavior later superseded by another task;
the current program specification is authoritative for today's behavior. Historical test
counts are not new validation claims for this documentation change.

## UI, setup and contributor material

| Previous material | Current home |
|---|---|
| `ui.md`: tokens, layout, components, text, implemented tabs and missing-data states | [UI guide](../program/ui.md) |
| `ui.md`: design provenance and changes from the design | [Appearance history](reviews/appearance.md) |
| `ui.md`: proposed Response behavior | [Response plan](plans/response.md) |
| `ui.md`: Signals hover, seek/trigger and Quality regression measurements | [Reference report](experiments/reference-run.md#signals-and-quality-ui-regression) |
| `design_files/`: eight HTML artboards and `canvas.json` | [Design collection](design_files/), preserved byte for byte |
| `README.md`: application/headless/live/montage/recording instructions (now datasets, import and capture) | [Program usage](../program/usage.md) |
| `README.md`: training and batch instructions | [Development tools](tools.md) (removed in M13.3) |
| `README.md`: introduction, package status, quick start and check commands | [Root README](../../README.md) |
| `setup.md`: repeatable Python, Aurora and network setup | [Program setup](../program/setup.md) |
| `setup.md`: installed versions and hardware/network/firewall verification status | [Lab environment record](lab-environment.md), retaining its 2026-09-03 date |
| `src/fnirs_analyses/CLAUDE.md`: working rules and recipes | [Contributing](contributing.md); the original entry point now links there |

`src/fnirs_analyses/docs/appearance-review.md` was already deleted in the working tree when
this task began. That pre-existing deletion is preserved, rather than restoring an older
version. Its old references are identified as historical in the appearance record; all
available appearance findings, task notes and design assets from the other documents remain.

The user also assigned training and batch runs to `tools/`. That accepted choice is recorded
in [decisions](../program/decisions.md#repository-separation-2026-10-30) and the
[code migration](plans/code-separation.md), which was subsequently implemented on 2026-10-31.
