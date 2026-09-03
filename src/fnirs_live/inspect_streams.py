"""Discover LSL streams without transforming their samples."""

from __future__ import annotations

import argparse
import json

from mne_lsl.lsl import StreamInlet, resolve_streams

from fnirs_live.stream_info import stream_summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timeout", type=float, default=3.0, help="Discovery timeout in seconds")
    parser.add_argument("--name", help="Only report streams with this exact name")
    parser.add_argument("--type", dest="stype", help="Only report streams with this exact type")
    parser.add_argument("--source-id", help="Only report this exact source ID")
    parser.add_argument(
        "--full",
        action="store_true",
        help="Connect briefly to retrieve extended channel metadata",
    )
    parser.add_argument(
        "--xml",
        action="store_true",
        help="Include the complete LSL StreamInfo XML (use with --full when possible)",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    streams = resolve_streams(
        timeout=args.timeout,
        name=args.name,
        stype=args.stype,
        source_id=args.source_id,
    )

    reports = []
    for resolved in streams:
        info = resolved
        metadata_error = None
        if args.full:
            inlet = StreamInlet(resolved, max_buffered=1)
            try:
                inlet.open_stream(timeout=args.timeout)
                info = inlet.get_sinfo(timeout=args.timeout)
            except RuntimeError as error:
                metadata_error = str(error)
            finally:
                inlet.close_stream()

        report = stream_summary(info)
        if metadata_error is not None:
            report["metadata_error"] = metadata_error
        if args.xml:
            report["xml"] = info.as_xml
        reports.append(report)

    print(json.dumps(reports, indent=2, sort_keys=True))
    return 0 if reports else 1


if __name__ == "__main__":
    raise SystemExit(main())
