"""Causal signal processing: optical density, Beer–Lambert and filters, chained by a preset.

Every stage keeps its state between chunks, so its output does not depend on the chunking.
``Pipeline.build(preset, context)`` chains a preset's stages, with the taps raw, od, hb and
filtered. Standard methods live here; Turbo-Satori's in ``ts/``.

May import: core. Third-party: numpy, scipy. ``ts/`` imports only core, ``base`` and ``params``.

To add a method: a ``Stage`` (a class, or a function returning one), its params dataclass and its
``Method`` (in this package, or in ``ts/`` for a TS method), and an entry in its kind's methods in
``registry.py``. To add a kind: an entry in ``STAGES``.
"""
