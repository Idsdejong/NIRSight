"""The engine: Session runs one synchronous step (drain the feed, process, analyse, predict,
record) and publishes a frozen snapshot; SessionRunner runs it on its own thread.

The GUI talks to it only through commands (commands.py) and snapshots (snapshot.py).

May import: core, formats, sources, processing, analysis, classify, and recorder. No Qt.
"""
