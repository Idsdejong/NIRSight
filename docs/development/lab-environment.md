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
| LSL enabled in Aurora | Verified 2026-11-17 |
| Aurora stream name | `Aurora` |
| Aurora stream type | `NIRS` |
| Aurora source ID | `Aurora_data_2119_0302_A` (the device serial) |

The Aurora activation procedure is in [program setup](../program/setup.md#aurora-and-lsl).

### First ten minutes with the device

1. Aurora in preview with LSL on. Set `INCLUDE_XML = True` in
   `src/fnirs_streaming/inspect_streams.py`, run it, and paste the `Aurora` stream's output
   under [Verified streaming results](#verified-streaming-results): its name, type, source ID,
   column count and channel labels.
2. Check the labels against what the program reads (done for Aurora 2025.2.6, see below). If a
   later version changes them, Connect says the capture can't be made, and Aurora's own file
   holds the data until `described_names` in `src/fnirs_analyses/sources/lsl.py` reads them.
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

Observed on 2026-11-17: Aurora 2025.2.6, NIRSport2 serial `2119_0302_A`, 8 sources × 8
detectors, 20 channels, on the same computer as the program.

| Stream | Type | Columns | Format | Rate | Source ID |
|---|---|---|---|---|---|
| `Aurora` | `NIRS` | 81 | float32 | 10.1725 Hz | `Aurora_data_2119_0302_A` |
| `NIRStarTriggers` | `Triggers` | 2 | float32 | irregular | `Aurora_triggers_2119_0302_A` |

- `NIRStarTriggers` exists as soon as Aurora runs; `Aurora` only once the device streams.
- `Aurora`'s columns: `frame` (type `nirs_frame`), then the 20 channels at 760 nm, at 850 nm, as
  HbO and as HbR (types `nirs_raw` in V, `nirs_hbo` and `nirs_hbr` in mmol/L).
- Labels are `<source>-<detector>:<channel>`, e.g. `1-1:1`, the same in all four blocks. The
  wavelength is only in each channel's metadata (`<wavelength>760.000000</wavelength>`), beside a
  `custom_name` (`S1-D1`), the inter-optode distance and positions. The program builds its names
  from this (`described_names` in `src/fnirs_analyses/sources/lsl.py`) and reads the 40 raw
  columns.
- The description also holds the montage (optode positions) and Aurora's demographics fields.
