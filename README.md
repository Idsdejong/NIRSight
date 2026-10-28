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
