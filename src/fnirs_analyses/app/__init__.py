"""The Qt front end, and the only place that imports PySide6 and pyqtgraph.

May import: core and session. Anything else the GUI needs (presets, checks, scores) reaches it
through the session snapshot; files are opened by sending a command with the path.

Widgets render pure view models (app/views/, no Qt) and send commands. To add a tab: a view-model
function in app/views/, a widget in app/tabs/ and an entry in TABS.
"""
