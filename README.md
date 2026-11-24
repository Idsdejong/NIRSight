# NIRSight, real time fNIRS analysis pipeline

Python tools for a NIRx NIRSport2/Aurora fNIRS setup: LSL streaming and analysis.

| Package in `src/` | What it is |
|---|---|
| `fnirs_streaming` | LSL transport tools: inspect and validate the Aurora stream, record it to SNIRF, and replay a file or a mock stream over LSL. |
| `fnirs_analyses` | Qt application and engine for viewing fNIRS signals and running classifiers live or in headless replay. |
| `fnirs_bci` | The robotic hand (Hiwonder uHand UNO over USB): control each finger, and tap the fingers a classifier names. The app drives it while Classify predicts always ([usage](docs/program/usage.md#robotic-hand)). |

## Run the program

From the repository root:

```powershell
uv sync --locked
uv run python src/fnirs_analyses/analyses_app.py
```

A model with a Riemannian tangent-space step needs `pyriemann`: `uv sync --locked --extra riemann`
(the `tools` group, and so `dev`, includes it).

The app starts with nothing open, on the Session tab. The program works in BIDS datasets under
`data/bids/`: in the Session tab, open one of a dataset's recordings, import a `.nirs` or `.snirf`
file into one, or capture an LSL stream into one. A recording opens with its dataset's settings
and model (fitted with the [training tools](tools/README.md#training-and-evaluation)). The
Experiment tab shows a run's cue words from the dataset's `stimulus.json` and sends a trigger to
LSL on every screen change, for Aurora and the capture
([usage](docs/program/usage.md#experiment)). See [setup](docs/program/setup.md) and
[usage](docs/program/usage.md).

## Documentation

- **Program:** [overview](docs/program/overview.md), [specification](docs/program/specification.md),
  [architecture](docs/program/architecture.md), [methods](docs/program/methods.md),
  [formats](docs/program/formats.md), [decisions](docs/program/decisions.md), [UI](docs/program/ui.md).
- **Development:** [contributing](docs/development/contributing.md), [roadmap](docs/development/roadmap.md),
  [development tools](docs/development/tools.md), [experiments](docs/development/experiments/classifier-comparison.md),
  [Turbo-Satori replication](docs/development/turbosatori/replication.md).
- [Complete documentation index](docs/README.md).

Dataset helpers, Turbo-Satori audits and development utilities live in [tools/](tools/README.md).
Shared processing, model loading, inference, scoring and supported headless replay remain
program code. Run tools as modules from the repository root (`uv run python -m tools.…`) after
editing their constants. The default `dev` dependencies include the
`tools` group; use `uv sync --locked --no-dev --group tools` for tooling without test/lint packages.
The installed program wheel excludes repository tools.

## Development checks

```powershell
uv run pytest
uv run ruff check .
```

Recorded lab versions and hardware verification status are in the dated
[lab environment record](docs/development/lab-environment.md).
