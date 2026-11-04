# Documentation

## Program

| Document | Contents |
|---|---|
| [Overview](program/overview.md) | Purpose, inputs and workflow |
| [Setup](program/setup.md) and [usage](program/usage.md) | Environment, datasets and import, app, headless replay, and LSL capture |
| [Specification](program/specification.md) | Current behavior, timing, state, classification and causality |
| [Architecture](program/architecture.md) | Components, enforced layers, threads and data flow |
| [Methods](program/methods.md) | Processing algorithms, presets, quality and TS compatibility rules |
| [Formats](program/formats.md) | The marker map, presets, `nirsight.json`, recordings, BIDS datasets and models |
| [Decisions](program/decisions.md) | Adopted choices and their rationale |
| [UI](program/ui.md) | Current layout, tokens, interactions and empty states |

## Development

| Document | Contents |
|---|---|
| [Contributing](development/contributing.md) | Coding, tests, extension recipes and task workflow |
| [Roadmap](development/roadmap.md) | Completed and planned work, with links to detailed plans |
| [Tools](development/tools.md) | Development tools, training and evaluation, and where the removed batch code went |
| [Dataset](development/datasets/finger-tapping-2025.md) | Input layout, exceptions, labels and demographics |
| [Reference results](development/experiments/reference-run.md) | Regressions that run, those suspended, and why label times sit off the triggers |
| [Classifier comparison](development/experiments/classifier-comparison.md) | M9 results and validation |
| [Preset comparison](development/experiments/preset-comparison.md) | M10.4 results, settings and reproduction |
| [Run to run](development/experiments/run-to-run.md) | Trained on run 1, tested on run 2: results, settings and reproduction |
| [Limitations](development/experiments/limitations.md) | Interpretation, confounds and uncertainty |
| [Turbo-Satori replication](development/turbosatori/replication.md) | Export provenance, experiments and open questions |
| [Lab environment](development/lab-environment.md) | Dated installed/verified state for replication |

Program docs describe the software and its adopted rules. Development docs describe the work
that builds, tests and investigates it. Future features stay in plans; results link to the
decisions they support. Training and batch tooling lives in
[`tools/`](../tools/README.md).
