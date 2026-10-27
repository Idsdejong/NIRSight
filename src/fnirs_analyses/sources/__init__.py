"""Sources of samples and markers, and the reader that drains a source.

A file replayed at a set speed or LSL streams, behind one Source protocol; SourceReader polls a
source on its own thread into a queue, and SyncFeed does the same without a thread for tests and
batch.

May import: core, formats. Third-party: mne_lsl.
"""
