# fNIRS system setup

This file records installed or experimentally verified state for replication
and later Methods reporting. It does not describe planned work.

Last updated: 2026-09-03

## Acquisition device

| Item | Recorded state |
|---|---|
| Operating system | Windows 11, build 26200 |
| fNIRS hardware | NIRx NIRSport2 available; connection not yet tested |
| Wireless interface | NIRxWINGS2 available; connection not yet tested |
| Acquisition software | NIRx Aurora 2025.2.6 installed |
| Python | 3.14.4 |
| `uv` | 0.11.17 |

Aurora is installed per-user under
`%LOCALAPPDATA%\Programs\NIRx\Aurora 2025.2.6`. NIRStar is not part of the
current setup.

## Python environment

The project dependencies are declared in `pyproject.toml` and resolved exactly
in `uv.lock`. The environment is recreated with:

```powershell
uv sync --locked
```
