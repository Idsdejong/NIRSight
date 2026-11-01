"""View models: pure functions from a snapshot to a frozen view, one module (or package) per part.

No Qt here; a test enforces it. A view holds only str, int, float, bool, enums and tuples of
views, with every text and number formatted, and compares by value, so a widget skips an update
that changes nothing. Colors are picked from ``app.theme``.

- ``formatting.py``: numbers, times and trigger values as docs/program/ui.md writes them.
- ``common.py``: the views of the shared widgets (status lines, tiles, tables, definitions).
- ``header.py``: the header and the transport row.
- ``messages.py``: the message bar.
"""
