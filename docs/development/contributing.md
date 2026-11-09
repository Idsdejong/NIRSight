# Contributing

Working rules for the Qt app, engine and associated tools. Read [program specifications](../program/specification.md),
[architecture and layers](../program/architecture.md), [methods](../program/methods.md),
[UI behavior](../program/ui.md), and the [roadmap](roadmap.md) as the task needs.

## Hard rules

- **No `fnirs_streaming`.** Don't import from it and don't copy code from it, models included.
- **Data:** develop and replay with
  `data/raw/NIRS-FingerTappingDataset_Published2025/S01/S01R1_TRIM.nirs` (S01R2 to test a model
  trained on R1), imported into a dataset under `data/bids/`. **Never S25.** Never commit data:
  originals under `data/raw/`, datasets (their recordings, captures, models and `nirsight.json`)
  under `data/bids/`, and `outputs/` are all ignored.
- **Data-agnostic.** The engine and the app know marker values only. Names such as rest, thumb or
  tapping come from the dataset's marker map (the session settings; `finger_tapping.MARKERS` for
  the published set); dataset rules live in `tools/datasets/`. A test fails on
  dataset words in runtime modules outside the supported launchers. Tool libraries receive
  explicit runs and tasks; dataset-specific launchers and audit harnesses live in `tools/`.
- **Causal.** The output for sample *t* depends only on input up to *t*, whatever the chunking.
  Every stage, every feature path and `LiveModel` gets a chunk-invariance test
  (`assert_chunk_invariant`). Batch and live share code, so their numbers match exactly.
- **NaN means "no value yet"** (before the baseline is complete, a missing channel). Never fill
  with 0. Before the first finite sample a filter outputs NaN. The one exception: the per-sample
  methods (`processing/per_sample.py`) output 0 before the baseline ends, because TS does
  (causality rule 4).
- **The Turbo-Satori name** appears in code and the GUI only where we follow TS and our own
  method differs (method `ts_implementation`, module `<kind>_ts_implementation.py`) and for TS's
  preset (`TS_INSPIRED`). TS's only algorithm for a kind is its `standard` method with a plain
  name; only the docs say it is TS's. No `processing/ts/` directory.
- **Don't guess Turbo-Satori.** If behaviour depends on how TS does something and the
  [program method rules](../program/methods.md#method-rules) do not say, ask the user.
  Record the evidence in [TS replication](turbosatori/replication.md), then update the adopted
  program method and decision when settled. Until then the method is a placeholder.
  - A method that follows TS reproduces TS's deliberate behaviour, float32 settings and odd
    constants included. Where TS's code shows nothing, it uses the published default and lists it in
    the method's `assumed`. Something that looks like a TS bug: ask the user; a bug is reproduced
    only as a separate method the user asks for.
  - Its status says how far it is checked: `placeholder`, `unverified` (written from "Method
    rules"), `verified` (a `data` test against a TS export in `data/raw/comparison-data/`).
  - The per-sample methods import only `processing.base`, `processing.params` and
    `processing.per_sample` within `processing` (`test_layers.py` checks it).
- **Layers.** Import only along the layer table in `docs/program/architecture.md`. `tests/fnirs_analyses/test_layers.py`
  enforces it. Qt only in runtime `app/` and development `tools/diagnostics/`. Dataset helpers are imported
  by tool launchers. No program module,
  including its launchers, may import `tools`. Tool layers are checked by `tests/tools/test_boundaries.py`.

## Design for change

- **Extension points are registries:** plain module-level dicts from name to factory (`STAGES`,
  `FEATURES`, `TABS`). Adding a kind is one function or class, one entry and one test. Recipes
  are below.
- **Small interfaces.** A `Protocol` class or an ABC appears only when a second implementation
  exists. Prefer functions over classes when there is no state.
- **Pure core, state at the edges.**
  - Computations (features, scores, quality metrics, view models) are pure functions of arrays and
    frozen dataclasses.
  - State lives in a few owners: `History`, the pipeline stages, `QualityTracker`, `LiveModel`,
    `Session`.
- **Data in, data out.**
  - Settings, models, the marker map and snapshots are frozen dataclasses with explicit
    `to_dict()`/`from_dict()`.
  - Each JSON file has `format` and `version` fields, and a loader rejects unknown versions with a
    clear message. Don't pickle settings.
- **One thread owns the engine.**
  - `Session.step()` runs on the runner thread; the GUI only calls `runner.submit(command)` and
    reads `runner.latest`.
  - Histories are append-only, so snapshots can hold views instead of copies.
  - Other threads: `SourceReader`, the response tracker's GLM worker (it reads append-only
    history views and publishes finished fits) and the app's short-lived stream discovery worker.
- **Inject time.** Code that reads a clock takes `clock: Callable[[], float] = time.monotonic`.
  Tests pass a fake.
- **Keep modules focused.**
  - Around 300 lines is a signal to split a module.
  - A function that needs a comment to separate its steps should be several functions.
- **Changing a public interface:** update its callers, its tests and the relevant program specification or format document in the same commit.

## Code style

The existing package is the reference, e.g. `processing/filters.py` and `session/session.py`.

- `from __future__ import annotations` in every module. Type hints on every signature.
  `collections.abc` types for parameters (`Sequence`, `Mapping`), concrete types for returns.
- **Docstrings:**
  - Every module says what it is for and how to extend it, if it is an extension point.
  - Every public class and function has one: what it returns, array shapes and units. Write
    "Return …", not "This function returns …".
- **Comments:** explain why, not what. No commented-out code. No `TODO` without a `docs/development/plans/implementation.md` task.
- **Names:** full words (`window_seconds`, not `win_s`). Units in the name when the type doesn't
  say: `_seconds`, `_hz`, `_mm`, `_um` (µM), `_percent`. Sample rate is `sfreq`.
- **Arrays:**
  - Time is `(n,)` float64, in seconds on the session axis. Values are `(n, n_channels)` float64,
    with the channel order given by a `list[ChannelInfo]` passed alongside.
  - Vectorise with numpy; no per-sample Python loops in processing.
  - Don't mutate input arrays.
- **Dataclasses:** `@dataclass(frozen=True, slots=True)` unless there is a reason not to. No
  mutable defaults (`field(default_factory=…)`).
- **Errors:**
  - Raise `ValueError` or `RuntimeError` with a message that says what is wrong and what to do
    ("Wavelength 780 nm has no extinction coefficients; add it to PRAHL in beer_lambert.py").
  - Don't catch broad exceptions except at a thread or UI boundary, where the error goes to the
    status and the UI.
- **Output:** use `logging.getLogger(__name__)` in library code; `print` only in launchers.
- **Launchers** follow the repo convention: a module docstring, an `# EDIT THESE CONSTANTS` block,
  no command-line arguments, and `main() -> int` with `raise SystemExit(main())`. Launchers stay
  thin; runtime logic lives in the program package and tooling orchestration in its tool package.
- **Naming:** don't name a module after a stdlib or third-party module (`io`, `signal`, `types`,
  `queue`, `sklearn`). Run tool launchers as `uv run python -m tools.<category>.<launcher>` from the repository root.
  Supported program script commands retain their documented paths.
