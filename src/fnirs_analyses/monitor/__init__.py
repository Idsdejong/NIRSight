"""Textual terminal monitor for a live fNIRS stream.

Data flows one way: ``StreamSource`` → ``SignalPipeline`` → ``MonitorView`` →
panels. The app owns all state; panels send messages (see ``messages.py``) and
draw whatever view they are given.

To add a panel (a spectrum, signal-quality index, event markers, …): write a
widget with an ``update_view(view: MonitorView)`` method, give it the CSS class
``panel`` and yield it in ``MonitorApp.compose``. To add a signal kind, see
``fnirs_analyses.realtime.processing``.
"""
