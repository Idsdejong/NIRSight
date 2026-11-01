# Lab environment record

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

Repeatable environment setup is in [program setup](../program/setup.md#python-environment).

## Aurora LSL configuration

| Item | Recorded state |
|---|---|
| LSL enabled in Aurora | Not yet verified |
| Aurora stream name | Not yet observed |
| Aurora stream type | Expected: `NIRS` |
| Aurora source ID | Not yet observed |

The Aurora activation procedure is in [program setup](../program/setup.md#aurora-and-lsl).

## Network configuration

| Item | Recorded state |
|---|---|
| `lsl_api.cfg` | Not yet created |
| `KnownPeers` | Not yet configured |
| Acquisition laptop IP | Not yet recorded |
| Lab PC IP | Not yet recorded |

The fallback peer configuration procedure is in [program setup](../program/setup.md#aurora-and-lsl).

## Windows Firewall

| Rule | Recorded state |
|---|---|
| Aurora.exe allowed (Private) | Not yet configured |
| python.exe allowed (Private) | Not yet configured |
| UDP 16571 (LSL discovery) | Not yet configured |
| TCP/UDP 16572–16604 (LSL data) | Not yet configured |

## Verified streaming results

_To be filled after hardware verification._
