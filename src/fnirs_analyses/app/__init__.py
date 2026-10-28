"""The Qt front end, and the only place that imports PySide6 and pyqtgraph.

May import: core and session. Anything else the GUI needs (presets, checks, scores) reaches it
through the session snapshot; a bundle is loaded by sending a command with its path, and a source
is opened through ``session.factory``.

- ``theme.py``: tokens, data colors and the stylesheet (pure).
- ``views/``: pure view models, no Qt.
- ``widgets/``: small widgets that render views.
- ``header.py``: the header and the transport row.
- ``tabs/``: one module or package per tab, and the ``TABS`` registry.
- ``main.py``: ``MainWindow``, its snapshot timer, and ``run_app``.

Widgets render pure view models and send commands. To add a tab: a view-model function in
``views/``, a ``Tab`` in ``tabs/`` and an entry in ``TABS``.
"""
