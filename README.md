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

## Data paths

```text
LIVE
  NIRSport2 / WINGS2
          |
          v
  Aurora on acquisition laptop ----> native raw recording (primary backup)
          |
          +---- LSL ----> local record_stream.py ----> .snirf on disk
          |
          +---- LSL over lab LAN ----> Turbo-Satori / MNE-Python on lab PC

REPLAY (no hardware needed)
  .nirs/.snirf file ----> replay_stream.py ----> LSL data + trigger streams
          |
          +---- LSL ----> local scripts
          |
          +---- LSL over lab LAN ----> Turbo-Satori / MNE-Python on lab PC
```

Each LSL consumer subscribes to the stream independently. The live and replay
paths produce an identical LSL stream (same name, type, channel names, sample
rate), so downstream consumers work without reconfiguration regardless of
source. The network stream is not a replacement for Aurora's native raw
recording.

## Triggers

Triggers travel on their own LSL stream next to the data, the usual LSL
convention: type `Markers`, irregular rate, one `int32` channel holding the
trigger value, timestamped with the same clock as the data samples (the replay
and mock streams give a trigger exactly the timestamp of its sample). Values
follow Turbo-Satori: **1 = rest/baseline** (it also ends a task block),
**2–10 = task conditions**. A Homer `.nirs` file keeps condition *k* in column
*k* of its `s` matrix, so the column number is sent unchanged; that is also how
Turbo-Satori's simulation mode reads the file. In S01 run 1, trigger 1 at 0 s
opens the 0–20 s rest block.

