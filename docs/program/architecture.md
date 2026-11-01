# Program architecture

The runtime is organized into the layers below. Exact runtime behavior is in the
[specification](specification.md), numerical definitions in [methods](methods.md), and saved
contracts in [formats](formats.md). The [detailed module design](../development/plans/module-layout.md)
also retains planned modules and historical implementation names.

## Components and boundaries

| Component | Responsibility |
|---|---|
| `core/` | Channels, time-indexed history, triggers, protocols, montages, baseline rules and provenance |
| `formats/`, `sources/` | Read/write recordings; feed file or LSL samples into the engine |
| `processing/` | Stateful causal stages, presets, chain validation and frequency response |
| `analysis/` | Raw-signal quality metrics and frozen baseline flags |
| `classify/` | Bundle contracts, windows, features, supported model identifiers, inference and scoring |
| `session/`, `recorder.py` | Own runtime state, apply commands, publish snapshots and persist a session |
| `app/` | Qt widgets and pure view models; renders snapshots and submits commands |
| `tools/` (outside `src/`) | Training, batch evaluation, dataset helpers, experiments and development audits |

Training and batch tools reuse runtime algorithms so their predictions match the app. The
runtime imports no tools, including from its launchers. Model construction and fitting live in
`tools/training/models.py`; the runtime owns the inference contract and supported model names.
The installed program wheel includes no tooling. `fnirs_streaming` remains a separate supported
LSL utility package; `fnirs_offline` is deprecated and still packaged with its existing entry point.
The standalone `src/scripts/snirf-nirs.py` converter remains a supported headless utility.

## Layers

A module may import only from layers above it in this table. `tests/fnirs_analyses/test_layers.py`
enforces it (M0.2).

| Layer | May import | Third-party |
|---|---|---|
| `core` | — | numpy, scipy |
| `formats` | core | scipy.io, h5py |
| `sources` | core, formats | mne_lsl |
| `processing` | core; the per-sample methods only `processing.base`, `processing.params` and `processing.per_sample` within it | numpy, scipy |
| `analysis` | core, processing | numpy, scipy |
| `classify` | core, processing, analysis | sklearn, xgboost, joblib; torch only inside the GRU adapter |
| `session`, `recorder` | core, formats, sources, processing, analysis, classify | — |
| `app` | core, session. Anything else the GUI needs (checks, scores) reaches it through `session.snapshot`, and preset editing through `session.presets`; protocol, montage and preset files are read by the app, other files are opened by sending a command with the path | PySide6, pyqtgraph |
| program launchers | runtime layers, never tools | runtime dependencies |

Never: `fnirs_offline` or `fnirs_streaming` imports in analysis layers, Qt outside runtime `app/`,
or `tools` imported by any program module. Dataset-specific discovery and demographics live in
`tools/datasets/`; they are not installed with the program.

Tool dependencies are enforced by `tests/tools/test_boundaries.py`:

| Tool layer | May import from tools | Runtime use |
|---|---|---|
| `datasets` | its own modules | Core types and input formats |
| `training` | its own modules; dataset helpers in its launcher only | Processing, features, quality and bundle contracts |
| `batch` | training and its own modules; dataset helpers in its launcher only | Live inference, checks and scoring |
| `experiments` | datasets, training, batch and its own modules | Shared runtime algorithms |
| `turbosatori` | datasets and its own modules | Formats and processing being audited |
| `diagnostics` | datasets, training, batch, turbosatori and its own modules | App/private interfaces and Qt permitted for development reviews |

Tool libraries receive explicit runs and tasks. Launchers resolve dataset rules and choose
settings. Tests can use tools to create bundles for runtime tests; shared fixtures are in
`tests/conftest.py`. See [tools](../development/tools.md) for commands and dependencies.

## Threads and data flow

```
Source ──poll──> SourceReader thread ──queue──> Session.step() on the SessionRunner thread
                                                 │  raw History, TriggerLog, view Pipeline,
                                                 │  QualityTracker, LiveModel, Recorder
                                                 └─> Snapshot (frozen) ──> runner.latest
GUI thread: QTimer (~10 Hz) reads runner.latest → visible tab.update_view(snapshot)
GUI actions → runner.submit(Command) → applied at the start of the next step
```

- Stream discovery runs on a short-lived app daemon thread and emits a frozen result to Qt.
  Opening an already discovered stream uses the GUI thread with the wait cursor, as file opening does.
- `Session` is synchronous and has no threads; tests and batch call `step()` directly with a
  `SyncFeed`.
- Only the session thread changes engine state. The GUI never calls engine methods other than
  `submit()` and reading `latest`.
- `FileSource` transport controls (pause, speed) are thread-safe setters, since the source lives
  on the reader thread.
