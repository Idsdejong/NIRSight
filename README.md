# fNIRS concentration

Python tools for a NIRx NIRSport2/Aurora fNIRS setup: LSL streaming and analysis.

| Package in `src/` | What it is |
|---|---|
| `fnirs_streaming` | LSL transport tools: inspect and validate the Aurora stream, record it to SNIRF, and replay a file or a mock stream over LSL. |
| `fnirs_analyses` | Qt application and engine for viewing fNIRS signals and running classifiers live or in headless replay. |
| `fnirs_offline` | **Deprecated.** The earlier offline analysis, kept for reference; nothing new uses it. |

## Run the program

From the repository root:

```powershell
uv sync --locked
uv run python src/fnirs_analyses/analyses_app.py
```

The launcher uses editable constants. Its default example needs the local S01R2 recording and
the S01R1 bundle; set `BUNDLE = None` for replay without a model. See [setup](docs/program/setup.md),
[usage](docs/program/usage.md) and the [training workflow](docs/development/tools.md#train-a-bundle).

## Documentation

- **Program:** [overview](docs/program/overview.md), [specification](docs/program/specification.md),
  [architecture](docs/program/architecture.md), [methods](docs/program/methods.md),
  [formats](docs/program/formats.md), [decisions](docs/program/decisions.md), [UI](docs/program/ui.md).
- **Development:** [contributing](docs/development/contributing.md), [roadmap](docs/development/roadmap.md),
  [training and batch tools](docs/development/tools.md), [experiments](docs/development/experiments/classifier-comparison.md),
  [Turbo-Satori replication](docs/development/turbosatori/replication.md).
- [Complete documentation index](docs/README.md) and [migration map](docs/development/documentation-map.md).

Training, batch runs, dataset helpers and development utilities live in [tools/](tools/README.md).
Shared processing, bundle loading, inference, scoring and supported headless replay remain
program code. From the repository root:

```powershell
uv run python -m tools.training.train_bundle
uv run python -m tools.batch.batch_run
uv run python -m tools.experiments.compare_presets
```

Edit each launcher's constants before running. The default `dev` dependencies include the
`tools` group; use `uv sync --locked --no-dev --group tools` for tooling without test/lint packages.
The installed program wheel excludes repository tools.

## Development checks

```powershell
uv run pytest
uv run ruff check .
```

Recorded lab versions and hardware verification status are in the dated
[lab environment record](docs/development/lab-environment.md).
