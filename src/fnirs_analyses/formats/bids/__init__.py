"""BIDS datasets: read a recording with its BIDS files, and write datasets and recordings.

Only NIRS, and only the BIDS files the program reads or must write; no MNE. Uses ``core``, the
SNIRF and ``.nirs`` formats and the standard library.

- ``paths``: file names, the dataset root, new run numbers, capture paths, ``find_sidecar``.
- ``read``: ``read_bids_recording``.
- ``write``: ``create_dataset``, ``import_recording``, ``finalize_capture``,
  ``complete_recording``.
- ``tsv``: reading and writing BIDS TSV files.
"""
