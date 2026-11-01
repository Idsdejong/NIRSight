# Program setup

Run commands from the repository root. See [usage](usage.md) for the app and headless
launchers. The [lab environment record](../development/lab-environment.md) separately
preserves the installed versions and verification status recorded on 2026-09-03; that
dated record is not a claim about today's machine.

## Python environment

The project dependencies are declared in `pyproject.toml` and resolved exactly
in `uv.lock`. The environment is recreated with:

```powershell
uv sync --locked
```

## Aurora and LSL

To enable: Aurora → General Settings → Advanced Settings → check "Lab Streaming
Layer". Run `validate_aurora.py` to confirm the stream metadata.

Copy `lsl_api.cfg.example` to `lsl_api.cfg` and fill in both machines' IPs if
multicast discovery fails. Run `check_network.py` to find each machine's IP and
detect virtual adapters that may interfere.

The streaming helpers currently live in `src/fnirs_streaming/`:

```powershell
uv run python src/fnirs_streaming/validate_aurora.py
uv run python src/fnirs_streaming/check_network.py
```

The lab checklist tracks Private-network rules for `Aurora.exe`, `python.exe`, UDP 16571
(discovery), and TCP/UDP 16572–16604 (data). Its recorded status is in the lab record.