Aurora's own trigger stream (name, type, value format) is not documented
publicly and is checked in the [first laboratory check](#first-laboratory-check).
Consumers here find the trigger stream by type, so a different name does not
break them; string markers holding numbers are read too.

## Session order

LSL keeps no history: a reader receives only what is sent after it connects. A
reader that connects late misses trigger 1, and Turbo-Satori and the stream
monitor both take their baseline from it. Start in this order:

1. Aurora acquisition (data streams; no triggers yet).
2. `record_stream.py`, Turbo-Satori and `stream_monitor.py`; check the signal.
3. The stimulus script, which sends trigger 1 (rest) first.

Aurora's native recording keeps everything regardless of order.

`replay_stream.py` and `mock_stream.py` follow the same order. They publish
their streams at once, so readers can connect, print which streams have a reader,
and send nothing until the session starts. `START` chooses when:

- `"enter"` (default): when you press Enter, after starting the readers.
- `"consumers"`: as soon as every stream (data and triggers) has a reader. Use
  it only when one program reads both, such as the monitor alone; Turbo-Satori
  may not read the trigger stream.
- `"now"`: at once, the old behaviour.

## Install

Install [uv](https://docs.astral.sh/uv/) and then run, from the repository root:

```powershell
uv sync --locked
```

`uv` installs the recorded Python version and creates a local `.venv`. Aurora is
a separate application and is not installed into this Python environment.

## Offline finger-tapping classification

The `fnirs_offline` package analyzes the published 25-subject finger-tapping
dataset with subject-level cross-validation. S01--S24 form the normal cohort;
S25 is resampled and reported only as a separate out-of-distribution holdout.
Install the optional analysis dependencies with:

```powershell
uv sync --extra offline
```

The pipeline supports an RBF SVM, XGBoost, and GRU-D. Run individual stages or
the complete experiment from the repository root:

```powershell
uv run fnirs-offline eda --output-dir outputs
uv run fnirs-offline train --output-dir outputs
uv run fnirs-offline eval-s25 --output-dir outputs
uv run fnirs-offline full --output-dir outputs
```

Use `--models svm xgboost` to select models, and `--help` on a subcommand for
the GRU-D epoch, batch-size, device, data-root, and reproducibility options.
Generated models, metrics, tables, and plots are written under `outputs/`, which
is intentionally excluded from version control.

## Test LSL without the instrument

Start a clearly labelled synthetic stream in one terminal:

```powershell
uv run python src/fnirs_streaming/mock_stream.py
```

It also sends a trigger stream: 1 (rest) and 2 (task) alternating every
`TRIGGER_INTERVAL_SECONDS` (20 s; `None` sends none). It waits for Enter before
sending (see [Session order](#session-order)). In a second terminal, discover the
streams and then monitor ten seconds of raw samples, then press Enter in the first:

```powershell
uv run python src/fnirs_streaming/inspect_streams.py
uv run python src/fnirs_streaming/monitor_raw.py
```

Each script has an `EDIT THESE CONSTANTS` section near the top. Change stream
selection, run duration, channel count, or sample rate there; the scripts do not
accept command-line arguments. Stop the mock stream with Ctrl+C.

Run the mock command on one computer and the inspection commands on the other to
test LSL discovery across the lab network. Both computers must be on the same
network, and Windows Firewall must allow the Python process on the private
network.

## Record an LSL stream to disk

Record samples from any LSL stream to a SNIRF file. The recorder uses
streaming-to-disk via HDF5 resizable datasets, so long sessions (30 min – hours)
do not fill memory.

```powershell
uv run python src/fnirs_streaming/record_stream.py
```

Edit the constants at the top of the file to select a specific stream by name or
to set a fixed recording duration. Files are written to `recordings/` (git-ignored).
Stop the recording with Ctrl+C.

If a trigger stream runs on the same host (`RECORD_TRIGGERS`, default on), its
triggers are saved as SNIRF `stim` groups: trigger value *k* in `stim<k>`, onsets
on the same clock as `data1/time`. Converting the recording with
`src/scripts/snirf-nirs.py` therefore gives a `.nirs` file with value *k* in
column *k*, ready for Turbo-Satori's simulation mode and for `replay_stream.py`.

The resulting `.snirf` file is loadable by MNE, Homer3, and other SNIRF tools:

```python
import mne
raw = mne.io.read_raw_snirf("recordings/recording_20260914_120000.snirf")
```

Note: probe geometry (3D optode positions) is not available from the LSL stream.
The file contains channel labels and wavelengths but not spatial positions. Add
those later from Aurora's exported probe file if needed.

## Replay a recorded dataset

Stream a previously recorded Homer `.nirs` file, `.snirf`, or any other
MNE-readable fNIRS file as a live LSL stream. From any consumer's perspective —
Turbo-Satori, local Python scripts — the stream is indistinguishable from
Aurora's live output.

```powershell
uv run python src/fnirs_streaming/replay_stream.py
```

Edit the constants at the top of the file:

- `INPUT_FILE`: path to the recorded file (default: subject S01, run 1, as `.nirs`
  raw intensity)
- `STREAM_NAME`: set to match Aurora's stream name so consumers need no change
- `STREAM_TYPE`: `"NIRS"` (required for Turbo-Satori)
- `START`: when the session starts (default: on Enter, once the readers are
  connected; see [Session order](#session-order))
- `LOOP`: `True` to restart from the beginning when the file ends
- `SEND_TRIGGERS`: `True` to publish the file's triggers on the stream
  `MARKER_STREAM_NAME` (see [Triggers](#triggers)); they repeat with every loop

This enables developing and testing analysis pipelines without the hardware.
To replay a session recorded with `record_stream.py`, convert it to `.nirs` with
`src/scripts/snirf-nirs.py` first; the triggers come along.

## Live plot

Plot one raw channel of the stream while Turbo-Satori reads the same stream;
LSL serves each consumer independently. Start a source in one terminal
(`mock_stream.py` works too if no recording is available):

```powershell
uv run python src/fnirs_streaming/replay_stream.py
```

and the plot in a second terminal:

```powershell
uv run python src/fnirs_analyses/live_plot.py
```

The window scrolls through the last `WINDOW_SECONDS` of raw values, with time in
seconds since the first received sample. Select the stream and the channel (an
index or an exact name such as `"S1_D1 760"`) in the constants at the top of
`live_plot.py`; an unknown channel exits with the list of available names. Close
the window or press Ctrl+C to stop.

## Stream monitor (terminal UI)

An interactive alternative to Turbo-Satori for looking at the stream. With a
source running (as for the live plot), start it in Windows Terminal:

```powershell
uv run python src/fnirs_analyses/stream_monitor.py
```

- **Top line**: stream name, channel count, nominal vs received rate, samples,
  timestamp gaps, whether data is live, paused or stalled, and the last trigger.
- **Left**: the signal (raw intensity or optical density), the wavelengths to
  show, and the source–detector pairs. Type in the filter box to narrow the pair
  list; Space toggles a pair. Each drawn pair shows its plot color, so the list
  is also the legend.
- **Plot**: the selected pairs over a scrolling window, one panel per
  wavelength. Each pair keeps its color in every panel; at most 8 pairs are
  drawn. The x axis is seconds since the monitor received its first sample; the
  y unit is in the title. Raw intensity is the light reaching the detector in
  the device's own units. Its level depends on optode contact, hair,
  source–detector distance and wavelength (850 nm usually reads higher than
  760 nm), so watch how a line changes, not how high it sits. Optical density
  puts every channel on one scale: 0 is the channel's mean over the baseline,
  and positive means more light absorbed. The baseline is the first rest block
  (trigger 1 until the next trigger, as Turbo-Satori does); until one has been
  received it is the first 20 s, as in the dataset paper. When the rest block
  arrives, the optical density history is recomputed. Until then the plot title
  says "no rest trigger received" (or "no trigger stream"); a monitor started
  after trigger 1 keeps the 20 s fallback. Triggers in the window are gray
  vertical lines, labelled at the bottom of the top panel.
- **Table**: raw-intensity last value, mean, SD and coefficient of variation for
  every channel, noisiest first; CV above 10 % is flagged. Enter on a row toggles
  that pair.
- **Triggers**: every trigger received, newest first, with the trigger stream's
  name. Name the values in `TRIGGER_LABELS`, e.g. `{1: "rest"}`.

Keys: `p` pause/resume, `+`/`-` window length (10–300 s), `o` next signal,
`a`/`n` all/no pairs, `/` filter, `q` quit. Stream selection (data and trigger
stream), defaults and trigger labels are the constants at the top of
`stream_monitor.py`.

New signals (HbO/HbR, filtered) are processor classes registered in
`src/fnirs_analyses/realtime/processing.py`; new views are widgets added to
`src/fnirs_analyses/monitor/app.py`. Both module docstrings describe how.

## Stream from Aurora over the network

### Enable LSL in Aurora

Open Aurora, go to **General Settings → Advanced Settings**, and check
**Lab Streaming Layer**. Note the stream name Aurora assigns (visible in the
LSL settings or discoverable with `inspect_streams.py`).

### Diagnose the network environment

```powershell
uv run python src/fnirs_streaming/check_network.py
```

This reports your hostname, IP, detected virtual network adapters (which can
break LSL multicast discovery), and whether `lsl_api.cfg` is configured.

### Validate Aurora's stream

```powershell
uv run python src/fnirs_streaming/validate_aurora.py
```

Checks that the stream looks like a properly configured NIRSport2 output:
NIRS-typed, channel names follow `S#_D# <wavelength>`, sample rate in range,
and data actually flows.

### Configure LSL on receiving machines

If streams are not discovered across machines (common on university networks or
when virtual adapters are present), configure `KnownPeers`:

1. Copy `lsl_api.cfg.example` to `lsl_api.cfg`
2. Uncomment `KnownPeers` and list both machines' IPs
3. Place the file in the repo root (or home directory) on both machines

### Windows Firewall

Allow the following through Windows Firewall on the **Private** network profile:

- `Aurora.exe` (under `%LOCALAPPDATA%\Programs\NIRx\Aurora 2025.2.6`)
- `python.exe` (under `.venv\Scripts\`)
- UDP port 16571 (LSL multicast discovery)
- TCP/UDP ports 16572–16604 (LSL data transfer)

### Troubleshooting

- **No streams found across machines**: Run `check_network.py` on both machines.
  If virtual adapters are listed, disable them or configure `KnownPeers`.
- **Streams found but data doesn't flow**: Check firewall rules for the data
  ports (16572+). Verify both machines are on the same subnet.
- **Intermittent discovery**: Multicast can be unreliable on Wi-Fi. Use
  `KnownPeers` for a reliable fallback.

## First laboratory check

1. Connect the NIRSport2 (directly or through WINGS2) and make a short native
   recording in Aurora.
2. Enable Aurora's LSL output and start acquisition.
3. Run `uv run python src/fnirs_streaming/inspect_streams.py` on the acquisition laptop.
4. Run the same command on the lab PC.
5. Copy the reported stream name or source ID into the constants at the top of
   `monitor_raw.py`, run it, and verify the advertised rate, received rate,
   channel count, timestamp gaps, and value ranges.
6. Send a few triggers to Aurora and check, with `inspect_streams.py`, whether
   Aurora publishes them as an LSL stream: note its name, type and data type.
   Set `MARKER_STREAM_NAME`/`MARKER_STREAM_TYPE` in `stream_monitor.py` and
   `record_stream.py` if they differ, and `MARKER_STREAM_NAME` in
   `replay_stream.py` to Aurora's name so replays look the same. Then check
   that Turbo-Satori shows the triggers of a `replay_stream.py` replay.

The actual Aurora stream identifiers and channel metadata must be observed
before application-specific receiving or MNE conversion code is added.

## Repository policy

Do not commit participant data, raw recordings, generated analysis output,
credentials, or complete device serial numbers. Small synthetic test fixtures
are allowed. Aurora and Turbo-Satori installers and licences are not part of
this repository.

The installed and experimentally verified environment is recorded in
[`setup.md`](setup.md).
