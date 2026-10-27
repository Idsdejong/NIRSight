"""Dataset knowledge: run discovery, exceptions and label schemes of a published dataset.

The only part of the package that may name a dataset's conditions; the engine and the app know
trigger values only, and take names from a protocol file. Imported only by batch.py and the
launchers, never by the session or the app.

May import: core, formats.
"""
