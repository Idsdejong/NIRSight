# Program architecture

The runtime is organized into the layers below. Exact runtime behavior is in the
[specification](specification.md), numerical definitions in [methods](methods.md), and saved
contracts in [formats](formats.md).

## Components and boundaries

| Component | Responsibility |
|---|---|
| `core/` | Channels, time-indexed history, events (markers, blocks, the marker map, conditions), epochs (event averages), montages, baseline rules and run designs (`core/stimulus.py`) |
| `formats/`, `sources/` | Read/write recordings and BIDS datasets (`formats/bids/`); feed file or LSL samples into the engine; send the Experiment tab's triggers (`sources/trigger_outlet.py`) |
| `processing/` | Stateful causal stages, presets, chain validation and frequency response |
| `analysis/` | Raw-signal quality metrics and frozen baseline flags; the response GLM (`analysis/response/`) |
| `classify/` | The model file, windows, features, supported model identifiers, inference and scoring |
| `session/` | Own runtime state, apply commands, publish snapshots, capture a live stream and open datasets for the app |
| `app/` | Qt widgets and pure view models; renders snapshots and submits commands; orders the robotic hand from each snapshot (`app/hand.py`) |
| `fnirs_bci` (its own package) | The robotic hand: finger control over USB serial, and the follower thread that taps the fingers a class stands for. Knows no fNIRS and imports no program module |
| `tools/` (outside `src/`) | Dataset helpers, training and evaluation, Turbo-Satori audits and development diagnostics |

The runtime imports no tools, including from its launchers. The training tools reuse the
runtime's preparation of a recording (`session/preparation.py`, the functions the session itself
calls), its pipeline and its window cutter, so their windows match the app, and test models in a
headless session ([development tools](../development/tools.md#training-and-evaluation)). The installed program wheel includes no tooling. `fnirs_streaming` remains a separate supported
LSL utility package. The standalone `src/scripts/snirf-nirs.py` converter remains a supported headless utility.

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
| `classify` | core, processing, analysis | sklearn, xgboost, joblib; pyriemann only inside `riemann.py` (the `riemann` extra); torch only inside the GRU adapter |
| `session` | core, formats, sources, processing, analysis, classify | — |
| `app` | core, session, `fnirs_bci` (the hand, in `app/hand.py`). Anything else the GUI needs (checks, scores) reaches it through `session.snapshot`, preset editing through `session.presets`, and datasets (listing them, their recordings and models, `nirsight.json`, importing a file) through `session.dataset`, the trigger outlet, `stimulus.json` and the run logs through `session.stimulus`; other files are opened by sending a command with the path | PySide6, pyqtgraph |
| program launchers | runtime layers, never tools | runtime dependencies |

Never: `fnirs_streaming` imports in analysis layers, Qt outside runtime `app/`,
or `tools` imported by any program module. Dataset-specific discovery and demographics live in
`tools/datasets/`; they are not installed with the program.

Tool dependencies are enforced by `tests/tools/test_boundaries.py`:

| Tool layer | May import from tools | Runtime use |
|---|---|---|
| `datasets` | its own modules | Core types and input formats |
| `turbosatori` | datasets and its own modules | Formats and processing being audited; owns TS's `.ntc` export reader |
| `diagnostics` | datasets, turbosatori and its own modules | App/private interfaces and Qt permitted for development reviews |

Launchers resolve dataset rules and choose settings. Tests fit their own small models
(`tests/fnirs_analyses/helpers.py`); shared fixtures are in `tests/conftest.py`. See [tools](../development/tools.md) for commands and dependencies.

## Threads and data flow

```
Source ──poll──> SourceReader thread ──queue──> Session.step() on the SessionRunner thread
                                                 │  raw History, MarkerLog, view Pipeline,
                                                 │  QualityTracker, LiveModel (on a view
                                                 │  tap), Capture
                                                 └─> Snapshot (frozen) ──> runner.latest
GUI thread: QTimer (~10 Hz) reads runner.latest → visible tab.update_view(snapshot)
GUI actions → runner.submit(Command) → applied at the start of the next step
```

- The Response GLM refits on the response tracker's worker thread; it reads append-only Hb
  history views, and the session publishes the latest finished fit. The worker fits at most a third
  of the time, since a fit holds the GIL for much of its run and the GUI would stall.
- Stream discovery runs on a short-lived app daemon thread and emits a frozen result to Qt.
- The robotic hand's serial I/O runs on `fnirs_bci`'s follower thread, started by the first order:
  on each new snapshot the GUI thread hands it the newest prediction's class
  ([robotic hand](specification.md#robotic-hand)) and returns at once.
- The trigger outlet lives on the GUI thread, held by `app/triggers.py` (`Triggers`, passed to
  every tab in `TabContext.triggers`, closed when the app quits): the Experiment tab's 2 ms
  precise timer shows each step and pushes its trigger there
  ([stimulus](specification.md#stimulus)). The session reads the outlet back like any marker
  stream, on its reader thread.
  Opening an already discovered stream uses the GUI thread with the wait cursor, as file opening does.
- `Session` is synchronous and has no threads; tests and batch call `step()` directly with a
  `SyncFeed`.
- Only the session thread changes engine state. The GUI never calls engine methods other than
  `submit()` and reading `latest`.
- `FileSource` transport controls (pause, speed) are thread-safe setters, since the source lives
  on the reader thread.