- **Randomness:** explicit seeds, passed in. No global RNG state.
- **Text:** use the real characters: µM, –, ·, ×.

## Qt (`app/` only)

- Widgets render a view model and send commands. They hold no engine state and compute nothing
  beyond layout.
- View models live in `app/views/`, without Qt imports: pure functions from a snapshot to a
  frozen view, with all strings and numbers formatted there. Test them without Qt.
- Colors, fonts and sizes come from `app/theme.py`. Status colors only with an icon and words.
- Only the visible tab updates on a snapshot tick. Long work never runs on the GUI thread.
- Follow `docs/program/ui.md`'s text conventions: a marker name sits next to its raw value (`3 · thumb`),
  unknown values show `–`, and a short muted line says why something is off.

## Tests

- `tests/fnirs_analyses/` mirrors the runtime package (`core/test_history.py`, …);
  `tests/tools/` mirrors tooling. Shared fixtures are in `tests/conftest.py`. One test file per
  module; arrange, act, assert, as in the existing tests.
- Shared helpers: `from tests.fnirs_analyses import helpers`. A new top-level module or
  subpackage needs a row in `ALLOWED` in `test_layers.py`, and in `docs/program/architecture.md`'s layer table.
- Synthetic data by default (`helpers.synthetic_recording`). Tests that need the dataset are
  marked `@pytest.mark.data` and skip when it is missing; CI has no data. Qt tests are marked
  `qt` and run offscreen; LSL tests are marked `lsl`.
- Every bug fix starts with a failing test.
- Numbers from the reference run ([reference-run report](experiments/reference-run.md)) are regression tests once our pipeline
  produces them. When a deliberate change moves them, update the test and the report together.

Commands:

```powershell
uv run ruff check .
uv run ruff format <the files you changed>
uv run pytest tests -m "not data"
uv run pytest tests
```

The formatter runs only on files you changed, so other packages don't get
reformatted. The last command runs everything, including the `data` tests.

## Recipes

- **Processing method:** a `Stage` (a class with `output_channels`, `output_unit` and
  `process`, or a function returning one) in `processing/`; a
  params dataclass whose fields have defaults and `param(...)` metadata and whose `__post_init__`
  calls `check_params`; a `Method` (label, params, factory, status, source, assumed parts, gain
  for a linear filter); an entry in its kind's methods in `registry.py`. A new kind is a
  `StageKind` entry in `STAGES` (label, domains, what it converts to). Data the stage can't
  handle raises `StageUnavailable` from its constructor. Tests: chunk invariance, NaN prefix (or
  the per-sample zeros), known response; a method that follows TS also gets a `data` test against
  its export.
