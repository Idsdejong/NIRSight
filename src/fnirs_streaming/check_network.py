"""Diagnose the local network environment for LSL cross-machine streaming."""

from __future__ import annotations

import json
import re
import socket
from pathlib import Path

from mne_lsl.lsl import resolve_streams

# Substrings that identify virtual network adapters known to absorb multicast.
_VIRTUAL_ADAPTER_PATTERNS: tuple[str, ...] = (
    "hyper-v",
    "vethernet",
    "virtualbox",
    "vboxnet",
    "docker",
    "wsl",
    "vmware",
    "vmnet",
)

LSL_DISCOVERY_TIMEOUT_SECONDS = 2.0


def is_virtual_adapter(name: str) -> bool:
    """Return True if *name* looks like a virtual network adapter."""
    lower = name.lower()
    return any(pattern in lower for pattern in _VIRTUAL_ADAPTER_PATTERNS)


def _get_interfaces() -> list[dict[str, str | bool]]:
    """List network interfaces with their IPs via ``socket.getaddrinfo``."""
    interfaces: list[dict[str, str | bool]] = []
    seen: set[str] = set()
    hostname = socket.gethostname()
    for family, _type, _proto, _canon, sockaddr in socket.getaddrinfo(
        hostname, None, socket.AF_INET, socket.SOCK_DGRAM
    ):
        ip = sockaddr[0]
        if ip in seen:
            continue
        seen.add(ip)
        interfaces.append({"ip": ip, "family": "IPv4"})

    return interfaces


def _find_lsl_config() -> dict[str, str | bool | None]:
    """Check whether lsl_api.cfg exists and contains KnownPeers."""
    search_dirs = [Path.cwd(), Path.home()]
    for directory in search_dirs:
        path = directory / "lsl_api.cfg"
        if path.is_file():
            text = path.read_text(encoding="utf-8", errors="replace")
            has_known_peers = bool(
                re.search(r"^\s*KnownPeers\s*=", text, re.MULTILINE)
            )
            return {
                "path": str(path),
                "exists": True,
                "known_peers_configured": has_known_peers,
            }
    return {
        "path": None,
        "exists": False,
        "known_peers_configured": False,
        "searched": [str(d / "lsl_api.cfg") for d in search_dirs],
    }


def _discover_streams() -> list[str]:
    """Run a quick LSL discovery and return stream names."""
    streams = resolve_streams(timeout=LSL_DISCOVERY_TIMEOUT_SECONDS)
    return [s.name for s in streams]


def main() -> int:
    hostname = socket.gethostname()

    # Primary IP: connect to a public DNS address (no traffic sent) to find
    # the default route's local IP.
    primary_ip: str | None = None
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            primary_ip = sock.getsockname()[0]
    except OSError:
        pass

    interfaces = _get_interfaces()

    # Try to identify virtual adapters via Windows ``ipconfig`` output.
    virtual_warnings: list[str] = []
    try:
        import subprocess

        result = subprocess.run(
            ["ipconfig", "/all"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        current_adapter = ""
        for line in result.stdout.splitlines():
            stripped = line.strip()
            # Adapter header lines are not indented and end with ":"
            if not line.startswith(" ") and stripped.endswith(":"):
                current_adapter = stripped.rstrip(":")
            if current_adapter and is_virtual_adapter(current_adapter):
                if "IPv4 Address" in stripped or "Autoconfiguration" in stripped:
                    virtual_warnings.append(current_adapter)
                    current_adapter = ""  # only warn once per adapter
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass

    lsl_config = _find_lsl_config()
    discovered = _discover_streams()

    report = {
        "hostname": hostname,
        "primary_ip": primary_ip,
        "interfaces": interfaces,
        "virtual_adapter_warnings": sorted(set(virtual_warnings)),
        "lsl_config": lsl_config,
        "lsl_streams_visible_now": discovered,
    }
    print(json.dumps(report, indent=2, sort_keys=True))

    if virtual_warnings:
        print(
            "\nWARNING: Virtual network adapters detected. These can absorb "
            "UDP multicast and prevent LSL stream discovery. If streams are "
            "not found across machines, disable the virtual adapter or "
            "configure KnownPeers in lsl_api.cfg.",
            flush=True,
        )
    if not lsl_config["exists"]:
        print(
            "\nNOTE: No lsl_api.cfg found. Copy lsl_api.cfg.example to "
            "lsl_api.cfg and add KnownPeers if multicast discovery fails.",
            flush=True,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
