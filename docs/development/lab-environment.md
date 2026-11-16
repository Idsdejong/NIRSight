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

### First ten minutes with the device

1. Aurora in preview with LSL on. Set `INCLUDE_XML = True` in
   `src/fnirs_streaming/inspect_streams.py`, run it, and paste the `Aurora` stream's output
   under [Verified streaming results](#verified-streaming-results): its name, type, source ID,
   column count and channel labels.
2. Check the labels against what the program reads: a pair and a wavelength such as `S1_D1 760`,
   `S1-D1:760` or `S1 - D1 760` (`_CHANNEL_NAME` in `src/fnirs_analyses/core/channels.py`).
   If they don't parse, add the spelling there and set `LABEL` and `FRAME_LABEL` in
   `src/fnirs_streaming/replay_stream.py` to the same, with a test for each. Until then, Connect
   says the capture can't be made, and Aurora's own file holds the data.
3. Then the [recording checklist](../program/usage.md#experiment).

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