- **Feature:** a function `(times (n,), values (n, c)) -> (c,)` per window in
  `classify/features.py` and an entry in `FEATURES`. Tests: a known ramp or constant; the names.
- **Quality metric:** a pure function of one window in `analysis/quality.py`, a field in
  `QualityMetrics` and a line in `measure_quality()`; then a column in the snapshot and the Quality
  view. Tests: a known signal; a NaN channel gives NaN.
- **File format:** a reader in `formats/` returning a `Recording`; register its extension in
  `formats/__init__.py`. Tests: a tiny file written in `tmp_path`.
- **BIDS file:** read it in `formats/bids/read.py` through `find_sidecar` (the first applicable
  file walking up wins), and write it in `complete_recording` only when none applies, never
  replacing one. Tests: a round trip in a temporary dataset, and the validator test still finds
  no errors.
- **Source kind:** a frozen spec in `session/factory.py`, a member of `SourceSpec` and a `case`
  in `open_session`; a live kind is captured into its recording (`open_capture`). Tests: the
  factory, and a replay of what it captured.
- **Tab:** a view-model function in `app/views/` (a package with a module per card for a large
  tab), a `Tab` subclass in `app/tabs/` built from a `TabContext` (`page_layout` gives the
  sidebar and the scrolling main column), and an entry in `TABS`. Tests: the view model for its
  states, plus a `qt` smoke test.
- **Command:** a frozen dataclass in `session/commands.py`, a member of `Command`, and a `case`
  in `Session._apply()`.

## Working with Claude Code

- One `docs/development/plans/implementation.md` task per session. For tasks marked **interface**, propose the signatures in plan
  mode before writing code.
- Before finishing:
  - run ruff and the tests;
  - tick the task in `docs/development/plans/implementation.md`;
  - update the relevant program specification or format document if behaviour or a format changed;
  - update the README if something user-visible changed.
- Commit only when the user asks. Messages are in the repo's style: imperative, sentence case, no
  prefix ("Add the window grid and feature extraction").
- Keep diffs to the task. Note unrelated problems as new `docs/development/plans/implementation.md` tasks; don't fix them on the side.

## How to work through this plan

1. Start a session with: *"Do task M1.2 from `docs/development/plans/implementation.md`."* Claude Code reads
   [package instructions](../../src/fnirs_analyses/CLAUDE.md) automatically once it opens a file in the package; the task names
   the spec sections to read.
2. For tasks that add or change an interface (marked **interface**), use plan mode first and agree
   on the signatures before code is written.
3. If a task needs Turbo-Satori behaviour that isn't in [program method rules](../program/methods.md#method-rules), stop and ask the user
   rather than guess.
4. Done means the [definition of done](#definition-of-done) holds.

## Definition of done

For every task:

1. Code and tests; `uv run ruff check .` and `uv run pytest` pass. Run the `data` tests locally;
   CI skips them.
2. Every public module, class and function has a docstring; units are in names or docstrings.
3. Behaviour or format changed → the relevant program document updated in the same commit. New launcher or user-visible
   change → README updated.
4. The task is ticked in [the implementation plan](plans/implementation.md), with a one-line note if something was decided or deferred.
5. Ready as one commit (made when the user asks), message in the repo's style: imperative,
   sentence case, no prefix, no period ("Add the window grid and feature extraction").

## Documentation ownership

- `docs/program/`: current behavior, specifications, architecture, methods, formats and accepted
  decisions. A planned feature is linked to its development plan and clearly marked unimplemented.
- `docs/development/`: tools (including training and batch), dataset rules, experiments, TS
  replication evidence, roadmap, plans and reviews. A record gives its inputs, settings, the
  commit it ran at, a reproducible command, outputs, measurements, uncertainty and validation
  limits.
- Put datasets (recordings, models) under `data/bids/` and bulk output under `outputs/`, both ignored;
  keep the explanatory reports and reproducible tool code versioned. Link between a result,
  decision and specification rather than maintaining competing accounts of the same rule.
- The code separation is implemented. Tools depend on the runtime;
  runtime imports of tools are forbidden, including in launchers. Shared runtime algorithms are
  not copied. The installed wheel excludes tools; tooling-only dependencies belong in the
  `tools` dependency group, included by `dev`.
- Update commands and relative links when a file moves.
- **Docs describe the current state; git keeps the history.** A rerun overwrites its record's
  numbers. Delete what no longer holds instead of marking it: no "superseded", "formerly",
  "historical" or old → new notes, and no dated logs of past results.
- **One home per number.** A measured number lives in its experiment record. Other documents
  (the paper plan, the evidence map, limitations) state the claim and link to the record instead
  of copying the number. The paper takes its numbers from the generated `.tex`.
