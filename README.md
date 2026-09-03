# NIRSport2 live acquisition

This repository contains the reproducible Python foundation for receiving and
checking live fNIRS data from a NIRx NIRSport2 system. NIRx Aurora runs on the
acquisition laptop, controls the instrument, and remains responsible for saving
the native raw recording.

The Python tools in this repository currently validate the Lab Streaming Layer
(LSL) connection. They do not yet convert optical intensity to HbO/HbR or perform
online physiological analysis.

## Current status

- Target hardware: NIRSport2, with NIRxWINGS2 available for wireless operation.
- Acquisition software: Aurora 2025.2.6 on Windows.
- The local Python environment and synthetic LSL tools are reproducible with
  `uv.lock`.
- Connection to the NIRSport2, Aurora recording, Aurora's LSL stream metadata,
  and transfer to the lab PC have not yet been verified in the laboratory.

## Intended data path

```text
NIRSport2 / WINGS2
        |
        v
Aurora on acquisition laptop ----> native raw recording (primary backup)
        |
        +---- LSL ----> local MNE-Python process
        |
        +---- LSL over lab LAN ----> Turbo-Satori and MNE-Python on lab PC
```

Each LSL consumer subscribes to the Aurora stream independently. The network
stream is not a replacement for Aurora's native raw recording.

## Install

Install [uv](https://docs.astral.sh/uv/) and then run, from the repository root:

```powershell
uv sync --locked
```

`uv` installs the recorded Python version and creates a local `.venv`. Aurora is
a separate application and is not installed into this Python environment.

## Test LSL without the instrument

Start a clearly labelled synthetic stream in one terminal:

```powershell
uv run fnirs-lsl-mock --duration 60
```

In a second terminal, discover the stream and then monitor ten seconds of raw
samples:

```powershell
uv run fnirs-lsl-inspect
uv run fnirs-lsl-monitor --name fnirs-live-mock --duration 10
```

Run the mock command on one computer and the inspection commands on the other to
test LSL discovery across the lab network. Both computers must be on the same
network, and Windows Firewall must allow the Python process on the private
network.

## First laboratory check

1. Connect the NIRSport2 (directly or through WINGS2) and make a short native
   recording in Aurora.
2. Enable Aurora's LSL output and start acquisition.
3. Run `uv run fnirs-lsl-inspect --full` on the acquisition laptop.
4. Run the same command on the lab PC.
5. Use the reported stream name or source ID with `fnirs-lsl-monitor` and verify
   the advertised rate, received rate, channel count, timestamp gaps, and value
   ranges.

The actual Aurora stream identifiers and channel metadata must be observed
before application-specific receiving or MNE conversion code is added.

## Repository policy

Do not commit participant data, raw recordings, generated analysis output,
credentials, or complete device serial numbers. Small synthetic test fixtures
are allowed. Aurora and Turbo-Satori installers and licences are not part of
this repository.

The installed and experimentally verified environment is recorded in
[`setup.md`](setup.md).
