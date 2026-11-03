"""The engine: Session runs one synchronous step (apply commands, drain the feed, capture a live
stream, process, analyse, predict) and publishes a frozen snapshot; SessionRunner runs it on its
own thread.

- ``intake.py``: chunks onto the session's time axis (raw history, markers, gaps).
- ``view_pipeline.py``: the view pipeline and the history of each processed tap.
- ``settings.py``: ``SessionSettings``, which commands replace.
- ``commands.py``: what the GUI asks (GUI → engine).
- ``snapshot.py``: what the engine publishes (engine → GUI), with re-exports for ``app/``.
- ``messages.py``: the numbered message log.
- ``stream_status.py``: the run state and the stream status (pure).
- ``model_slot.py``: a loaded model with its checks, channel use, LiveModel, log and scores.
- ``capture.py``: a live session's raw samples and markers, written to SNIRF as they arrive.
- ``session.py``: ``Session`` and its ``step()``.
- ``runner.py``: ``SessionRunner``, the thread around a session.
- ``factory.py``: source specs (``FileSpec``, ``LslSpec``) and ``open_session``, which wires the
  reader, the capture, the session and its runner; for ``app/``, which can't import sources.
- ``dataset.py``: the BIDS datasets, their recordings and models, ``nirsight.json``, importing a
  file and finishing or discarding a capture; for ``app/``, which can't import formats.
- ``status_line.py``: a one-line summary of a snapshot for headless runs.

The GUI talks to it only through commands and snapshots. To add a command: a frozen dataclass in
``commands.py``, a member of ``Command``, and a ``case`` in ``Session._apply()``.

May import: core, formats, sources, processing, analysis and classify. No Qt.
"""
