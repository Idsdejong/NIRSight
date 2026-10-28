# fNIRS concentration

Python tools for a NIRx NIRSport2/Aurora fNIRS setup: LSL streaming and analysis.

| Package in `src/` | What it is |
|---|---|
| `fnirs_streaming` | LSL transport tools: inspect and validate the Aurora stream, record it to SNIRF, and replay a file or a mock stream over LSL. |
| `fnirs_analyses` | A Qt app and headless tools to view fNIRS signals and run classifiers live. Being rebuilt; see [src/fnirs_analyses/docs/plan.md](src/fnirs_analyses/docs/plan.md). |
| `fnirs_offline` | **Deprecated.** The earlier offline analysis, kept for reference; nothing new uses it. |

Set up the environment with `uv sync --locked` (details in [setup.md](setup.md)), then:

```powershell
uv run pytest
uv run ruff check .
```

To train a classifier bundle, edit the constants at the top of
`src/fnirs_analyses/train_bundle.py` (`FILES`, `SCHEME`, `MODEL_KIND`, `BASELINE`, `WINDOW`,
`OUTPUT`) and run it. By default it trains LDA rest vs tapping on S01R1 and saves it to
`bundles/s01r1_lda_rest_vs_tapping/` (git-ignored). The accuracy it prints is in-sample, not a
test score.

```powershell
uv run python src/fnirs_analyses/train_bundle.py
```

To replay a recording through the `fnirs_analyses` engine without a GUI, edit the constants at the
top of `src/fnirs_analyses/replay_headless.py` (`FILE`, `BUNDLE`, `PROTOCOL`, `BASELINE`, `SPEED`)
and run it. By default it replays S01R2 with that bundle; set `BUNDLE = None` for no model.

```powershell
uv run python src/fnirs_analyses/replay_headless.py
```

It prints the session's messages and one status line a second (time, state, backlog, baseline,
quality flags, latest trigger), and exits when the replay ends. With a bundle the line also shows
the model: `warming up, first prediction at 30.0 s` at first, then the prediction
(`tapping P 1.00 since 213.0 s`), the balanced accuracy against chance with the scored seconds,
and the blocks right.

To watch the classification live in the Qt app, edit the constants at the top of
`src/fnirs_analyses/analyses_app.py` (`FILE`, `PROTOCOL`, `BASELINE`, `BUNDLE`, `SPEED`) and run
it. By default it replays S01R2 at real time with the bundle above and opens on the Classify tab.

```powershell
uv run python src/fnirs_analyses/analyses_app.py
```

The header shows the source and protocol, the view preset, and the replay controls (pause,
restart, speed, position). Drag the position bar to move in time: forward computes every sample up
to the target fast, back starts the replay again up to the target, so nothing after it is known. The Classify tab shows the prediction now with the expected class, the bundle checks,
the last 2 minutes as a strip of predicted and expected classes, and the scores so far. Without
triggers or a protocol there is nothing to score against, so the strip shows the moment each
prediction refers to and its confidence, and the Behaviour section gives switches per minute, hold
times and the uncertain share per class. Load another bundle from its sidebar.

The Session tab shows what the source provides and opens another recording (the protocol,
baseline rule, view preset and bundle carry over); its protocol and baseline rule apply at once.
Protocols are edited there too: change names, roles, durations and groups in the table (a valid
edit applies at once), or create one with New, and Save or Save as… writes it to `protocols/`. The bar at the bottom shows the session's newest message. The other tabs say what
they will show and in which milestone.
