"""Discover LSL streams without transforming their samples."""

from __future__ import annotations

import json

from mne_lsl.lsl import StreamInlet, resolve_streams

from fnirs_streaming.stream_info import stream_summary

# EDIT THESE CONSTANTS
DISCOVERY_TIMEOUT_SECONDS = 3.0
STREAM_NAME = None
STREAM_TYPE = None
SOURCE_ID = None
GET_FULL_METADATA = True
INCLUDE_XML = False


def main() -> int:
    streams = resolve_streams(
        timeout=DISCOVERY_TIMEOUT_SECONDS,
        name=STREAM_NAME,
        stype=STREAM_TYPE,
        source_id=SOURCE_ID,
    )

    reports = []
    for resolved in streams:
        info = resolved
        metadata_error = None
        if GET_FULL_METADATA:
            inlet = StreamInlet(resolved, max_buffered=1)
            try:
                inlet.open_stream(timeout=DISCOVERY_TIMEOUT_SECONDS)
                info = inlet.get_sinfo(timeout=DISCOVERY_TIMEOUT_SECONDS)
            except RuntimeError as error:
                metadata_error = str(error)
            finally:
                inlet.close_stream()

        report = stream_summary(info)
        if metadata_error is not None:
            report["metadata_error"] = metadata_error
        if INCLUDE_XML:
            report["xml"] = info.as_xml
        reports.append(report)

    print(json.dumps(reports, indent=2, sort_keys=True))
    return 0 if reports else 1


if __name__ == "__main__":
    raise SystemExit(main())
