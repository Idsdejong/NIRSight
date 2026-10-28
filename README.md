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

To replay a recording through the `fnirs_analyses` engine without a GUI, edit the constants at the
top of `src/fnirs_analyses/replay_headless.py` (`FILE`, `PROTOCOL`, `BASELINE`, `SPEED`) and run:

```powershell
uv run python src/fnirs_analyses/replay_headless.py
```

It prints the session's messages and one status line a second (time, state, backlog, baseline,
quality flags, latest trigger), and exits when the replay ends.
