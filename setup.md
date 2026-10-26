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

## Aurora LSL configuration

| Item | Recorded state |
|---|---|
| LSL enabled in Aurora | Not yet verified |
| Aurora stream name | Not yet observed |
| Aurora stream type | Expected: `NIRS` |
| Aurora source ID | Not yet observed |

To enable: Aurora → General Settings → Advanced Settings → check "Lab Streaming
Layer". Run `validate_aurora.py` to confirm the stream metadata.

## Network configuration

| Item | Recorded state |
|---|---|
| `lsl_api.cfg` | Not yet created |
| `KnownPeers` | Not yet configured |
| Acquisition laptop IP | Not yet recorded |
| Lab PC IP | Not yet recorded |

Copy `lsl_api.cfg.example` to `lsl_api.cfg` and fill in both machines' IPs if
multicast discovery fails. Run `check_network.py` to find each machine's IP and
detect virtual adapters that may interfere.

## Windows Firewall

| Rule | Recorded state |
|---|---|
| Aurora.exe allowed (Private) | Not yet configured |
| python.exe allowed (Private) | Not yet configured |
| UDP 16571 (LSL discovery) | Not yet configured |
| TCP/UDP 16572–16604 (LSL data) | Not yet configured |

## Verified streaming results

_To be filled after hardware verification._
