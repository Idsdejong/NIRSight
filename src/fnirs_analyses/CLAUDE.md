# fnirs_analyses: working rules

Read and follow [the contributor rules](../../docs/development/contributing.md).
They preserve the package's coding, architecture, data, testing and workflow requirements.

Read as the task needs:

- [Program overview](../../docs/program/overview.md) and [specification](../../docs/program/specification.md).
- [Architecture and enforced layers](../../docs/program/architecture.md).
- [Methods](../../docs/program/methods.md), [decisions](../../docs/program/decisions.md),
  [formats](../../docs/program/formats.md), and [UI guide](../../docs/program/ui.md).
- [Roadmap](../../docs/development/roadmap.md) and [implementation tasks](../../docs/development/plans/implementation.md).
- [Reference regressions](../../docs/development/experiments/reference-run.md) and
  [Turbo-Satori evidence](../../docs/development/turbosatori/replication.md).

Training, batch, dataset and experiment tools live in `tools/`. Program modules must not import
them. Use the module commands in [development tools](../../docs/development/tools.md).
