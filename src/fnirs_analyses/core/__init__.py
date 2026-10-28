"""Core types and bookkeeping: channels, history, triggers, protocol, baseline rules, montage, the
in-memory recording and provenance (file hashes, the git commit).

Imports nothing else from the package. Third-party: numpy and scipy only. No I/O beyond the JSON
files of protocols and montages, and hashing files and asking git for the commit.
"""
